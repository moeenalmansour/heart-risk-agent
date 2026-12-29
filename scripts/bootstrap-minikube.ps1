# Full GitOps setup: minikube + Argo CD + every app from Git (argocd/root.yaml).
# Needs: Docker Desktop with at least 12 GB memory and 6 CPUs (Settings > Resources).
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

# PowerShell does not stop when a program like kubectl fails, so we check after each step
function Assert-Ok([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed. Fix the error above and run this script again." }
}

# 11g and not 12g: Docker Desktop set to 12 GB really offers about 11.7 GB
minikube start --driver=docker --cpus=6 --memory=11g --disk-size=40g
Assert-Ok "minikube start"

kubectl create namespace argocd --dry-run=client -o yaml | kubectl apply -f -
Assert-Ok "Creating the argocd namespace"
kubectl apply -n argocd --server-side -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
Assert-Ok "Installing Argo CD"
kubectl -n argocd rollout status deployment/argocd-server --timeout=300s
Assert-Ok "Waiting for Argo CD"

kubectl apply -n argocd -f argocd/root.yaml
Assert-Ok "Creating the root app"

Write-Host ""
Write-Host "Argo CD is now creating: monitoring-stack, tracing, llm, risk-api, agent, monitoring."
Write-Host "The first start downloads several GB of images and the model (1 GB). It can take 20 minutes or more."
Write-Host "Watch it:  kubectl get applications -n argocd ; kubectl -n heart-risk get pods -w"
Write-Host "Then run:  .\scripts\port-forward.ps1"
