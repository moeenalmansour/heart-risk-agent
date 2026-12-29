# Fault injection for the live demo.
#   .\scripts\inject-fault.ps1 -Fault risk-api-down   # the agent's tool breaks
#   .\scripts\inject-fault.ps1 -Fault llm-down        # the LLM disappears
#   .\scripts\inject-fault.ps1 -Fault drift           # strange patients arrive (data drift)
#   .\scripts\inject-fault.ps1 -Restore               # give control back to Git (Argo CD heals)
#
# Argo CD selfHeal would undo a "kubectl scale" within seconds, so for the two "down"
# faults we first pause automatic sync for that app. -Restore turns it back on.
param(
    [ValidateSet("risk-api-down", "llm-down", "drift")][string]$Fault,
    [switch]$Restore
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
$noAutoSync = '{"spec":{"syncPolicy":{"automated":null}}}'

function Pause-Sync([string]$app) {
    kubectl -n argocd patch application heart-risk-root --type merge -p $noAutoSync | Out-Null
    kubectl -n argocd patch application $app --type merge -p $noAutoSync | Out-Null
    Write-Host "Paused Argo CD auto-sync for $app"
}

if ($Restore) {
    kubectl apply -n argocd -f argocd/root.yaml
    kubectl -n argocd annotate application heart-risk-root argocd.argoproj.io/refresh=hard --overwrite | Out-Null
    Write-Host "Argo CD is back in control. It will restore what Git says in a few seconds."
    Write-Host "Watch: kubectl -n heart-risk get pods -w"
    exit 0
}

switch ($Fault) {
    "risk-api-down" {
        Pause-Sync "risk-api"
        kubectl -n heart-risk scale deployment/heart-risk-api --replicas=0
    }
    "llm-down" {
        Pause-Sync "llm"
        kubectl -n heart-risk scale deployment/llm --replicas=0
    }
    "drift" {
        Write-Host "Sending 120 unusual patients straight to risk-api (older, high cholesterol)..."
        $job = Start-Process kubectl -ArgumentList "-n heart-risk port-forward svc/heart-risk-api 8000:80" -NoNewWindow -PassThru
        Start-Sleep 3
        python scripts/traffic.py --drift --count 120 --risk-api http://localhost:8000
        Stop-Process -Id $job.Id
    }
}
Write-Host "Fault '$Fault' injected. Now send chats (python scripts/traffic.py) and watch Grafana and Jaeger."
