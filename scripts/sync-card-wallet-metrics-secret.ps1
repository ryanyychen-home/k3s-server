param(
    [string]$Kubeconfig = "$env:USERPROFILE/.kube/ovhcloud.yaml",
    [string]$Context = 'ovhcloud'
)

$ErrorActionPreference = 'Stop'
$kubectlArgs = @('--kubeconfig', $Kubeconfig, '--context', $Context)
$sourceJson = & kubectl @kubectlArgs -n card-wallet get secret card-wallet-secrets -o json
if ($LASTEXITCODE -ne 0) { throw 'Could not read the existing app metrics credential.' }
$sourceSecret = ($sourceJson -join "`n") | ConvertFrom-Json
$metricsToken = $sourceSecret.data.METRICS_BEARER_TOKEN
if (-not $metricsToken) { throw 'The app metrics credential is empty.' }

# Copy only the metrics token, never the Django signing key or account credentials.
# Keep the token in memory and stdin; do not write a manifest or command-line value.
$manifest = @{
    apiVersion = 'v1'
    kind = 'Secret'
    metadata = @{ name = 'card-wallet-metrics'; namespace = 'monitoring' }
    type = 'Opaque'
    data = @{ token = $metricsToken }
}
$manifest | ConvertTo-Json -Depth 5 | & kubectl @kubectlArgs apply --server-side --field-manager=card-wallet-monitoring -f -
if ($LASTEXITCODE -ne 0) { throw 'Could not store the Prometheus metrics credential.' }
