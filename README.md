# K3s server

GitOps configuration for the OVH Cloud server. Terraform bootstraps Argo CD;
Argo CD then manages platform components and applications from Git.

## Repository layout

| Path | Purpose |
| --- | --- |
| `apps/` | Production Application manifests pointing at workload repositories |
| `cluster/` | Argo CD, Cloudflare Tunnel, and Traefik configuration Applications |
| `manifests/` | Platform resources managed by those Applications |
| [`terraform/`](terraform/README.md) | Server setup over SSH and existing Argo CD configuration, organized as separate entry points |
| `templates/` | Starting points for workload and Helm Applications |
| `scripts/` | Management helpers |

See the [OVH Cloud operations guide](docs/operations.md) for server
access, Terraform state, and backups. The [desktop retirement notes](docs/desktop-retirement.md)
record the retired server and its recovery requirements.

To set up a new cluster after obtaining a VM from any provider, use the
[VM bootstrap guide](docs/vm-bootstrap.md). Terraform installs K3s, supplies
cluster credentials, and starts Argo CD without a local Kubernetes connection.
The existing production root and state remain separate.

Enter the VM's SSH details and service credentials in
`terraform/server/terraform.tfvars` using the provided example. From `terraform/server/`,
run `terraform init`, `terraform plan`, and `terraform apply`. Apply connects to
the unconfigured VM over SSH and installs the software; no VM-provider API or
resource import is involved.

## Deploy an application

1. Put Kubernetes manifests in the application's own repository. The workload
   owns its Deployment, Service, Ingress, storage, and image digest.
2. Copy [`templates/application.yaml.example`](templates/application.yaml.example)
   to `apps/<app-name>.yaml`.
3. Set the Application name, repository URL, manifest path, and destination
   namespace. Install any required Secrets in that namespace before startup.
4. Give the workload's Ingress a hostname under `uuchen.dev`, using the
   `traefik` ingress class, then commit and push to `main`.

Argo CD discovers the Application automatically. For platform Helm charts,
copy [`templates/helm-application.yaml.example`](templates/helm-application.yaml.example)
into `cluster/` instead.

For private organization repositories, use the existing read-only GitHub App
integration. See [GitHub App access](docs/github-app-access.md) for setup or rotation.

## Traffic and access

| Site | URL |
| --- | --- |
| Argo CD | https://argocd.uuchen.dev |
| Landing | https://landing.uuchen.dev |
| Mahjong Tracker | https://mahjong.uuchen.dev |

The existing Cloudflare tunnel `k3s-server` routes `*.uuchen.dev` to
`http://traefik.kube-system.svc.cluster.local:80`. New applications normally
need only an Ingress; the wildcard route and DNS already exist. Leave the
HTTP Host Header override empty so Traefik can match each hostname.

Cloudflare terminates HTTPS. Traefik is internal (`ClusterIP`), and its
configuration is managed by the K3s HelmChartConfig. Argo CD is protected by
Cloudflare Access. The apex `uuchen.dev` is independent of this wildcard route.

## Manage and verify production

Keep the SSH forward running in a separate terminal:

```sh
ssh -N -L 127.0.0.1:16443:127.0.0.1:6443 ovhcloud
```

Then use the production kubeconfig and context explicitly:

```sh
kubectl --kubeconfig ~/.kube/ovhcloud.yaml --context ovhcloud get nodes
kubectl --kubeconfig ~/.kube/ovhcloud.yaml --context ovhcloud -n argocd get applications
kubectl --kubeconfig ~/.kube/ovhcloud.yaml --context ovhcloud get pods -A
```

Applications should reach `Synced / Healthy`. For Argo CD access over the SSH
connection, port-forward its Service and open `http://localhost:8080`:

```sh
kubectl --kubeconfig ~/.kube/ovhcloud.yaml --context ovhcloud -n argocd port-forward service/argocd-server 8080:80
```

## Bootstrap ownership

Terraform creates the Argo CD namespace and initial Helm release, then installs
the `apps` and `cluster` root Applications after the CRDs exist. The production
[`cluster/argocd.yaml`](cluster/argocd.yaml) Application supplies the initial
chart version and values and becomes the long-term owner of that release. Terraform ignores subsequent
changes to that bootstrap release so it does not undo Argo CD's configuration.

K3s manages Traefik itself. Argo CD manages its HelmChartConfig rather than
installing a second Traefik release. Dex, ApplicationSets, and notifications
are disabled because this server uses local Argo CD login and ordinary
Application manifests.

## Validation

CI runs Terraform formatting and validation for the production root. It does
not apply infrastructure. Application image builds and publishing belong to
each workload repository.

From the relevant Terraform entry point, run `terraform fmt -check`,
`terraform validate`, and review `terraform plan` before a bootstrap change.
Keep state files, kubeconfigs, private keys, tunnel tokens, and real `.tfvars`
files outside Git.
