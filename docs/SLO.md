# Observability and SLOs

## SLOs

| Service | SLI (what we measure) | SLO (target) | Window |
|---|---|---|---|
| Agent `/chat` | share of chat requests that do not fail (`outcome != "error"`) | **99%** | 30 days |
| Agent `/chat` | share of chat requests answered in under 45 s | **95%** | 5 minutes, alert after 5 minutes |
| risk-api `/predict` (Part 1) | 99.5% succeed, 95% under 200 ms | unchanged from Part 1 | 30 days |

**Why these numbers?**
- 99% availability = an error budget of about 7.2 hours per month. The LLM runs on one CPU pod, so a restart
  (weight loading) takes a few minutes; 99.9% would need a second LLM replica and double the cost.
- 45 s latency: an LLM on a CPU is slow. On our test laptop the golden set measured
  **p50 = 15 s and p95 = 30 s** (see [EVALUATION.md](EVALUATION.md#results)). Our first version
  had p95 = 36 s, so a 30 s target would have been broken all the time. The SLO follows the
  measurement and leaves a margin for a busier CPU. Making it faster is a cost trade-off (more CPU or
  a GPU, see [COST.md](COST.md)).
- A **blocked** message (injection, too long) is a success: the guardrail did its job.

### Alert on the SLO: burn rate

`k8s/monitoring/slo-rules.yaml` uses the multi-window burn-rate method (Google SRE workbook):

| Alert | Condition | Meaning |
|---|---|---|
| `AgentErrorBudgetBurnFast` | error ratio > 14.4 × 1% over **5 min and 1 h** | the whole monthly budget would be gone in ~2 days |
| `AgentErrorBudgetBurnSlow` | error ratio > 6 × 1% over **30 min and 6 h** | gone in ~5 days |

Two windows: the long one proves the problem is real, the short one makes the alert stop quickly after a fix.
Alerts go to Alertmanager (http://localhost:9093) and show in the dashboard's "Firing alerts" panel.

## Dashboard "HeartCheck Agent" (Grafana)

Loaded automatically from `k8s/monitoring/dashboard.yaml` (ConfigMap with label `grafana_dashboard: "1"`).

| Row | Panels |
|---|---|
| SLO | 30-day availability, error budget left, share answered under 45 s, firing alerts |
| Golden signals | **Traffic** (requests/s by outcome), **Errors** (error ratio), **Latency** (p50/p95), **Saturation** (requests in flight, vLLM running/waiting), CPU and memory per pod |
| LLM and tokens | tokens/s (prompt, completion), tokens per chat request, LLM latency, LLM calls by status, vLLM throughput and time to first token |
| Tools, retrieval and guardrails | tool calls by tool and status, tool latency, blocked messages by reason, PII removed by type |
| Model and data drift | **PSI per input feature** (0.1 and 0.25 lines), share of high-risk predictions (prediction drift), risk-api p95 latency |

## Metrics we export

| Metric | From | Used for |
|---|---|---|
| `agent_requests_total{outcome}` | agent | traffic, errors, SLO |
| `agent_request_duration_seconds` | agent | latency SLO |
| `agent_requests_in_flight` | agent | saturation |
| `llm_requests_total{model,status}`, `llm_request_duration_seconds` | agent | LLM errors and latency |
| `llm_tokens_total{model,type}` | agent | tokens and cost |
| `agent_tool_calls_total{tool,status}` | agent | tool health (`ok`, `rejected` = missing values, `error` = failure) |
| `guardrail_blocks_total{reason}`, `pii_redactions_total{type}` | agent | guardrails |
| `vllm:*` (tokens, queue, time to first token, KV cache) | vLLM | LLM saturation |
| `http_requests_total`, `http_request_duration_seconds` | risk-api | Part 1 SLO |
| `predictions_total{high_risk}`, `prediction_risk_probability` | risk-api | prediction drift |
| `feature_drift_psi{feature}` | risk-api | input drift |

## Drift

risk-api keeps the last 200 patients it received and compares each of the 13 features with the training
data using the **Population Stability Index**:

PSI = Σ (actual% − expected%) × ln(actual% / expected%)

The training distribution (`models/reference.json`) is written by the promotion gate next to the model,
so every model version carries its own reference. Rule of thumb: PSI < 0.1 no change, 0.1–0.25 small,
**> 0.25 big change → alert**. Try it: `.\scripts\inject-fault.ps1 -Fault drift`.

PSI on a small window is noisy, so the gauge starts at 50 patients and the alert needs at least 100.
We checked the noise with a simulation (20 runs each):

| Traffic | Highest PSI of the 13 features |
|---|---|
| 100 random real patients | 0.14 typical, 0.19 worst → no alert |
| 200 random real patients | 0.08 typical, 0.12 worst → no alert |
| 80 real + 120 drifted patients (`inject-fault -Fault drift`) | 1.5 – 1.8 (major vessels, slope, cholesterol, ST depression) → alert |

Note: repeating the **same few** patients again and again (for example running the golden set) also
shows as drift. That is correct: the traffic really does not look like the population.

## Tracing

Both services send OpenTelemetry spans to Jaeger (OTLP HTTP, port 4318). The agent passes the trace
context to risk-api in the HTTP headers (`traceparent`), so one trace shows the whole request across
both services. Span names and attributes follow the OpenTelemetry GenAI conventions where they exist
(`gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`).
See the span tree in [architecture.md](architecture.md#trace-of-one-request-what-you-see-in-jaeger).

The chat page and `/chat` response show the `trace_id`: paste it into Jaeger's search to open that exact request.
