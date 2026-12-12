# Terraform: Argo CD and GitOps

The only Terraform entry point is `terraform/argocd/`. It uses the standard
Kubernetes and Helm providers to manage:

- The `argocd` namespace.
- The initial Argo CD Helm installation.
- The `apps` and `cluster` root Applications, through the applications Helm chart.

Argo CD then reconciles platform and application manifests from Git, including
its own chart configuration and upgrades. Terraform deliberately ignores changes
to the initial Argo CD release after installation so those owners do not conflict.

VM provisioning, K3s installation and upgrades, host configuration, and application
data migration remain outside Terraform. No SSH installer, custom provider,
compiler, Terragrunt, or OVH API credentials are required by this configuration.

## Prerequisites

1. An existing, running K3s cluster.
2. A local kubeconfig and context for that cluster. For production, keep the SSH
   API forward running as described in the [operations guide](../docs/operations.md).
3. The required cluster credentials for applications: the GitHub App repository
   credential template, Cloudflare tunnel token, and Mahjong admin Secret. The
   [GitHub App guide](../docs/github-app-access.md) and operations guide document
   those prerequisites; this Terraform configuration does not create them.

## Run

From `terraform/argocd/`, copy `terraform.tfvars.example` to `terraform.tfvars` and
set the kubeconfig path, context, repository URL, and revision. Then run:

```sh
terraform init
terraform fmt -check
terraform validate
terraform plan
terraform apply
```

For the existing OVH cluster, keep using its current state; do not initialize a
second independent state or re-import resources already managed here.

## Production state

The active local state is `terraform/argocd/ovhcloud.tfstate`. Its normal protected
backup is `C:/Users/Ryan/.kube/ovhcloud-bootstrap.tfstate`. State and local variable
files are excluded from Git. The directory-relocation backup remains at
`C:/Users/Ryan/.kube/terraform-layout-20261212/`.

Deleting the obsolete SSH VM setup does not destroy resources, uninstall software,
or modify this production state. CI checks formatting and validation only; it
never runs an apply.
