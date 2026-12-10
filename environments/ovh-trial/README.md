# OVH trial cluster

This independent K3s cluster leaves the desktop cluster on the existing
top-level `terraform/`, `cluster/`, and `apps/` configuration.

| Setting           | Desktop                    | OVH trial                           |
| ----------------- | -------------------------- | ----------------------------------- |
| Terraform root    | `terraform/`               | `environments/ovh-trial/terraform/` |
| HCP workspace     | `home-k3s`                 | `ovh-k3s-trial`                     |
| Local kubeconfig  | `~/.kube/home-k3s.yaml`    | `~/.kube/ovh-k3s.yaml`              |
| Platform root     | `cluster/`                 | `environments/ovh-trial/cluster/`   |
| Application root  | `apps/`                    | `environments/ovh-trial/apps/`      |
| Argo CD hostname  | `argocd.uuchen.dev`        | `argocd-trial.uuchen.dev`           |
| Landing hostname  | `landing.uuchen.dev`       | `landing-trial.uuchen.dev`          |
| Cloudflare Tunnel | Existing home tunnel       | New `ovh-k3s-trial` tunnel          |
| Tunnel Secret     | `cloudflared-tunnel-token` | `cloudflared-ovh-trial-token`       |

## Server and credentials

Use Ubuntu Server, a dedicated SSH key, and a unique node name `ovhcloud`.
Install a standalone K3s server with its bundled Traefik and containerd. Do not
join the desktop cluster or copy its K3s node token.

Keep management SSH available while blocking public access to the Kubernetes
API, kubelet, and overlay ports. Preserve required pod/service networking and
outbound connectivity. Use Tailscale or an SSH tunnel for cluster management.

For SSH forwarding, keep local port 16443 forwarded to `127.0.0.1:6443` on the
VPS. Securely copy its kubeconfig to `~/.kube/ovh-k3s.yaml`, set the server to
`https://127.0.0.1:16443`, and rename its context to `ovh-trial`. Keep forwarding
active for kubectl and Terraform. Never overwrite the desktop kubeconfig.

Install the read-only GitHub App credential template in the new `argocd`
namespace using `scripts/Set-ArgoGitHubApp.ps1` with the OVH `-Kubeconfig`.
Keep private keys, kubeconfigs, and tokens outside Git. Use the new cluster's
own generated Argo CD admin credentials.

## Cloudflare Tunnel

Create a separate remotely managed tunnel `ovh-k3s-trial`, with these routes:

- `argocd-trial.uuchen.dev` -> `http://traefik.kube-system.svc.cluster.local:80`
- `landing-trial.uuchen.dev` -> `http://traefik.kube-system.svc.cluster.local:80`

Leave the HTTP Host Header override empty. Do not add wildcard routes or change
production DNS or the home tunnel. Protect the trial Argo CD hostname with
Cloudflare Access before publishing it; port-forwarding is available meanwhile.

In the new cluster's `cloudflare` namespace, create Secret
`cloudflared-ovh-trial-token` with key `token`. Enter the token through a secure
prompt and stdin, never in Git or command arguments. This trial uses one
connector to reduce memory use.

## Terraform bootstrap

Create HCP workspace `ovh-k3s-trial` in organization `ryan-personal`, using local
execution mode and fresh state. Do not migrate or reuse the desktop state.

From `environments/ovh-trial/terraform/`, copy `terraform.tfvars.example` to
`terraform.tfvars`, then run:

```sh
terraform init
terraform fmt -check
terraform validate
terraform plan -out=ovh-trial.tfplan
terraform apply ovh-trial.tfplan
```

Before applying, confirm the kubeconfig identifies the OVH node and the plan
only creates bootstrap resources. Argo CD then reconciles this environment's
directories. The landing app reuses the existing image with a trial-only
Ingress hostname. Dex, ApplicationSets, and notifications remain disabled.

## Verification and cutover

Verify the node is Ready, all trial Applications are Synced/Healthy, trial
hostnames work, and production remains healthy on the desktop. Test deployments
and a VPS reboot before committing to the new host.

This configuration does not deploy Mahjong Tracker or copy production data.
Test stateful workloads with a separate app and consistent database copy. A PVC
does not migrate data. Keep off-server database backups. Later production
cutover requires a final backup with writes paused, a verified restore, and an
explicit routing change. Keep the desktop for rollback, accounting for new
writes after cutover.
