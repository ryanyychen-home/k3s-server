# Terraform entry points

Run Terraform from the directory for the software you intend to manage. This
parent directory is an index, not a Terraform root.

```text
terraform/
  argocd/       Existing Argo CD resources and their production state
  server/       SSH-based VM setup and host software configuration
```

| Directory | Connection | Current responsibility | Local state |
| --- | --- | --- | --- |
| `argocd/` | Kubernetes kubeconfig and SSH API forward | Existing Argo CD namespace, initial Helm release, and root Applications | `argocd/ovhcloud.tfstate` |
| `server/` | SSH details in `server/terraform.tfvars` | K3s and initial GitOps setup on a clean Linux VM; existing-host adoption is being prepared | `server/vm.tfstate` |

The two entry points have distinct state ownership. Argo CD owns the application
and platform manifests after bootstrap. Do not run the clean-VM setup against the
existing production installation or duplicate its Argo CD resources in another
state. Existing-host adoption must first match the live settings and prove a
no-change baseline.

Each directory contains its own `terraform.tfvars.example`; its real local
`terraform.tfvars` file and state files are ignored by Git. See the
[server bootstrap guide](../docs/vm-bootstrap.md) and
[production operations guide](../docs/operations.md).

## Directory relocation

The existing Argo CD entry point moved from `terraform/` to `terraform/argocd/`.
The SSH entry point moved from `terraform-vm/` to `terraform/server/`.
Production state was moved byte-for-byte, including its lineage and serial. A
protected copy was taken at `C:/Users/Ryan/.kube/terraform-layout-20261212/`.
Existing management variables and provider caches moved with their respective
entry points. Old saved plans must not be applied after a directory relocation;
generate a new plan from the appropriate directory.

Terragrunt is not needed for these two entry points: there is no set of duplicated
environment configurations or shared dependency outputs to orchestrate. Add a
reusable Terraform module and environment directories if multiple servers later
need the same configuration; reconsider Terragrunt when that duplication exists.
