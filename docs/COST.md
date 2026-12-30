# Cost report (FinOps)

## What we pay now

| Item | Cost |
|---|---|
| minikube on a laptop (LLM, Prometheus, Grafana, Jaeger, Argo CD, our services) | $0 |
| LLM: open weights (Qwen2.5-1.5B-Instruct, Apache 2.0), no per-token bill | $0 |
| GitHub Actions: public repo is free (private: 2,000 free minutes/month; one PR uses about 15–20 minutes, mostly the golden set) | $0 |
| GHCR image storage (public images) | $0 |
| **Total** | **$0 per month** |

## If it ran in the cloud (estimate)

Same price assumptions as Part 1: **$0.045 per vCPU-hour** and **$0.005 per GB-hour** (rough averages
for managed Kubernetes; they change), 730 hours per month, sized by the limits in `k8s/`.

| Item | Calculation | About $ / month |
|---|---|---|
| **LLM pod** (sized for vLLM on a cloud server): 4 vCPU, 7 GB | 4 × 0.045 × 730 + 7 × 0.005 × 730 | **157** |
| Agent: 2 pods × 0.1 vCPU, 0.13 GB | | 7 |
| risk-api (Part 1): 2 pods × 0.1 vCPU, 0.19 GB | | 8 |
| Prometheus, Grafana, Alertmanager, exporters: ~0.5 vCPU, 1.5 GB | | 22 |
| Jaeger: 0.05 vCPU, 0.25 GB | | 2 |
| Load balancer | 1 × $18 | 18 |
| Kubernetes cluster fee | $0 (free tier) to $73 | 0 – 73 |
| **Total** | | **about $215 – 290** |

The LLM pod is **about 73% of the compute cost**. That is where optimisation matters.

## Unit cost: what one chat costs

A CPU LLM pod answers about one chat at a time (on 4 CPUs, more parallel requests only make each
one slower). So the cost of a chat is the **time it holds the LLM pod**:

> cost per 1,000 chats = 1,000 × (**mean** seconds per chat ÷ 3,600) × $0.215 per hour (LLM pod)

We use the **mean** latency, not the median (p50): the pod is busy for the sum of all chats, and only
the mean multiplied by the number of chats gives that sum. p50 and p95 describe what a user feels.

This is the cost when the pod is busy. When it is idle, we still pay the fixed $157 per month.
The last section compares that with a hosted API.

How we measure (anyone can repeat it): run the golden set, `python -m eval.run_eval --out results.json`.
It reports, per request, latency, prompt tokens, completion tokens and LLM calls. In the cluster, the
same numbers are on the Grafana dashboard ("Tokens per chat request", "Latency", "LLM calls").

## The optimisation: no second LLM call after a prediction

**Before** (`ANSWER_MODE=llm`): for a patient, the agent calls the LLM twice: (1) to extract the 13 values,
(2) after the model tool answers, to write the reply. Call 2 sends the whole conversation again (system
prompt, patient text, tool call, tool result) just to write two sentences around a number we already know.

**After** (`ANSWER_MODE=template`): once our model has returned the risk, the agent fills a fixed
bilingual template: the percentage, high/low, the model version, the values worth discussing with a
doctor (blood pressure ≥ 140, cholesterol ≥ 240, …, same limits as the knowledge base) and the
disclaimer. Questions and "missing values" still use the LLM as before.

### Measured before and after

Golden set, 32 cases, Qwen2.5-1.5B, `PROMPT_STYLE=verbose`, same laptop CPU (Intel Core i7-9750H,
6 cores), Ollama, temperature 0. Only `ANSWER_MODE` changed.

| Metric (all requests that reached the LLM) | Before (`llm`) | After (`template`) | Change |
|---|---|---|---|
| LLM calls per request | 1.62 | 1.04 | **−36%** |
| Prompt tokens per request | 2,329 | 1,569 | −33% |
| Completion tokens per request | 118 | 106 | −10% |
| **Mean latency** (used for the cost) | 26.4 s | **20.0 s** | **−25%** |
| **Cost per 1,000 chats** (LLM pod busy) | **$1.58** | **$1.19** | **−25%** |
| Chats per LLM pod per hour | ~136 | ~180 | +33% |
| p50 (latency only, not used for the cost) | 25.3 s | 15.0 s | −41% |
| p95 (latency only, not used for the cost) | 33.2 s | 30.1 s | −9% |
| Golden-set quality (tool, arguments, risk label, guardrails) | 1.00 / 1.00 / 1.00 / 1.00 | 1.00 / 1.00 / 1.00 / 1.00 | **no change** (also with 36 cases, see below) |

Per request type: the change is all in the patient path, as expected. The question path is a control group:

| Request type | Before: mean latency / tokens | After: mean latency / tokens |
|---|---|---|
| Patient (15 cases) | 26.1 s / 2,634 tokens | **15.0 s / 1,295 tokens** (−43% / −51%) |
| Question, missing values, off topic (11 cases) | 26.9 s / 2,192 tokens | 26.7 s / 2,192 tokens (unchanged) |

The mean and the cost come from this table:

- Mean before = (15 × 26.1 + 11 × 26.9) ÷ 26 = **26.4 s**, so 1,000 × 26.4 ÷ 3,600 × $0.215 = **$1.58**
- Mean after = (15 × 15.0 + 11 × 26.7) ÷ 26 = **20.0 s**, so 1,000 × 20.0 ÷ 3,600 × $0.215 = **$1.19**
- Chats per hour = 3,600 ÷ mean = **136** before, **180** after

The p50 fell by 41% because the median request is a patient. The mean, and so the cost, fell by only 25%
because the 11 question requests did not get faster. The saving therefore depends on the traffic mix:
more patient chats save more.

These are the results of the 32-case golden set. After we changed the guardrails and added 4 cases, we ran both modes
again on the 36 cases in GitHub Actions (24 Dec 2026, two runs with the same result):

| 36 cases | Before (`llm`) | After (`template`) |
|---|---|---|
| Quality (tool, arguments, risk label, guardrails) | 1.00 / 0.995 / 1.00 / 1.00 | 1.00 / 0.995 / 1.00 / 1.00 |
| LLM calls per request | 1.64 | 1.11 |
| Prompt + completion tokens per request | 2,400 + 113 | 1,716 + 95 |

The quality did not change and the savings in calls and tokens hold. We do not use the latency of this run: the second mode
reused the prompt cache of the first, so it looks faster than it is. The latency and the dollar numbers above are
therefore still from the 32 cases and **need a re-run** on the same laptop, with Ollama restarted between the two modes.

**What we gave up:** the reply after a prediction is less "chatty"; it cannot adapt its wording to the
question. Follow-up questions still go to the LLM. **What we gained besides cost:** the reply can no
longer misquote the model's number or invent a reason, and it is always in the user's language.

## An optimisation we measured and did not keep: a shorter prompt

We also tried a shorter system prompt (`PROMPT_STYLE=compact`: no code table, no examples), both with `ANSWER_MODE=llm`:

| | Verbose prompt | Compact prompt | Change |
|---|---|---|---|
| Prompt tokens per request | 2,329 | 1,273 | −45% |
| Latency p50 / p95 | 25.3 s / 33.2 s | 22.8 s / 36.1 s | −10% / **+9%** |
| Argument accuracy / risk label accuracy | 1.00 / 1.00 | 0.97 / 0.93 | worse |

45% fewer tokens saved only 10% of the median time. The reason is **prefix caching**: the system prompt is the
same in every request, so the LLM server keeps its computed attention state (KV cache) and does not
process it again. Ollama reuses the previous request's prefix, and vLLM has automatic prefix caching.
Repeated prompt tokens are almost free on a self-hosted model; with a hosted API they are paid for
every time (some vendors give a discount for cached tokens). Quality dropped, so **we kept the verbose
prompt**. Lesson: count tokens, but decide on measured latency and quality.

## Self-hosted vs a hosted API

A hosted API has no fixed cost but charges per token. With our measured averages (after the optimisation):

> API cost per 1,000 chats = 1.569 × (price per 1M input tokens) + 0.106 × (price per 1M output tokens)

Fill in the vendor's current price list. For example, at $0.50 / $1.50 per million input / output tokens,
that is about $0.94 per 1,000 chats, **less than our $1.19** even when the pod is always busy.

**Break-even:** the pod costs $157 every month, even with no traffic. To cost the same as the API it would
have to serve 157 ÷ 0.94 × 1,000 ≈ 167,000 chats per month. But one pod can serve at most
180 chats per hour × 730 hours ≈ **132,000 chats per month**. So at this example price **one pod never
breaks even**, and adding pods does not help, because each new pod adds the same cost and the same capacity.
Self-hosting becomes cheaper only if the API costs more than $1.19 per 1,000 chats and the pod is nearly
full, or if we make each chat faster.

So in money, the API wins at this price. We still self-host because of **data residency** (patient data
must stay in our cluster, see [MODEL-MEMO.md](MODEL-MEMO.md)) and because there is no bill for the course.

## Other ways to lower the cost (not measured yet)

| Idea | Expected effect | Trade-off |
|---|---|---|
| Scale the LLM to 0 at night (KEDA or a CronJob) | −30 to −60% of the LLM pod cost | first chat in the morning waits for the model to load |
| Cache answers to the same question (for example "what does thal mean") | knowledge questions cost ~0 after the first | must not cache patient-specific answers |
| 4-bit weights (AWQ/GPTQ) in vLLM | less memory, smaller pod | small quality loss; check with the golden set |
| `MAX_OUTPUT_TOKENS` 300 → 150 | caps the worst case | long Arabic answers may be cut |
| A GPU node | ~10× faster | ~$0.50–1.00+/hour; only worth it with much more traffic |

## What would make it more expensive

- A bigger model (for example 7B for better Arabic): about 4× the memory and 3–5× the time per chat on CPU, or a GPU.
- More traffic: one CPU LLM pod handles about 180 chats per hour; beyond that we need more pods.
- Higher availability (99.9%): a second LLM replica, doubling the largest cost.

## Spot check on my laptop (30 Dec 2026)

Manual test in the chat UI, minikube (6 CPUs), Ollama, `ANSWER_MODE=template`. 6 requests only, so this is a spot check, not a benchmark, and there is no before/after comparison here.

| Request | Latency | Tokens |
|---|---|---|
| Patient 1 (first request) | 20.97 s | 1250 |
| Patient 2 | 7.82 s | 1434 |
| Patient 3 | 8.38 s | 1623 |
| Patient 4 | 8.39 s | 1808 |
| Question: risk factors (new chat) | 14.50 s | 2044 |
| Question: normal blood pressure | 12.42 s | 2051 |

Mean of all 6: 12.1 s, about $0.72 per 1,000 chats at $0.215 per hour. Warm patient requests (2 to 4): 8.2 s, about $0.49.

Problems found:
- After several patient messages in the same chat, a general question returned a risk prediction (75%). In a new chat it was answered correctly.
- The agent said a normal resting blood pressure is "140 or less". Normal is below 120/80; 140 or more is high.
