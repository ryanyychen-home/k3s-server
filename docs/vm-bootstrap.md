# Bootstrap from an existing VM

The workflow passed a [fresh Ubuntu VM integration test](vm-bootstrap-verification.md)
on December 12, 2026. That report records the tested versions, results, and external
integrations that were isolated from the test.

The cloud-specific step ends at obtaining a VM. The `terraform/server/` root connects
over SSH and sets up the OS dependencies, host firewall, K3s, cluster credentials,
Argo CD, and both GitOps roots. It does not use OVH, Hyper-V, or other VM-provider APIs.
No local kubectl, Helm, kubeconfig, or Kubernetes API tunnel is needed to bootstrap.

This is a new-cluster entry point. The existing OVH cluster remains managed by
`terraform/argocd/` and its existing `ovhcloud.tfstate`. Do not apply this new root to that
cluster: it deliberately refuses to adopt an existing unmanaged K3s installation.

## Inputs and account wiring

- A clean Ubuntu 24.04 or Debian 12+ VM with systemd, amd64 or arm64, outbound
  Internet access, sufficient disk/RAM for the applications, SSH key login, and
  passwordless sudo. The provider firewall must allow your SSH connection and
  outbound traffic. This bootstrap configures the guest firewall, not provider ACLs.
- The VM's address, SSH username/port, private key path, and verified SSH host
  public key. Obtain the host key from a trusted provider console; a public
  `ssh-keyscan` alone does not establish its authenticity.
  On a standard Ubuntu SSH server, supply `/etc/ssh/ssh_host_ecdsa_key.pub`.
  Terraform's SSH client negotiates its preferred host-key algorithm independently
  of the pinned key; supplying only an Ed25519 key can produce a key-mismatch error
  when the server also offers ECDSA. Host verification remains enabled.
- An explicit K3s version and a unique, stable cluster identity.
- Existing GitHub App ID, installation ID, and private key with read access to
  the organization repositories. Account registration/consent is described in
  [GitHub App access](github-app-access.md); installing its cluster Secret is automated here.
- A Cloudflare tunnel token with DNS, tunnel routes, and Access policies already
  wired for the hostnames in Git. The current configuration expects `*.uuchen.dev`
  to route to `http://traefik.kube-system.svc.cluster.local:80` and Access protection
  for Argo CD. Cloudflare account resources are not created by this root.
- The Mahjong administrator password.

These are supplied inputs, not commands to run on the VM. Secrets are ephemeral
Terraform variables: Terraform 1.10+ omits their values from saved plans and state.
They are sent over SSH into a mode-0700 staging directory and installed as Kubernetes
Secrets with server-side apply. The final provisioning step removes staging files
on completion or failure; interruption during file upload can leave a private
staging directory that should be removed before handing the VM to another operator.

The `cluster/` and `apps/` manifests are the shared source of application settings,
including domains, namespaces, and child repository revisions. Changing the root
repository input does not rewrite those child manifests. A separate lab domain or
application set requires a corresponding Git revision or repository configuration.

## Run

Use Terraform 1.10+ on the management computer. From `terraform/server/`, copy
`terraform.tfvars.example` to `terraform.tfvars` and fill in the SSH details,
version, and service credentials. Terraform loads this file automatically for
both plan and apply; no environment-variable setup is required.
Select a supported K3s release before deployment; the example is a syntax example,
not an automatically maintained release recommendation.

Then run from `terraform/server/`:

```sh
terraform init
terraform plan -out=vm.tfplan
terraform apply vm.tfplan
```

`plan` previews the bootstrap invocation; it does not connect to the VM or discover
its installed software. `apply` uses the configured SSH connection to upload and
execute the bootstrap. You supply an existing, unconfigured VM: no OVH account
connection, VPS resource, or Terraform import is involved.

Keep `terraform.tfvars` available when applying a saved plan. The ephemeral secret
values are read again from that local file rather than stored in the plan.
The local variables file is ignored by Git. As an alternative, omit secret entries
from that file and supply the corresponding `TF_VAR_*` environment variables.

The default state is `terraform/server/vm.tfstate`, ignored by Git. Use a separate
checkout/working directory and state backend for each VM. For an externally managed
backend, configure that backend before the first apply. Do not reuse or merge the
desktop or existing OVH state. This change does not migrate either existing state.

## What apply does

1. Verify the SSH host key, install OS dependencies, and claim the clean VM with
   a root-owned cluster identity marker. A different identity or an existing
   unmanaged K3s installation is rejected.
2. Configure UFW to allow the supplied SSH port and cluster traffic, block public
   web/API host ports, and permit outbound/forwarded traffic. Existing unrelated
   UFW rules are retained. This is a single-node setup; multi-node networking is
   outside this bootstrap.
3. Install the exact K3s release as an enabled systemd service. Disable ServiceLB
   and stage the Git-managed Traefik ClusterIP configuration before startup.
4. Download and verify the pinned Helm binary against its published SHA-256 checksum.
5. Create the GitHub repository credentials, tunnel token, and Mahjong admin Secret.
6. Install Argo CD using the chart/version/values in `cluster/argocd.yaml`, wait
   for its CRDs and server, then create the `apps` and `cluster` root Applications.
7. Require both roots and all expected child Applications to become Synced/Healthy.
   Bind delayed storage claims for scheduled workloads using temporary read-only
   consumer pods, so backup storage does not remain Pending until its first schedule.
   Restart the workloads that consume Secrets as environment variables and wait
   for their rollouts. Failure or a timeout fails the Terraform apply.

Readiness checks cover in-cluster deployments and GitOps status; they do not verify
external DNS, Cloudflare Access policy correctness, or browser access. Argo CD's
generated initial administrator credential remains in its cluster Secret. Retrieve
it over SSH when first logging in; the bootstrap never prints passwords.

The GitOps roots are Kubernetes resources applied directly over SSH. They are not
the `argocd-apps-bootstrap` Helm release used by the legacy production root.
Argo CD owns subsequent application reconciliation and its own chart configuration.

## Reapply, rotation, and recovery

Terraform tracks the bootstrap invocation and configuration/script hashes through
`terraform_data`. It does not continuously detect OS or Kubernetes drift. Argo CD
handles Git-managed Kubernetes drift; rerun bootstrap checks by incrementing
`bootstrap_revision` or using `terraform apply -replace=terraform_data.bootstrap`.
Also increment the revision after rotating supplied secrets: secret values are not
hashed into state. On a retry, an already-deployed Argo CD release is left at its
current version, avoiding rollback after GitOps upgrades. Changing the K3s pin on
an installed VM is rejected; plan K3s upgrades separately.

Destroying this Terraform root only removes its tracking record. It does not
uninstall K3s, delete application data, revoke account credentials, or delete the VM.
VM lifecycle remains with the VM provider. Keep the root-owned identity marker for
safe retries; do not delete it to force adoption of another installation.

## Application data and tunnel cutover

Application data migration, SQLite imports, and backup restoration are outside
Terraform's scope here. The application repositories own their storage manifests.

Do not run two clusters against the same production tunnel. Cloudflare can route
to either connector. Use separate routing for a test cluster, or retire the old
connector as part of a deliberate production cutover. Account routing and
application data migration are separate from provisioning a server.

## Local checks

```sh
terraform fmt -check -recursive
terraform init -backend=false
terraform validate
terraform test
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

These checks perform no SSH connections and change no live infrastructure. A full
integration check still requires a disposable VM and isolated Cloudflare routing.
