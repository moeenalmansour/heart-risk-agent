# Runbook

What to do when something goes wrong with the HeartCheck agent.
Namespaces: `heart-risk` (our apps), `monitoring` (Prometheus, Grafana), `argocd`.

Open every UI first: `.\scripts\port-forward.ps1`

| UI | Address |
|---|---|
| Agent chat | http://localhost:8080 |
| Grafana (dashboard "HeartCheck Agent") | http://localhost:3000 (admin / admin) |
| Jaeger (traces) | http://localhost:16686 |
| Prometheus (alerts) | http://localhost:9090/alerts |
| Argo CD | https://localhost:8443 |

## How to diagnose any problem (3 steps)

1. **Grafana, top row (SLO):** Is the error budget burning? Is latency over 45 s? Which alert fires?
2. **Grafana, golden signals:** Errors rising? Look at "Tool calls" (status `error`) and "LLM calls by status".
   This tells you which dependency is broken: the tool (risk-api) or the LLM.
3. **Jaeger:** service `heart-agent`, tag `error=true`. Open one red trace. The red span is the broken step:
   - red `tool.predict_heart_risk` with "connection refused": risk-api is down
   - red `llm.chat` with "connection refused" or "timeout": the LLM is down or overloaded
   - no red span but a slow `llm.chat`: the LLM is slow (CPU saturated)

You can also ask the agent directly: `curl http://localhost:8080/status` shows whether the LLM and risk-api answer.

## Alerts

| Alert | Meaning | What to do |
|---|---|---|
| `AgentErrorBudgetBurnFast` (critical) | More than 14.4% of chats fail; at this speed the monthly budget is gone in 2 days | Follow the 3 steps above |
| `AgentErrorBudgetBurnSlow` (warning) | More than 6% fail for hours | Same, less urgent |
| `AgentLatencySLOBreach` | Fewer than 95% of chats answer in 45 s | See "The agent is slow" |
| `RiskApiDown` (critical) | 0 risk-api pods available | See "risk-api is down" |
| `AgentToolErrors` | The tool fails (not just missing values) | Jaeger: red `tool.*` span |
| `InputFeatureDrift` | Patients look different from the training data (PSI > 0.25) | See "Data drift" |
| `PromptInjectionSpike` | More than 10 blocked injections in 10 minutes | Someone is probing; check logs, rate limit at the ingress |

## Problems and fixes

### risk-api is down (agent says "the risk service is not available")
Signals: `RiskApiDown`, `tool.predict_heart_risk` spans red with "connection refused", HTTP 503 from `/chat`.
1. `kubectl -n heart-risk get pods -l app=heart-risk-api`
2. `0` pods: someone scaled it down. Argo CD fixes it if auto-sync is on: check the `risk-api` app in Argo CD.
3. `CrashLoopBackOff`: `kubectl -n heart-risk logs <pod> --previous`. Usually a bad model file; roll back (below).

### The LLM is down
Signals: `llm.chat` spans red, "LLM calls by status" shows `error`, `/status` says `"llm": "down"`.
1. `kubectl -n heart-risk get pods -l app=llm` and `kubectl -n heart-risk describe pod -l app=llm`
2. `OOMKilled`: the model and KV cache do not fit. Lower `VLLM_CPU_KVCACHE_SPACE` or raise the memory limit in `k8s/llm/deployment.yaml` (vLLM only).
3. Pod not ready for a long time: the first start downloads the model. Watch `kubectl -n heart-risk logs deploy/llm -c pull-model -f`.
4. If you switched to vLLM and it does not get ready: this machine is too small or too slow for it. In `argocd/apps/llm.yaml` set `path: k8s/llm-ollama` again (through a PR).

### The agent is slow
Signals: `AgentLatencySLOBreach`, "Latency" panel p95 > 45 s.
1. "Saturation" panel: if `vLLM waiting` > 0, requests queue for the LLM. The CPU is full.
2. "Tokens per chat request": if it jumped, a change made requests bigger. Check the last PR
   (`PROMPT_STYLE`, prompt text, `ANSWER_MODE`; `llm` instead of `template` adds a second LLM call to every patient chat).
3. Short term: lower `MAX_OUTPUT_TOKENS`. Long term: see [COST.md](COST.md).

### Data drift
Signals: `InputFeatureDrift`, "Input drift (PSI per feature)" panel over 0.25.
1. Find the feature with the highest PSI. `curl` risk-api `/drift` for the numbers.
2. Real change in patients (new hospital, new age group): the model may be less accurate. Collect labelled data and retrain (Part 1 pipeline, promotion gate).
3. Data bug (for example cholesterol sent in mmol/L instead of mg/dl): fix the client.

### Many blocked messages
Check `guardrail_blocks_total` by reason. `too_long`: a client sends huge texts. `prompt_injection`: someone attacks.
`ungrounded_risk`: the LLM tried to invent a percentage. If this grows after a model or prompt change, run the golden set and consider rolling back.

### Argo CD shows `OutOfSync`
Someone changed the cluster by hand. Argo CD will put it back to what Git says. Change Git, not the cluster.
During the demo fault injection we pause auto-sync on purpose; `.\scripts\inject-fault.ps1 -Restore` turns it back on.

## Roll back

Undo the deploy commit. Argo CD deploys the old images. `main` is protected, so this goes through a pull request:

```powershell
git checkout main; git pull
git log --oneline -- k8s/agent/kustomization.yaml
git checkout -b rollback
git revert --no-edit <commit-id>
git commit --amend -m "rollback: previous agent version"   # removes [skip ci], so the PR gets its checks
git push -u origin rollback
# open the PR, wait for the green checks (10-15 min), then squash-merge it with [skip ci] in the title
```

`[skip ci]` matters: without it, CI would build the current code again and deploy it over the rollback.
Then fix or revert the bad code in a normal PR.

**Emergency (cannot wait for CI):** the repo owner sets the ruleset to *Disabled* (Settings → Rules → Rulesets →
`protect-main`), merges the rollback PR, and sets it back to *Active* right away.

## Release a change to the agent (prompt, model, code)

1. Open a pull request.
2. CI runs the unit tests and then the **golden-set evaluation** with the real LLM. If a score drops under
   `agent/eval/thresholds.json`, the PR is blocked (by the [GitHub ruleset](EVALUATION.md#make-the-gate-block-the-merge-github-setup-once)); the job summary shows which cases failed.
3. After merge, CI builds and scans the images, pushes them and writes the new tags into `k8s/`.
4. Argo CD syncs and Kubernetes does a rolling update (2 pods, no downtime).

## Useful commands

| Task | Command |
|---|---|
| All pods | `kubectl -n heart-risk get pods` |
| Agent logs | `kubectl -n heart-risk logs -l app=heart-agent` |
| LLM logs | `kubectl -n heart-risk logs deploy/llm` |
| Dependency check | `curl http://localhost:8080/status` |
| Drift numbers | `kubectl -n heart-risk port-forward svc/heart-risk-api 8000:80` then `curl localhost:8000/drift` |
| Demo traffic | `python scripts/traffic.py` |
| Fault injection | `.\scripts\inject-fault.ps1 -Fault risk-api-down` / `-Restore` |
| Run the golden set locally | `cd agent; python -m eval.run_eval` |
