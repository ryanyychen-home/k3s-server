# OVH Cloud operations

| Setting | Value |
| --- | --- |
| VPS | `15.204.83.248`, Ubuntu, SSH user `ubuntu` |
| SSH alias / Kubernetes node | `ovhcloud` |
| Kubeconfig / context | `~/.kube/ovhcloud.yaml` / `ovhcloud` |
| API endpoint in local kubeconfig | `https://127.0.0.1:16443` over SSH |
| Argo CD Terraform root | `terraform/argocd/` |
| Terraform state | Local `ovhcloud.tfstate`, excluded from Git |
| Platform / app roots | `cluster/`, `apps/` |
| Existing Cloudflare tunnel | `k3s-server`, ID `4c57fa4e-69ac-4283-852d-31b4f6139ffb` |
| Connector | One replica on OVH Cloud |
| Connector manifest | `manifests/cloudflared/deployment.yaml` |
| Tunnel Secret | `cloudflare/cloudflared-tunnel-token`, key `token` |

## Deployments and management

Use the [repository deployment guide](../README.md#deploy-an-application)
and [Application templates](../templates/) for new workloads. Argo CD
reconciles the top-level `apps/` and `cluster/` directories from `main`.

K3s is an enabled system service. Bundled Traefik is internal (`ClusterIP`),
with its HelmChartConfig managed by the `traefik-config` Application. Ingress
status reports the internal service hostname. The existing Cloudflare wildcard
route points to `http://traefik.kube-system.svc.cluster.local:80`.

Argo CD is at `https://argocd.uuchen.dev`, protected by Cloudflare Access.
Its admin password was preserved during migration; the initial bootstrap
password Secret is not the current login credential.

Public Kubernetes API and web ports are blocked. Keep this SSH forward running
in a separate terminal before using kubectl or Terraform:

```sh
ssh -N -L 127.0.0.1:16443:127.0.0.1:6443 ovhcloud
```

Verify the target explicitly:

```sh
kubectl --kubeconfig ~/.kube/ovhcloud.yaml --context ovhcloud get nodes
kubectl --kubeconfig ~/.kube/ovhcloud.yaml --context ovhcloud -n argocd get applications
```

The node should be `ovhcloud` and Applications should be `Synced / Healthy`.
Keep credentials, private keys, tokens, state, and database copies outside Git.

## Terraform bootstrap

Terraform expects a working K3s cluster and a local kubeconfig. Provision the VM,
install K3s, and configure host access separately. The commands below manage
Argo CD and its GitOps roots inside the existing cluster.

Use `terraform/argocd/` for the existing production Argo CD resources. It reads
the chart and values from `../../cluster/argocd.yaml`. Copy
`terraform.tfvars.example` to `terraform.tfvars` when preparing a management
client, then confirm the kubeconfig and context before planning.

```sh
terraform init
terraform fmt -check
terraform validate
terraform plan -out=ovhcloud.tfplan
terraform apply ovhcloud.tfplan
```

State remains local because HCP Terraform was unreachable during bootstrap.
Use the management computer that owns `ovhcloud.tfstate` until migrating it to
a dedicated remote workspace. Never initialize a second independent state for
the same cluster. The retired desktop's HCP workspace remains separate.

The state backup is `C:/Users/Ryan/.kube/ovhcloud-bootstrap.tfstate`. Refresh
that protected backup after Terraform state changes.

## Data and backups

For Prometheus access, retention, storage, and resource limits, see the
[monitoring guide](monitoring.md). Monitoring history uses its own local PVC;
application backups are described below.

Mahjong uses the `mahjong-data` and `mahjong-backups` PVCs on this VPS. Its daily
backup CronJob validates SQLite integrity and retains up to 30 snapshots.
These backups share the VPS failure domain, so copy them off-server regularly.
The cutover snapshot is stored at `C:/Users/Ryan/.kube/ovhcloud-migration/`;
it is not an automatically refreshed off-server backup.

For the migration record, retained desktop configuration, and recovery
requirements, see [desktop retirement and recovery](desktop-retirement.md).
