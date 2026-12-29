# Architecture

## Request path

```mermaid
flowchart LR
    user([Doctor]) -- "POST /chat" --> agent

    subgraph minikube [minikube: namespace heart-risk]
        agent[heart-agent<br/>FastAPI, 2 pods]
        guard{{Guardrails<br/>limits, injection, PII}}
        llm[llm<br/>Ollama on CPU<br/>Qwen2.5-1.5B-Instruct]
        rag[(Knowledge base<br/>agent/knowledge/*.md)]
        risk[heart-risk-api<br/>Part 1 model, 2 pods]
        jaeger[Jaeger]
    end

    agent --> guard
    guard -- "clean text" --> llm
    llm -- "tool call: search_heart_notes" --> rag
    llm -- "tool call: predict_heart_risk" --> risk
    agent -. "OTLP spans" .-> jaeger
    risk -. "OTLP spans" .-> jaeger

    subgraph monitoring [namespace monitoring]
        prom[Prometheus] --> graf[Grafana]
        prom --> am[Alertmanager]
    end

    prom -- "scrape /metrics" --> agent
    prom -- "scrape /metrics" --> risk
    graf -- "trace links" --> jaeger
```

### What happens in one chat request

1. **Input guardrails** (`agent/app/guardrails.py`): empty or longer than 2,000 characters is rejected,
   prompt injection is blocked, names, emails, phone and ID numbers are replaced by `[NAME]`, `[EMAIL]`...
   A blocked message never reaches the LLM, so it costs no tokens.
2. **Router** (in code, `route()` in `agent.py`): a message with 6 or more numbers is **patient data**;
   anything else is a **question**.
3. **Patient data:**
   - **Forced tool call** (`llm.py`): the LLM must answer with the JSON arguments of `predict_heart_risk`.
     The server's constrained decoding (`response_format: json_schema`) only allows valid JSON with the
     13 fields and their allowed codes.
   - **Evidence check** (`tools.py`): every value must be supported by the user's text. If not, the
     tool returns "ask the user for: …" and the LLM writes that question (with the tool list available).
   - **Tool**: the agent calls the Part 1 API `POST /predict`. The trace context goes with the
     request, so the risk-api spans appear inside the agent's trace.
   - **Answer**: a bilingual template with the model's percentage, the values worth discussing with a
     doctor and the disclaimer (`ANSWER_MODE=template`, the FinOps optimisation). One LLM call in total.
4. **Question:** the agent **retrieves** the best sections of the knowledge base (TF-IDF, `rag.py`) and puts
   them in the prompt (RAG). The LLM answers from those notes; it can also call `search_heart_notes` or
   `predict_heart_risk` itself (tools described in the prompt, `<tool_call>` parsed by us).
5. **Output guardrails**: if the answer contains a risk percentage that did not come from our model, the
   LLM is asked again, and if it still invents one, the answer is replaced (grounding). PII and stray
   Chinese characters are removed. Every prediction carries a "not a diagnosis" line.

At most 3 tool calls per request (`MAX_TOOL_CALLS`), at most 300 output tokens per LLM call.

## Trace of one request (what you see in Jaeger)

Patient message:

```
agent.run                                    (heart-agent)   agent.route=patient, outcome, tokens, tools
├── guardrails.input                         allowed, reason, pii_found
├── llm.chat                                 gen_ai.request.forced_tool=predict_heart_risk,
│                                            gen_ai.usage.input_tokens / output_tokens
└── tool.predict_heart_risk                  tool.arguments, tool.result, tool.status
    └── POST /predict                        (risk-api)  http.status_code
        └── model.predict_proba              model.version, model.risk_probability
```

Question:

```
agent.run                                    agent.route=question, agent.retrieved=[...]
├── guardrails.input
├── retrieval.search                         retrieval.query, retrieval.documents, retrieval.scores
└── llm.chat                                 gen_ai.usage.input_tokens / output_tokens
```

## Delivery path (GitOps)

```mermaid
flowchart LR
    dev([Developer]) -- "pull request" --> repo[(GitHub repo)]
    subgraph CI [GitHub Actions]
        test[Lint + unit tests<br/>risk-api and agent] --> eval{Golden-set<br/>evaluation gate}
        eval -- fail --> stop([PR blocked])
        eval -- pass --> build[Train + promotion gate<br/>build 2 images<br/>Trivy scan]
        build --> push[Push to GHCR]
        push --> bump[Write new tags<br/>in k8s/*/kustomization.yaml]
    end
    repo --> CI
    bump --> repo
    repo -- "watches argocd/apps and k8s/" --> argo[Argo CD in minikube]
    argo --> cluster[[heart-risk + monitoring namespaces]]
```

Argo CD uses the **app of apps** pattern: `argocd/root.yaml` creates one Application per folder:

| Argo CD app | Source | Sync wave |
|---|---|---|
| `monitoring-stack` | Helm chart kube-prometheus-stack 96.9.0 | 0 |
| `tracing` | `k8s/tracing` (Jaeger) | 1 |
| `llm` | `k8s/llm-ollama` (Ollama; vLLM is in `k8s/llm`) | 1 |
| `risk-api` | `k8s/risk-api` (Part 1 model) | 2 |
| `agent` | `k8s/agent` | 3 |
| `monitoring` | `k8s/monitoring` (SLO rules, alerts, dashboard) | 4 |

## Main decisions

1. **The LLM runs inside the cluster.** Patient data never leaves it (data residency), and there is
   no per-token bill. See [MODEL-MEMO.md](MODEL-MEMO.md).
2. **One OpenAI-compatible API for every LLM server.** The agent only knows `LLM_BASE_URL` and
   `LLM_MODEL`. Ollama (cluster and CI) and vLLM (optional) serve the same model under the same name.
3. **Tool calling in the prompt, forced calls with constrained decoding.** We write the tool
   descriptions into the system message (the Hermes format Qwen is trained on) and parse
   `<tool_call>` ourselves. Server-side tool parsers differ between vLLM and Ollama versions; with
   our parser the CI evaluation tests exactly the behaviour that runs in the cluster.
4. **Decisions a small model gets wrong are made in code.** The router, the evidence check and the
   grounding check came from the golden set: a 1.5B model left alone often invented a risk
   percentage or answered from memory (see [EVALUATION.md](EVALUATION.md)).
5. **The Part 1 model is a separate service, not a Python import.** The agent and the model can be
   released, scaled and rolled back on their own, and the model keeps its own SLO (200 ms).
6. **The LLM never invents measurements.** The tool refuses numbers that the user did not write and
   tells the LLM to ask for them.
7. **Every change goes through the evaluation gate.** A prompt change is a code change: if the
   golden-set scores drop, no image is built and the PR cannot be merged (the GitHub ruleset that enforces
   this is set up once, see [EVALUATION.md](EVALUATION.md#make-the-gate-block-the-merge-github-setup-once)).
