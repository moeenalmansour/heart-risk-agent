# HeartCheck: an LLM agent on top of our heart-risk model

![CI](https://github.com/moeenalmansour/heart-risk-agent/actions/workflows/ci.yml/badge.svg)

AI381 Machine Learning Operations, **Project Part 2: LLM and Agent Extension, Operated**.
Team: [docs/TEAM.md](docs/TEAM.md)

A doctor describes a patient in English or Arabic. An LLM agent running **inside our minikube cluster**
(Ollama on CPU, Qwen2.5-1.5B-Instruct) reads the 13 measurements and calls our **Part 1 model as a tool**.
Then it explains the result. It can also answer questions from a small knowledge base (RAG).
Everything is delivered with GitOps (Argo CD), traced (OpenTelemetry → Jaeger), monitored
(Prometheus + Grafana, SLO + burn-rate alerts), tested with a golden set in CI, and costed.

## Where each requirement is

| Requirement | Where |
|---|---|
| LLM served with **Ollama** inside minikube, with the justification and our vLLM on CPU tests | [k8s/llm-ollama/](k8s/llm-ollama/deployment.yaml), [k8s/llm/](k8s/llm/deployment.yaml), [MODEL-MEMO.md](docs/MODEL-MEMO.md#serving-choice-ollama-after-testing-vllm) |
| RAG / tool-calling **agent that uses the Part 1 model as a tool** | [agent/app/agent.py](agent/app/agent.py), [tools.py](agent/app/tools.py), [rag.py](agent/app/rag.py), [risk-api/](risk-api/) |
| **GitOps** with Argo CD | [argocd/root.yaml](argocd/root.yaml) (app of apps), [argocd/apps/](argocd/apps/) |
| **Tracing** of LLM, retrieval and tool calls | [agent/app/telemetry.py](agent/app/telemetry.py), [k8s/tracing/](k8s/tracing/jaeger.yaml), [architecture.md](docs/architecture.md#trace-of-one-request-what-you-see-in-jaeger) |
| **Golden-set evaluation in CI** | [agent/eval/](agent/eval/), [.github/workflows/ci.yml](.github/workflows/ci.yml) (job `eval`), [EVALUATION.md](docs/EVALUATION.md) |
| **Guardrails** (PII, prompt injection, input limits) | [agent/app/guardrails.py](agent/app/guardrails.py), [EVALUATION.md](docs/EVALUATION.md#guardrails) |
| **Grafana dashboard** (golden signals, tokens, drift), **SLO + alert** | [k8s/monitoring/](k8s/monitoring/), [SLO.md](docs/SLO.md) |
| **Cost report** with one optimisation measured before and after | [COST.md](docs/COST.md) |
| **Memo** comparing LLMs (quality, Arabic, latency, cost, licence, data residency) | [MODEL-MEMO.md](docs/MODEL-MEMO.md) |
| Demo plan, runbook | [DEMO.md](docs/DEMO.md), [RUNBOOK.md](docs/RUNBOOK.md), [architecture.md](docs/architecture.md) |

## Project structure

```
risk-api/        Part 1 service (FastAPI + Logistic Regression), now with /metrics, tracing and drift (PSI)
agent/
  app/           the agent: main.py (API + chat page), agent.py, llm.py, tools.py, rag.py, guardrails.py, telemetry.py
  knowledge/     RAG documents (the 13 measurements, the model and its limits), English + Arabic
  eval/          golden_set.jsonl (36 cases), run_eval.py (the CI gate), thresholds.json
  tests/         unit tests with a fake LLM (fast)
k8s/
  llm/           vLLM on CPU, for a stronger machine (not used by default)
  llm-ollama/    the LLM server we use: Ollama (Deployment, Service, PVC for the model)
  risk-api/      Part 1 model service
  agent/         the agent (NodePort 30090)
  tracing/       Jaeger
  monitoring/    SLO rules + alerts (PrometheusRule), Grafana dashboard (ConfigMap)
argocd/          root.yaml + apps/ (app of apps)
scripts/         minikube setup, port-forward, fault injection, demo traffic
docs/            architecture, SLO, evaluation, cost, model memo, runbook, demo, team
```

## Run on your computer (no Kubernetes)

You need Python 3.12 and [Ollama](https://ollama.com) with `ollama pull qwen2.5:1.5b`.

```powershell
# 1. Part 1 model service
cd risk-api
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest
$env:MLFLOW_TRACKING_URI = "sqlite:///mlflow.db"
python -m training.train; python -m training.promote
uvicorn app.main:app --port 8000          # leave running

# 2. The agent (new terminal)
cd agent
python -m venv .venv; .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest
uvicorn app.main:app --port 8080          # open http://localhost:8080

# 3. The golden-set gate (same command as CI)
python -m eval.run_eval
```

Defaults: `LLM_BASE_URL=http://localhost:11434/v1`, `LLM_MODEL=qwen2.5:1.5b`, `RISK_API_URL=http://localhost:8000`.

## Run on minikube (GitOps)

Docker Desktop needs at least **12 GB memory and 6 CPUs**, so a laptop with 16 GB RAM or more. Check it with `docker info`
("Total Memory" must be about 11.7 GiB):

- **Windows (WSL 2):** there is no slider. Create the file `C:\Users\<you>\.wslconfig` with the three lines below, run
  `wsl --shutdown`, then start Docker Desktop again.
- **Mac:** Docker Desktop → Settings → Resources.

```ini
[wsl2]
memory=12GB
processors=6
```

If PowerShell says that running scripts is disabled, run `Set-ExecutionPolicy -Scope Process Bypass` in that window.

```powershell
.\scripts\set-owner.ps1 -Username <github-username>   # once, then commit and push
.\scripts\bootstrap-minikube.ps1                       # minikube + Argo CD + all apps from Git
kubectl -n heart-risk get pods -w                      # the first start downloads several GB
.\scripts\port-forward.ps1                             # chat :8080, Grafana :3000, Jaeger :16686, Argo CD :8443
python scripts/traffic.py                              # demo traffic for the dashboards
```

The images on GHCR must be public: GitHub → Packages → `heart-risk-agent/agent` and
`heart-risk-agent/risk-api` → Package settings → Change visibility → Public.

Backup without GitHub: `.\scripts\deploy-local-minikube.ps1` (needs `helm`, and internet the first time: it downloads several GB).

## API of the agent

| Method | Path | What it does |
|---|---|---|
| GET | `/` | Chat page |
| POST | `/chat` | `{"message": "...", "history": [...]}` → answer, prediction, tools used, tokens, latency, trace id |
| GET | `/health` | The app is running |
| GET | `/ready` | The knowledge base is loaded |
| GET | `/status` | Can the agent reach the LLM and risk-api right now? |
| GET | `/metrics` | Prometheus metrics |

## CI pipeline

1. **test** (risk-api and agent): ruff + pytest
2. **eval**: train the Part 1 model, start risk-api and an LLM (Ollama, same model), run the 36-case
   golden set. **The PR fails if any score is below `agent/eval/thresholds.json`.** To make GitHub also block
   the merge, set up the [branch ruleset](docs/EVALUATION.md#make-the-gate-block-the-merge-github-setup-once) once.
3. **build** (only if 1 and 2 pass): promotion gate, build both images, Trivy scan, push to GHCR
4. **deploy** (on main): write the new tags into `k8s/*/kustomization.yaml`; Argo CD deploys them

> This service is a course project. Its answers are screening estimates from a small, old dataset,
> not medical advice.
