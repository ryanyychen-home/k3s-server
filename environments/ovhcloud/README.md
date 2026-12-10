# OVH Cloud cluster

This independent K3s cluster leaves the desktop cluster on the existing
top-level `terraform/`, `cluster/`, and `apps/` configuration.

| Setting           | Desktop                    | OVH Cloud                          |
| ----------------- | -------------------------- | ---------------------------------- |
| Terraform root    | `terraform/`               | `environments/ovhcloud/terraform/` |
| Terraform state   | HCP workspace `home-k3s`   | Local `ovhcloud.tfstate`           |
| Local kubeconfig  | `~/.kube/home-k3s.yaml`    | `~/.kube/ovhcloud.yaml`            |
| Platform root     | `cluster/`                 | `environments/ovhcloud/cluster/`   |
| Application root  | `apps/`                    | `environments/ovhcloud/apps/`      |
| Argo CD hostname  | `argocd.uuchen.dev`        | `argocd-ovhcloud.uuchen.dev`       |
| Landing hostname  | `landing.uuchen.dev`       | `landing-ovhcloud.uuchen.dev`      |
| Cloudflare Tunnel | Existing home tunnel       | New `ovhcloud` tunnel              |
| Tunnel Secret     | `cloudflared-tunnel-token` | `cloudflared-ovhcloud-token`       |

## Server and credentials

Use Ubuntu Server, a dedicated SSH key, and a unique node name `ovhcloud`.
Install a standalone K3s server with its bundled Traefik and containerd. Do not
join the desktop cluster or copy its K3s node token.

Keep management SSH available while blocking public access to the Kubernetes
API, kubelet, and overlay ports. Preserve required pod/service networking and
outbound connectivity. Use Tailscale or an SSH tunnel for cluster management.

The bundled Traefik service is configured as `ClusterIP` by
`manifests/traefik/helmchartconfig.yaml`, managed by the `traefik-config`
Application. This avoids public host-port listeners; the Cloudflare connector
reaches Traefik through its internal service. Apply this configuration during
bootstrap before creating public application routes.

For SSH forwarding, keep local port 16443 forwarded to `127.0.0.1:6443` on the
VPS. Securely copy its kubeconfig to `~/.kube/ovhcloud.yaml`, set the server to
`https://127.0.0.1:16443`, and rename its context to `ovhcloud`. Keep forwarding
active for kubectl and Terraform. Never overwrite the desktop kubeconfig.

Install the read-only GitHub App credential template in the new `argocd`
namespace using `scripts/Set-ArgoGitHubApp.ps1` with the OVH `-Kubeconfig`.
Keep private keys, kubeconfigs, and tokens outside Git. Use the new cluster's
own generated Argo CD admin credentials.

## Cloudflare Tunnel

Create a separate remotely managed tunnel `ovhcloud`, with these routes:

- `argocd-ovhcloud.uuchen.dev` -> `http://traefik.kube-system.svc.cluster.local:80`
- `landing-ovhcloud.uuchen.dev` -> `http://traefik.kube-system.svc.cluster.local:80`

Leave the HTTP Host Header override empty. Do not add wildcard routes or change
production DNS or the home tunnel. Protect OVH Cloud Argo CD hostname with
Cloudflare Access before publishing it; port-forwarding is available meanwhile.

In the new cluster's `cloudflare` namespace, create Secret
`cloudflared-ovhcloud-token` with key `token`. Enter the token through a secure
prompt and stdin, never in Git or command arguments. OVH Cloud uses one
connector to reduce memory use.

## Terraform bootstrap

OVH Cloud uses a fresh local state file `ovhcloud.tfstate` because HCP Terraform
was unreachable during setup. It is excluded from Git. Back up this file
securely and run Terraform only from this management computer until the state
is migrated to a dedicated HCP workspace. Never copy the desktop state here or
run this root from another computer with an independent state file.

From `environments/ovhcloud/terraform/`, copy `terraform.tfvars.example` to
`terraform.tfvars`, then run:

```sh
terraform init
terraform fmt -check
terraform validate
terraform plan -out=ovhcloud.tfplan
terraform apply ovhcloud.tfplan
```

Before applying, confirm the kubeconfig identifies the OVH node and the plan
only creates bootstrap resources. Argo CD then reconciles this environment's
directories. The landing app reuses the existing image with a OVH Cloud
Ingress hostname. Dex, ApplicationSets, and notifications remain disabled.

## Verification and cutover

Verify the node is Ready, all OVH Cloud Applications are Synced/Healthy, OVH Cloud
hostnames work, and production remains healthy on the desktop. Test deployments
and a VPS reboot before committing to the new host.

This configuration does not deploy Mahjong Tracker or copy production data.
Test stateful workloads with a separate app and consistent database copy. A PVC
does not migrate data. Keep off-server database backups. Later production
cutover requires a final backup with writes paused, a verified restore, and an
explicit routing change. Keep the desktop for rollback, accounting for new
writes after cutover.
