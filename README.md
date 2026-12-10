# home-k3s

Production now runs in the [OVH Cloud environment](environments/ovhcloud/README.md).
Use `environments/ovhcloud/apps/` for new production Application manifests and
`~/.kube/ovhcloud.yaml` for management. The existing Cloudflare tunnel
`k3s-server` and public hostnames are unchanged. Desktop Mahjong and its tunnel
connector are stopped; its storage is retained for recovery.

The top-level `terraform/`, `cluster/`, and `apps/` directories below describe
the retained desktop cluster. Do not enable its tunnel or Mahjong writer while
OVH Cloud is serving production.

This repository bootstraps Argo CD into a local K3s cluster with Terraform, then separates platform software from application repositories:

- [`cluster/`](cluster) contains Argo CD Applications that install Helm charts for cluster-level components.
- [`apps/`](apps) contains Argo CD Applications that point to external workload repositories.

## How ownership works

1. Terraform creates the `argocd` namespace and performs the first `argo-cd` Helm install, including its CRDs.
2. A dependent `argocd-apps` Helm release creates separate `cluster` and `apps` root Applications after those CRDs exist.
3. The `cluster` root discovers [`cluster/argocd.yaml`](cluster/argocd.yaml) and other Helm-backed platform components.
4. The `apps` root discovers external-repository definitions such as [`apps/portfolio.yaml`](apps/portfolio.yaml).
5. The Argo CD child Application renders the same chart and values and becomes the long-term reconciler for Argo CD.
6. Terraform keeps the bootstrap release in state but ignores later release changes, so a Git-managed chart/version change is not reverted by a later `terraform apply`.

The Argo CD chart version, values, and ingress are defined only in `cluster/argocd.yaml`. Terraform reads that file for the first installation, avoiding two copies of the configuration.

To reduce idle memory use, this cluster disables Argo CD's Dex, ApplicationSet controller, and notifications controller. Local admin login, the web UI, and automatic deployment through ordinary `Application` manifests remain available. Before adding SSO through Dex, `ApplicationSet` resources, or Argo CD notification subscriptions, re-enable the corresponding component in `cluster/argocd.yaml`.

## Traefik on K3s

K3s installs Traefik by default, so `install_traefik` is `false`. The Argo CD ingress uses the `traefik` ingress class and is published through Cloudflare Tunnel at `https://argocd.uuchen.dev`.

Only set `install_traefik = true` if this K3s server was installed with `--disable=traefik`. Enabling it while the packaged K3s release exists will cause a Helm release-name conflict.

## Public wildcard routing

Cloudflare Tunnel sends `*.uuchen.dev` to the K3s Traefik service without opening inbound router ports. The apex `uuchen.dev` remains independent and can continue pointing at GitHub Pages.

Create a remotely managed tunnel named `home-k3s` in the Cloudflare dashboard. Add one published application route with:

```text
Hostname:    *.uuchen.dev
Service URL: http://traefik.kube-system.svc.cluster.local:80
```

Leave the HTTP Host Header override empty so Traefik receives the original hostname. Cloudflare terminates public HTTPS; traffic from `cloudflared` to Traefik stays inside the cluster.

Copy only the tunnel token, then store it in the cluster instead of this repository:

```powershell
kubectl --kubeconfig "$HOME\.kube\home-k3s.yaml" create namespace cloudflare --dry-run=client -o yaml | kubectl --kubeconfig "$HOME\.kube\home-k3s.yaml" apply -f -
$TunnelToken = Read-Host 'Cloudflare tunnel token'
kubectl --kubeconfig "$HOME\.kube\home-k3s.yaml" -n cloudflare create secret generic cloudflared-tunnel-token --from-literal="token=$TunnelToken" --dry-run=client -o yaml | kubectl --kubeconfig "$HOME\.kube\home-k3s.yaml" apply -f -
Remove-Variable TunnelToken
```

[`cluster/cloudflared.yaml`](cluster/cloudflared.yaml) installs the local [`charts/cloudflared`](charts/cloudflared) Helm chart after it is committed and pushed. Each public workload still needs an Ingress with a unique hostname such as `portfolio.uuchen.dev`; Traefik returns `404` for hostnames with no matching route.

## Prerequisites

- Terraform 1.6+
- A working kubeconfig for the K3s cluster
- Network access to the Argo and, when enabled, Traefik Helm repositories
- This repository pushed to the URL and revision configured in `terraform.tfvars`

The Windows PC and Mac are both management clients. The K3s server runs only in the Ubuntu VM on the PC. On each client, the default provider configuration expects a local copy of the remote cluster kubeconfig at `~/.kube/home-k3s.yaml`. Keep those copies outside this repository.

First confirm the Ubuntu VM has a LAN address reachable from both clients and that this address is present in the API server certificate. Use the same LAN address in both kubeconfig copies.

### macOS client

Copy the kubeconfig without making the source file world-readable:

```sh
mkdir -p ~/.kube
umask 077
ssh <ubuntu-user>@<VM_LAN_IP> 'sudo cat /etc/rancher/k3s/k3s.yaml' \
  > ~/.kube/home-k3s.yaml
chmod 600 ~/.kube/home-k3s.yaml
yq -i '.clusters[].cluster.server = "https://<VM_LAN_IP>:6443"' \
  ~/.kube/home-k3s.yaml
kubectl --kubeconfig ~/.kube/home-k3s.yaml get nodes
```

### Windows PowerShell client

Open PowerShell and stage a mode-`0600` copy in the Ubuntu user's home directory so that `scp` can read it:

```powershell
$VmLanIp = '<VM_LAN_IP>'
$UbuntuUser = '<ubuntu-user>'
$Remote = "${UbuntuUser}@${VmLanIp}"
$KubeDir = Join-Path $HOME '.kube'
$Kubeconfig = Join-Path $KubeDir 'home-k3s.yaml'

New-Item -ItemType Directory -Force -Path $KubeDir | Out-Null
ssh -t $Remote 'sudo install -m 600 -o "$USER" -g "$(id -gn)" /etc/rancher/k3s/k3s.yaml "$HOME/k3s.yaml.export"'
scp "${Remote}:k3s.yaml.export" $Kubeconfig
ssh $Remote 'rm -f "$HOME/k3s.yaml.export"'

kubectl --kubeconfig $Kubeconfig config set-cluster default --server="https://${VmLanIp}:6443"
kubectl --kubeconfig $Kubeconfig config view --minify -o jsonpath='{.clusters[0].cluster.server}'
Write-Output ''
kubectl --kubeconfig $Kubeconfig get nodes
```

Replace the placeholders on each client. The macOS `yq` expression and Windows `kubectl config set-cluster` command change only the cluster's `server` value; the embedded CA and client credentials remain intact. Do not forward TCP 6443 through the internet router.

## Bootstrap

Do not run `terraform apply` from both clients while using separate local state files. Before alternating between Windows and macOS, configure one shared remote backend with state locking. The backend state may contain sensitive values and must not be committed to Git.

```sh
cd terraform
cp terraform.tfvars.example terraform.tfvars
terraform init
terraform fmt -check
terraform validate
terraform plan
terraform apply
```

Terraform on both clients uses the same per-user path:

```hcl
kubeconfig_path = "~/.kube/home-k3s.yaml"
kube_context    = "default"
```

The kubeconfig's `clusters[].cluster.server` address must be the VM's reachable LAN or Tailscale address, not `127.0.0.1` inside the VM.

If the repository is a fork or the deployment branch is not `main`, change `repository_url` and `repository_revision`. Keep `metadata.namespace` and `spec.destination.namespace` in `cluster/argocd.yaml` aligned with `argocd_namespace`.

## Argo CD access

For shared read-only access to this organization's private repositories, use the [GitHub App setup guide](docs/github-app-access.md) and [PowerShell setup script](scripts/Set-ArgoGitHubApp.ps1). One organization installation and Argo CD credential template cover matching HTTPS repository URLs, including future repositories.

The wildcard Cloudflare Tunnel route sends `argocd.uuchen.dev` to Traefik, which matches the Argo CD Ingress. Protect this administrative hostname with a Cloudflare Access policy.

Use the actual address advertised by the Traefik service:

```sh
kubectl -n kube-system get service traefik
kubectl -n argocd get ingress
```

For access without DNS, use a port-forward:

```sh
kubectl -n argocd port-forward service/argocd-server 8080:80
```

Then open `http://localhost:8080`.

The initial admin password is stored in the cluster:

```sh
kubectl -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath='{.data.password}' | base64 --decode; echo
```

## Verify the handoff

```sh
kubectl -n argocd get applications
kubectl -n argocd get application argocd \
  -o jsonpath='{.status.sync.status}{" / "}{.status.health.status}{"\n"}'
kubectl -n argocd get application apps \
  -o jsonpath='{.status.sync.status}{" / "}{.status.health.status}{"\n"}'
kubectl -n argocd get application cluster \
  -o jsonpath='{.status.sync.status}{" / "}{.status.health.status}{"\n"}'
```

All should converge to `Synced / Healthy`. Subsequent Argo CD upgrades are made by changing `spec.source.targetRevision` in `cluster/argocd.yaml` and pushing the commit.

The existing [`apps/portfolio.yaml`](apps/portfolio.yaml) points at the portfolio source repository. It will not become healthy until that repository contains Kubernetes manifests at the configured path. Use [`apps/application.yaml.example`](apps/application.yaml.example) for more external workloads and [`cluster/helm-application.yaml.example`](cluster/helm-application.yaml.example) for cluster Helm charts.
