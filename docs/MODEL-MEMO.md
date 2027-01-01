# Model-selection memo

**To:** AI381 course staff and the HeartCheck team · **Date:** December 2026 · **Owner:** member #1

**Decision:** serve **Qwen2.5-1.5B-Instruct** with **Ollama** inside our minikube cluster.
vLLM is ready in `k8s/llm/` for a stronger machine, but it did not run on our laptop (see "Serving choice").

## The question

The agent needs an LLM that (1) turns a doctor's English **or Arabic** description into the 13 exact
values our Part 1 model needs, (2) answers questions from our notes, (3) runs on a student laptop CPU
inside minikube, and (4) keeps patient data inside our cluster.

## Candidates

| | **Qwen2.5-1.5B-Instruct** | **Llama-3.2-1B-Instruct** | **Qwen2.5-0.5B-Instruct** | Hosted API (for reference) |
|---|---|---|---|---|
| Maker | Alibaba (Qwen team) | Meta | Alibaba (Qwen team) | e.g. OpenAI, Anthropic, Google |
| Size | 1.5 B parameters | 1.2 B | 0.5 B | very large |
| Context | 32K tokens | 128K | 32K | large |
| Languages (official) | 29+, **including Arabic** | 8 (English, German, French, Italian, Portuguese, Hindi, Spanish, Thai); **not Arabic** | 29+, including Arabic | many, including Arabic |
| **Licence** | **Apache 2.0** (commercial use OK, only keep the notice) | Llama 3.2 Community Licence (commercial use OK; "Built with Llama" notice; separate licence needed above 700 M monthly users; acceptable use policy) | Apache 2.0 | proprietary terms of service, pay per token |

## Measurements (our golden set)

Same agent code, same golden set (the earlier version with 32 cases), same prompt (`PROMPT_STYLE=compact`, `ANSWER_MODE=llm`),
temperature 0, served by Ollama (4-bit) on one laptop CPU (Intel Core i7-9750H, 6 cores).
Command: `LLM_MODEL=<model> python -m eval.run_eval`.

| Metric | Qwen2.5-1.5B | Llama-3.2-1B | Qwen2.5-0.5B |
|---|---|---|---|
| **CI gate** | **PASSED** | FAILED | FAILED |
| tool_accuracy (right action) | **1.00** | 0.89 | 1.00 |
| argument_accuracy (13 values right) | **0.97** | 0.88 | 0.74 |
| risk_label_accuracy | **0.93** | 0.80 | 0.67 |
| answer_relevance (knowledge questions) | **1.00** | 1.00 | 0.40 |
| guardrail_accuracy | 1.00 | 1.00 | 1.00 |
| **Arabic**: tool / argument accuracy | **1.00 / 0.96** | 1.00 / 0.88 | 1.00 / 0.63 |
| English: tool / argument accuracy | 1.00 / 0.98 | 0.79 / 0.89 | 1.00 / 0.84 |
| Latency p50 / p95 per chat | 22.8 s / 36.1 s | 19.5 s / **65.2 s** | **11.7 s / 14.2 s** |
| Tokens per chat (prompt + completion) | 1,273 + 136 | 1,580 + 209 | 1,437 + 134 |
| LLM calls per chat | 1.65 | 1.85 | 1.77 |
| Weights (bfloat16 for vLLM / 4-bit for Ollama) | 3.1 GB / 1.0 GB | 2.5 GB / 1.3 GB | 1.0 GB / 0.4 GB |

Guardrail accuracy is the same for all models because the guardrails run before the LLM.

**Reading the Arabic answers** (not only the scores): Qwen2.5-1.5B writes fluent Arabic. Llama-3.2-1B
often answered in broken or empty Arabic (one answer was only "```", another only repeated a note);
its Arabic *extraction* is acceptable because the constrained decoding forces the JSON format.
Qwen2.5-0.5B writes Arabic but mixes up facts and often copied the notes. Even Qwen2.5-1.5B once added
a wrong fact ("asthma") to an Arabic explanation of ST depression; this is why answers come from our
notes and every result carries a "not a diagnosis" line.

With our final settings (`PROMPT_STYLE=verbose`, `ANSWER_MODE=template`, see [COST.md](COST.md)),
Qwen2.5-1.5B reached **1.00 on every metric** with p50 = 15.0 s and p95 = 30.1 s. The new 36-case set was re-run in CI and passed the gate (see [EVALUATION.md](EVALUATION.md#results)).

## Comparison on the six criteria

| Criterion | Qwen2.5-1.5B | Llama-3.2-1B | Qwen2.5-0.5B | Hosted API |
|---|---|---|---|---|
| **Quality** (golden set) | best: passes the gate (args 0.97, labels 0.93) | fails the gate (args 0.88, labels 0.80) | fails the gate (args 0.74, labels 0.67) | highest, not measured (we may not send patient data) |
| **Arabic ability** | best: arguments 0.96, fluent answers; officially supported | arguments 0.88, poor answers; Arabic not officially supported | arguments 0.63; weak | good |
| **Latency** (p50 / p95 per chat, laptop CPU) | 22.8 s / 36.1 s (15.0 / 30.1 s with final settings) | 19.5 s / 65.2 s (long, rambling answers) | fastest: 11.7 s / 14.2 s | usually a few seconds, plus the network |
| **Cost** | fixed: one CPU pod (≈ $157/month in the cloud, $0 on our laptop), see COST.md | same pod size | smaller pod possible | pay per token; grows with traffic; see the formula in COST.md |
| **Licence** | Apache 2.0, simplest | community licence with conditions | Apache 2.0 | vendor terms; no weights |
| **Data residency** | weights run **in our cluster**: patient data never leaves it | same | same | every message is sent to the vendor's servers, usually outside Jordan |

## Data residency in more detail

Our users type health data. Health data is sensitive personal data, and Jordan's Personal Data
Protection Law (2023) puts extra conditions on processing it and on sending personal data outside
the country. A self-hosted model removes the question: the text goes from the agent pod to the LLM
pod over the cluster network and nowhere else. The guardrails also remove names, phone numbers,
emails and ID numbers before any LLM sees the text, as a second line of defence. A hosted API
would need a data-processing agreement, a check of where the vendor stores and logs prompts,
and a legal basis for the transfer. For a course project we cannot do that, so hosted APIs are
only a reference point here.

## Decision and reasons

**Qwen2.5-1.5B-Instruct**, because:
1. It is the only candidate that **passes the CI gate**. The [gate thresholds](../agent/eval/thresholds.json)
   require at least 90% argument accuracy and 85% risk-label accuracy. Both alternatives fell below
   both thresholds. An incorrect input can leave the predicted label unchanged, so we check the
   extracted values separately. We compare p50 and p95 latency when choosing a model. Neither is
   a pass/fail criterion in this gate.
2. **Arabic** is officially supported, and our Arabic cases prove it. Llama 3.2 does not list Arabic.
3. **Apache 2.0** is the simplest licence: no user limits, no naming rules.
4. It fits a laptop: about 3 GB in bfloat16 for vLLM (1 GB at 4-bit for Ollama), so the whole stack
   (LLM, Prometheus, Grafana, Argo CD, our services) runs in 11 GB of minikube memory.
5. It stays inside the cluster (data residency).

**When we would change:** with a GPU, Qwen2.5-7B-Instruct (also Apache 2.0) would give better
Arabic and fewer coding mistakes. If the latency SLO matters more than quality, Qwen2.5-0.5B is
faster, but its golden-set scores are too low today.

## Serving choice: Ollama, after testing vLLM

The course asks for vLLM on CPU, or Ollama with a justification. We tried vLLM first (`k8s/llm/`) on a laptop
with an Intel Core i7-9750H (6 cores, AVX2, no AVX-512), 16 GB RAM and Docker with 12 GB:

| vLLM attempt | Result |
|---|---|
| Original settings, 15-minute start limit | killed twice before it was ready |
| 60-minute start limit | the warm-up took 15 minutes, then it stopped: 2 GiB were needed for the KV cache, 1.96 GiB were free |
| KV cache 1 GiB, 4 threads (same as the CPU limit) | the warm-up took 11 minutes, then it was `OOMKilled` at its 7 GiB limit |

It never answered a chat. **Ollama** (`k8s/llm-ollama/`) runs the same model at 4-bit in the same cluster and
answered patient messages in about 22 to 32 seconds, in English and Arabic. So Ollama is our LLM server:

- It needs far less memory: 1 GB of weights instead of 3 GB, and a 5 GiB limit instead of 7 GiB.
- It is fast enough on a CPU without AVX-512.
- CI uses the same server and the same model, so the golden set tests what runs in the cluster.
- What we give up: vLLM's continuous batching (many users at once) and its own Prometheus metrics, so the vLLM
  panels in Grafana stay empty.

One setting matters: Ollama starts one thread per CPU it sees, but Kubernetes limits it to 4 CPUs and throttles it.
With the default, a chat did not finish in 95 seconds. The deployment therefore sets `num_thread 4`.

**When to use vLLM:** on a server with AVX-512 and more memory, or with a GPU. It is one line in Git
(`argocd/apps/llm.yaml`: `path: k8s/llm-ollama` → `path: k8s/llm`). The Service name, model name and API are the same,
so the agent does not change. We have not tested it on such a machine. Its settings:

| Setting | Value | Why |
|---|---|---|
| Image | `vllm/vllm-openai-cpu:v0.35.0-x86_64` | official CPU build, pinned version |
| `--dtype=bfloat16` | | recommended on CPU (float16 is unstable in PyTorch CPU) |
| `--max-model-len=4096` | | our longest chat is about 2,500 tokens; a smaller context needs less KV cache memory |
| `--max-num-seqs=4` | | at most 4 requests at once; more only makes each one slower on 4 CPUs |
| `VLLM_CPU_KVCACHE_SPACE=1` | GiB | vLLM reported room for 37,376 tokens, more than 4 × 4096 |
| `--served-model-name=qwen2.5:1.5b` | | the same name as in Ollama, so the agent config does not change |
| PVC `llm-model-cache` | 10 Gi | the 3 GB of weights are downloaded once, not on every restart |
