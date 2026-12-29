# Run once after creating the GitHub repo: replaces OWNER with your GitHub username.
param([Parameter(Mandatory = $true)][string]$Username)

$root = Split-Path -Parent $PSScriptRoot
$files = @("README.md", "argocd/root.yaml", "k8s/risk-api/kustomization.yaml", "k8s/agent/kustomization.yaml") +
    (Get-ChildItem (Join-Path $root "argocd/apps") -Filter *.yaml | ForEach-Object { "argocd/apps/" + $_.Name })

foreach ($file in $files) {
    $path = Join-Path $root $file
    $text = [IO.File]::ReadAllText($path)
    $text = $text.Replace("ghcr.io/OWNER/", "ghcr.io/$($Username.ToLower())/")
    $text = $text.Replace("github.com/OWNER/", "github.com/$Username/")
    [IO.File]::WriteAllText($path, $text)
    Write-Host "updated $file"
}
