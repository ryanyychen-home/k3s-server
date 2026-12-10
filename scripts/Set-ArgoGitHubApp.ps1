param(
    [Parameter(Mandatory)][ValidatePattern('^\d+$')][string]$AppId,
    [Parameter(Mandatory)][ValidatePattern('^\d+$')][string]$InstallationId,
    [Parameter(Mandatory)][string]$PrivateKeyPath,
    [string]$Kubeconfig = (Join-Path $HOME '.kube/ovhcloud.yaml'),
    [string]$KubeContext = 'ovhcloud'
)

$ErrorActionPreference = 'Stop'
$keyPath = (Resolve-Path -LiteralPath $PrivateKeyPath).Path
$privateKey = [System.IO.File]::ReadAllText($keyPath)
if ($privateKey -notmatch '-----BEGIN (RSA )?PRIVATE KEY-----') {
    throw 'Select the PEM private key downloaded from the GitHub App settings.'
}

# Send the key through stdin, never as a command argument or output.
# Server-side apply avoids copying the key into a last-applied annotation.
try {
    $credentialSecret = @{
        apiVersion = 'v1'
        kind = 'Secret'
        metadata = @{
            name = 'github-org-repository-credentials'
            namespace = 'argocd'
            labels = @{ 'argocd.argoproj.io/secret-type' = 'repo-creds' }
        }
        type = 'Opaque'
        stringData = @{
            type = 'git'
            url = 'https://github.com/ryanyychen-home/'
            githubAppID = $AppId
            githubAppInstallationID = $InstallationId
            githubAppPrivateKey = $privateKey
        }
    }
    # Use data for stable server-side field ownership across key rotations.
    $encodedData = @{}
    foreach ($entry in $credentialSecret.stringData.GetEnumerator()) {
        $encodedData[$entry.Key] = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($entry.Value))
    }
    $credentialSecret.Remove('stringData')
    $credentialSecret['data'] = $encodedData
    $credentialSecret | ConvertTo-Json -Depth 6 -Compress |
        kubectl --kubeconfig $Kubeconfig --context $KubeContext apply --server-side --field-manager=argocd-github-setup -f -
    if ($LASTEXITCODE -ne 0) { throw 'Could not install the Argo CD repository credential template.' }
    Write-Host 'Organization repository credentials installed. Use HTTPS GitHub URLs in Argo CD Applications.'
} finally {
    $privateKey = $null
    $credentialSecret = $null
    $encodedData = $null
}
