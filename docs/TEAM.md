# Team and ownership (Project Part 2)

Each member owns one part: they open the PR for it, and the next member reviews it.
Everyone must be able to explain **every** part in the Q&A, and **one teammate's part** in their video.

| # | Member | Student ID | Part | Files | Reviewer |
|---|---|---|---|---|---|
| 1 | Ahmad Ghandi Al-Qawaqneh | 172934 | **LLM serving + model choice** | `k8s/llm/`, `k8s/llm-ollama/`, `argocd/apps/llm.yaml`, `docs/MODEL-MEMO.md` | #2 |
| 2 | Mutaz Mohammad Malkawi | 177602 | **Agent, tools and RAG** | `agent/app/agent.py`, `llm.py`, `tools.py`, `rag.py`, `main.py`, `config.py`, `telemetry.py`, `static/`, `agent/knowledge/`, `agent/tests/` (except guardrails), `agent/Dockerfile` | #3 |
| 3 | Mahmoud Rami Al-Safadi | 181671 | **Evaluation, guardrails and CI** | `agent/app/guardrails.py`, `agent/tests/test_guardrails.py`, `agent/eval/`, `.github/workflows/ci.yml`, `docs/EVALUATION.md` | #4 |
| 4 | Hashem Murad Khalifeh Bani Issa | 183129 | **Observability + GitOps** | `risk-api/app/telemetry.py`, `risk-api/app/drift.py` (+ metrics in `risk-api/app/main.py`), `k8s/monitoring/`, `k8s/tracing/`, `k8s/agent/`, `k8s/risk-api/`, `argocd/`, `scripts/`, `docs/SLO.md` | #5 |
| 5 | Mohammad Moeen Qaseem Almansour | 162464 | **FinOps, runbook and docs** | `docs/COST.md`, `docs/RUNBOOK.md`, `docs/architecture.md`, `docs/DEMO.md`, `README.md` | #1 |

## Video (6–8 minutes, alone)

Name: `StudentID_FirstName_LastName_Project2.mp4`, turned in on the Teams assignment.

1. **Checkpoint 0:** start on your e-learning profile page (name and student ID visible). Then face and voice, screen showing code.
2. **Your contribution:** show your commits (`git log --author="<your name>" --oneline`) and walk through your files.
3. **A teammate's part:** explain one other member's part (suggested: the part of the member you reviewed).
4. **Your two assigned questions** (the instructor assigns them).
5. **Your confidence ratings** for each part (0–3).

## Questions to prepare, by part

**LLM serving + model choice:** What is vLLM and why is it fast (PagedAttention, continuous batching)?
Why CPU and not GPU here? What do `--max-model-len`, `--max-num-seqs`, `VLLM_CPU_KVCACHE_SPACE` and
`--dtype=bfloat16` do? Why does the first start take long (weight download, PVC)? Why do we
serve with Ollama, what happened with vLLM, and how do you switch? Which two models did you compare, on which six criteria,
and why did you choose Qwen2.5-1.5B? What does "data residency" mean for patient data in Jordan?
What do the licences (Apache-2.0, Llama Community Licence) allow?

**Agent, tools and RAG:** Walk through one patient request and one question (guardrails, router,
forced tool call or retrieval, tool, template answer or LLM answer, output checks). What is the
difference between RAG and tool calling, and where does the agent use each? Why does the router run
in code and not in the LLM? What is a forced tool call, and how does constrained decoding
(`response_format: json_schema`) make it impossible for the model to skip the call? How is a tool
described to the model, and how is the `<tool_call>` read? Why does `predict_heart_risk` refuse
values the user did not write (evidence check)? Why is the Part 1 model a separate service and not
imported? How does the TF-IDF retriever score a section? Why is `temperature` 0? Which spans does
one request create in Jaeger?

**Evaluation, guardrails and CI:** What is in the golden set (types, languages, how many cases)?
How is each metric computed and why is `guardrail_accuracy` required to be 1.0? How does the gate
stop a bad PR? Why do CI and the cluster use the same LLM server?
Which three guardrails are there, and what does each one block? Give an example that the regex
injection filter would miss, and how you would improve it. What is the "ungrounded risk" guardrail?

**Observability + GitOps:** What are the four golden signals, and which panel shows each? What is
the SLO, the error budget, and the burn-rate alert (why two windows)? How does a trace cross from
the agent into risk-api (`traceparent`)? What is PSI, how is the reference made, and when does the
drift alert fire? What is the app-of-apps pattern and what are sync waves for? Why must we pause
Argo CD auto-sync before the fault injection?

**FinOps, runbook, demo:** How did you measure tokens, latency and cost? What optimisation did you
make, and what changed before and after (tokens, latency, $ per 1,000 chats, quality)? How would the
cost change with a cloud API, a GPU, or 10× traffic? How do you diagnose "the agent is slow" from the
dashboard? How do you roll back?

## Merge order (each PR builds on the previous one)

See `teammate-patches/HOW-TO-APPLY.md`. Every patch is applied and committed by its owner.

| # | Patch | Owner | Branch |
|---|---|---|---|
| 0 | base scaffold (README, .gitignore, this file, `risk-api/` exactly as in Part 1, agent requirements) | repo owner | `main` |
| 1 | `1-observability-risk-api.patch`: metrics, tracing and drift (PSI) in risk-api | #4 Hashem | `feat/observability-risk-api` |
| 2 | `2-guardrails.patch`: PII, prompt injection, input limits + tests | #3 Mahmoud | `feat/guardrails` |
| 3 | `3-agent.patch`: agent, tools, RAG, knowledge base, chat page, tests, Dockerfile | #2 Mutaz | `feat/agent` |
| 4 | `4-eval-ci.patch`: golden set, evaluation gate, CI pipeline | #3 Mahmoud | `feat/eval-ci` |
| 5 | `5-llm-serving.patch`: vLLM + Ollama manifests, model-selection memo | #1 Ahmad | `feat/llm-serving` |
| 6 | `6-gitops-monitoring.patch`: Argo CD apps, k8s, SLO rules, dashboard, scripts | #4 Hashem | `feat/gitops-monitoring` |
| 7 | `7-docs.patch`: cost report, runbook, architecture, demo plan | #5 Mohammad | `docs/finops-runbook` |
