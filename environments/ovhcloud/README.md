# OVH Cloud production cluster

Production moved from the desktop to OVH Cloud on December 10, 2026 (UTC).

| Setting | Value |
| --- | --- |
| VPS | `15.204.83.248`, Ubuntu, SSH user `ubuntu` |
| SSH alias / node | `ovhcloud` |
| Terraform root | `environments/ovhcloud/terraform/` |
| Terraform state | Local `ovhcloud.tfstate`, excluded from Git |
| Kubeconfig / context | `~/.kube/ovhcloud.yaml` / `ovhcloud` |
| Platform / app roots | `environments/ovhcloud/cluster/`, `environments/ovhcloud/apps/` |
| Argo CD | `https://argocd.uuchen.dev` |
| Landing | `https://landing.uuchen.dev` |
| Mahjong | `https://mahjong.uuchen.dev` |
| Existing Cloudflare tunnel | `k3s-server`, ID `4c57fa4e-69ac-4283-852d-31b4f6139ffb` |
| Connector | One replica on OVH Cloud; zero on desktop |
| Tunnel Secret | `cloudflare/cloudflared-tunnel-token`, key `token` |

## Deployment and management

Add ordinary Application manifests under this environment's `apps/` directory
and push to main. Argo CD reconciles them on OVH Cloud. Application repositories
continue to own their workloads and image digests. Do not add new production
apps to the top-level desktop `apps/` directory.

K3s runs as an enabled system service. Traefik is internal (`ClusterIP`), with
its configuration managed by `cluster/traefik.yaml`. Its ingress status reports
the internal service hostname so Argo CD can assess health without a public
load balancer. Cloudflare reaches `http://traefik.kube-system.svc.cluster.local:80`.
The existing `*.uuchen.dev` tunnel route and production DNS were preserved.
Argo CD retains its existing Cloudflare Access policy and admin password.

The temporary `ovhcloud` tunnel and `landing-ovhcloud.uuchen.dev` route were used
for initial verification; production uses the existing `k3s-server` tunnel.
The temporary tunnel has no running connector after the move.

Public Kubernetes API and web ports remain blocked. Manage through SSH:

```sh
ssh -N -L 127.0.0.1:16443:127.0.0.1:6443 ovhcloud
kubectl --kubeconfig ~/.kube/ovhcloud.yaml --context ovhcloud get nodes
```

Keep SSH forwarding running in a separate terminal. The local kubeconfig uses
`https://127.0.0.1:16443`; never overwrite the retained desktop kubeconfig.
Keep credentials, private keys, tokens, state, and database copies outside Git.

## Terraform bootstrap

Use only `environments/ovhcloud/terraform/` for this cluster. Its state is local
because HCP Terraform was unreachable during bootstrap. Run from this management
computer until migrating to a dedicated remote workspace; never initialize a
second independent state for the same cluster. The desktop HCP workspace
`home-k3s` remains separate.

```sh
terraform init
terraform fmt -check
terraform validate
terraform plan -out=ovhcloud.tfplan
terraform apply ovhcloud.tfplan
```

The bootstrap state is also backed up securely at
`C:/Users/Ryan/.kube/ovhcloud-bootstrap.tfstate`. Refresh that backup after any
Terraform state changes.

## Data and backups

Mahjong uses the OVH Cloud `mahjong-data` and `mahjong-backups` PVCs. The desktop
writer was stopped before creating a consistent SQLite backup. Restore integrity
and every table's row count matched, including 19 players and 38 sessions.
Backup history was copied, and a fresh OVH Cloud backup Job completed successfully.
The existing admin credential was transferred securely.

The final database and backup archive are retained outside the server and Git at
`C:/Users/Ryan/.kube/ovhcloud-migration/`, protected with the kubeconfig's ACL.
The daily CronJob writes to the VPS backup PVC. These daily copies still share
the VPS failure domain; the migration snapshot is the current off-server copy.
Keep copying backups off-server as production data changes.

## Desktop retirement and recovery

The desktop tunnel has `replicaCount: 0`. Its Mahjong Application overrides the
deployment to zero replicas and suspends backups. Both settings are committed,
so Argo CD will not restart them accidentally. Desktop PVCs remain intact.
The Hyper-V VM may be shut down once public checks pass. Retain its files until
normal Argo CD login and Mahjong workflows have also been checked.

Do not reconnect the desktop as a second active backend: its database becomes
stale as soon as new writes reach OVH Cloud. A rollback requires pausing OVH
writes, backing up and restoring the current OVH database to the desktop,
verifying it, and then moving the existing tunnel connector back. Never start
both independent database writers behind the same tunnel.
