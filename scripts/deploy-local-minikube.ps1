# Backup (no GitHub or GHCR needed, but internet the first time): build the images on this laptop and deploy
# them with kubectl and helm. Use it if the GitOps path is broken on demo day.
# If the Argo CD cluster already exists, run "minikube delete" first (the two setups would fight).
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

# PowerShell does not stop when a program like kubectl fails, so we check after each step
function Assert-Ok([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed. Fix the error above and run this script again." }
}

# Safe to run when minikube is already running. 11g: Docker set to 12 GB really offers about 11.7 GB
minikube start --driver=docker --cpus=6 --memory=11g --disk-size=40g
Assert-Ok "minikube start"

# 1. Train the Part 1 model and pass the promotion gate
Push-Location risk-api
if (-not (Test-Path .venv)) {
    python -m venv .venv
    .\.venv\Scripts\pip install -r requirements-train.txt
}
$env:MLFLOW_TRACKING_URI = "sqlite:///mlflow.db"
.\.venv\Scripts\python -m training.train
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Training failed" }
.\.venv\Scripts\python -m training.promote
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "Promotion gate failed" }
Pop-Location

# 2. Monitoring stack (Prometheus, Grafana, Alertmanager)
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm upgrade --install monitoring-stack prometheus-community/kube-prometheus-stack `
    --version 96.9.0 -n monitoring --create-namespace -f k8s/monitoring/helm-values.yaml --wait --timeout 10m
Assert-Ok "Installing the monitoring stack"

# 3. Build our two images inside minikube
docker build -t risk-api:local risk-api
Assert-Ok "Building risk-api"
docker build -t agent:local agent
Assert-Ok "Building agent"
minikube image load risk-api:local
Assert-Ok "Loading risk-api"
minikube image load agent:local
Assert-Ok "Loading agent"

# 4. Deploy everything
kubectl create namespace heart-risk --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -k k8s/tracing
Assert-Ok "Deploying tracing"
kubectl apply -k k8s/llm-ollama
Assert-Ok "Deploying llm"
kubectl apply -k k8s/risk-api
Assert-Ok "Deploying risk-api"
kubectl apply -k k8s/agent
Assert-Ok "Deploying agent"
kubectl apply -k k8s/monitoring
Assert-Ok "Deploying monitoring"
kubectl -n heart-risk set image deployment/heart-risk-api api=risk-api:local
kubectl -n heart-risk set image deployment/heart-agent agent=agent:local
kubectl -n heart-risk rollout status deployment/heart-risk-api --timeout=300s
Assert-Ok "Starting risk-api"
kubectl -n heart-risk rollout status deployment/heart-agent --timeout=300s
Assert-Ok "Starting agent"
Write-Host "Waiting for the LLM (the first start downloads several GB, this can take 10 to 40 minutes)..."
kubectl -n heart-risk rollout status deployment/llm --timeout=3600s
Assert-Ok "Starting the LLM (see it with: kubectl -n heart-risk describe pod -l app=llm)"
kubectl -n heart-risk get pods,svc
Write-Host "Now run: .\scripts\port-forward.ps1"
