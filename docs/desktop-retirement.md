# Desktop retirement and recovery

The desktop cluster was replaced by OVH Cloud on December 10, 2026. Production
runs from `environments/ovhcloud/`; the old GitOps paths remain in place so a
retained desktop cluster does not interpret a repository reorganization as
resource deletion.

| Retained path | Owner / purpose |
| --- | --- |
| `terraform/` | Desktop bootstrap; HCP Terraform workspace `ryan-personal/home-k3s` |
| `cluster/` | Desktop Argo CD and Cloudflare Applications |
| `apps/` | Desktop workload Applications |
| `~/.kube/home-k3s.yaml` | Separate desktop management credentials |

The desktop Cloudflare Application specifies `replicaCount: 0`. Its Mahjong
Application specifies zero Deployment replicas and suspends the backup CronJob.
The original database and backup PVCs were retained. OVH Cloud uses its own
Terraform state and kubeconfig.

## Migration record

The desktop writer was stopped before the final SQLite backup. The restored
OVH Cloud database passed its integrity check, and every table's row count
matched, including 19 players and 38 sessions at cutover. Backup history was
copied, and a new OVH Cloud backup Job completed successfully.

The cutover database and archive are stored outside Git at
`C:/Users/Ryan/.kube/ovhcloud-migration/`, protected with the kubeconfig's ACL.
They are historical snapshots; ongoing production writes are on OVH Cloud.

A separate tunnel named `ovhcloud` and `landing-ovhcloud.uuchen.dev` were used
for initial verification. Production moved the connector for the existing
`k3s-server` tunnel, preserving its wildcard route and DNS. The separate tunnel
is not used by the production configuration.

## Recovery

Keep the desktop configuration inactive while OVH Cloud serves production.
Before restoring desktop service, pause OVH Cloud writes, create a fresh
consistent backup, restore that current database to the desktop, and verify it.
Only then move the existing tunnel connector back and resume writes on the
chosen server. The old desktop database is not a current rollback copy.

Do not run the retained Terraform root against the OVH Cloud kubeconfig or
combine its HCP state with `environments/ovhcloud/terraform/ovhcloud.tfstate`.
For any deliberate desktop maintenance, pass its kubeconfig and actual context
explicitly; management helpers now default to OVH Cloud.
