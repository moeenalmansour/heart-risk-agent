# Opens every UI on localhost. Leave this window open during the demo (Ctrl+C stops all).
$jobs = @(
    @{ Name = "Agent chat   http://localhost:8080";  Args = "-n heart-risk port-forward svc/heart-agent 8080:80" },
    @{ Name = "Grafana      http://localhost:3000 (admin / admin)"; Args = "-n monitoring port-forward svc/monitoring-stack-grafana 3000:80" },
    @{ Name = "Jaeger       http://localhost:16686"; Args = "-n heart-risk port-forward svc/jaeger 16686:16686" },
    @{ Name = "Prometheus   http://localhost:9090";  Args = "-n monitoring port-forward svc/monitoring-stack-kube-prom-prometheus 9090:9090" },
    @{ Name = "Alertmanager http://localhost:9093";  Args = "-n monitoring port-forward svc/monitoring-stack-kube-prom-alertmanager 9093:9093" },
    @{ Name = "Argo CD      https://localhost:8443"; Args = "-n argocd port-forward svc/argocd-server 8443:443" }
)
foreach ($job in $jobs) { Write-Host $job.Name }
$secret = kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" 2>$null
if ($secret) {
    $password = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($secret))
    Write-Host "Argo CD login: admin / $password"
}

# A port-forward dies when its pod is replaced (for example by an Argo CD sync), so restart it
try {
    while ($true) {
        foreach ($job in $jobs) {
            if (-not $job.Process -or $job.Process.HasExited) {
                $job.Process = Start-Process kubectl -ArgumentList $job.Args -NoNewWindow -PassThru
            }
        }
        Start-Sleep 3
    }
} finally {
    $jobs | ForEach-Object { $_.Process } | Stop-Process -ErrorAction SilentlyContinue
}
