# Desktop retirement and recovery

Production runs on OVH Cloud using the top-level `apps/`, `cluster/`,
`manifests/`, and `terraform/` directories. The former desktop configuration is
retained in Git history at [commit 9256fee](https://github.com/ryanyychen-home/k3s-server/tree/9256fee965c90a4160278952cd97b5c024f39889).
Its separate HCP Terraform workspace is `ryan-personal/home-k3s`; it was not
destroyed or merged into the production state.

The old Hyper-V cluster must stay retired. Its Argo CD roots watched the same
top-level paths, which now contain production configuration. Before ever
starting that cluster again, isolate its tunnel and GitOps reconciliation or
pin its root Applications to the retired commit. It must not reconcile current
`main` against the old desktop database.

## Migration record

The desktop cluster was replaced on December 10, 2026. Its writer was stopped
before the final SQLite backup. The restored OVH Cloud database passed its
integrity check, and every table's row count matched, including 19 players and
38 sessions at cutover. Backup history was copied and a fresh OVH Cloud backup
Job completed successfully. Desktop database and backup PVCs were retained at
retirement; their current existence depends on whether the VM was retained.

The cutover database and archive are outside Git at
`C:/Users/Ryan/.kube/ovhcloud-migration/`, protected with the kubeconfig's ACL.
They are historical snapshots; ongoing production writes are on OVH Cloud.
Production uses the connector for the existing `k3s-server` Cloudflare tunnel,
preserving the wildcard route and DNS.

## Repository layout migration

The OVH Cloud configuration was promoted from `environments/ovhcloud/` to the
top level. Its exact Terraform state lineage was preserved. Argo CD's existing
root Applications were updated in place before the old directories were removed.

A protected pre-migration copy of the state and management settings is at
`C:/Users/Ryan/.kube/k3s-layout-20261210/`. The active state is now
`terraform/argocd/ovhcloud.tfstate`; the standard protected state backup remains
`C:/Users/Ryan/.kube/ovhcloud-bootstrap.tfstate`.

## Recovery

Before restoring desktop service, pause OVH Cloud writes, create a fresh
consistent backup, restore that current database to the desktop, and verify it.
Only then move the existing tunnel connector back and resume writes on the
chosen server. The old desktop database is not a current rollback copy.

Recover old manifests from the retired commit into an isolated checkout rather
than replacing production files on `main`. Never run the desktop HCP state
against OVH Cloud or initialize a second independent state for this VPS.
