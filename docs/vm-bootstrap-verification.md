# Fresh-VM bootstrap verification

Verified on December 12, 2026 using a disposable Multipass/Hyper-V Ubuntu VM.
The final test started from a newly created image with no K3s binary or cluster
data. Only SSH authorization was prepared on the target before Terraform ran.

## Environment

| Component | Tested value |
| --- | --- |
| OS | Ubuntu 24.04.5 LTS, amd64 |
| VM | 4 vCPU, 6 GiB RAM, 20 GiB disk |
| Terraform | 1.17.3, executed from Windows |
| K3s | v1.34.3+k3s1 |
| Helm | v3.19.0 |
| Argo CD chart | 10.9.2 |

## Results

- A saved Terraform plan applied successfully: **1 added, 0 changed, 0 destroyed**.
  Bootstrap completed in **71 seconds**, including OS dependencies, firewall,
  K3s installation, cluster credentials, Argo CD, application reconciliation,
  storage binding, and deployment readiness checks.
- The `apps`, `cluster`, `argocd`, `traefik-config`, `cloudflared`,
  `mahjong-tracker`, and `k3s-server-landing` Applications all reached
  **Synced / Healthy**. The Cloudflare connector had zero desired replicas for
  isolation, as described below.
- The real Mahjong and landing-page container images ran successfully.
- Requests through Traefik with the application Host headers returned:
  - Landing page: **HTTP 200**.
  - Mahjong `/api/health`: **HTTP 200**, `{"ok":true}`.
  - Argo CD `/healthz`: **HTTP 200**, `ok`.
- Both `mahjong-data` and `mahjong-backups` PVCs reached **Bound**.
- SSH port 22 remained reachable from the management host; ports 80, 443, and
  6443 were blocked. K3s was enabled as a systemd service.
- A subsequent Terraform plan returned **No changes**, exit code 0. This checks
  Terraform configuration stability; it is not OS drift detection.
- Supplied test service secrets and the SSH private key were absent from the
  saved plan's JSON/archive members and the final state file.
- Terraform formatting/validation, one Terraform plan test, and nine Python
  regression tests passed.

## Failures found and corrected

1. Terraform negotiated ECDSA on the standard Ubuntu SSH server, so pinning only
   its Ed25519 key produced a host-key mismatch. The example and setup guide now
   use the independently verified ECDSA public key. Verification stays enabled.
2. `ufw insert 1` failed on an empty ruleset. Bootstrap now creates the SSH allow
   rule before inserting higher-priority rules.
3. The K3s service started before its API/Node object was ready. Bootstrap now
   retries connection refusal and missing nodes before checking Ready status.
4. The bundled Traefik chart ignored the previous nested ingress-endpoint value.
   The shared HelmChartConfig now supplies the supported CLI argument, allowing
   ingress status and Argo CD health to converge.
5. Scheduled backup storage remained Pending until its first consumer. Bootstrap
   now binds delayed claims using temporary read-only consumer pods and removes
   those pods afterward. No SQLite import or application data restoration occurs.

## Isolation and limits

The test used local Git fixture repositories containing copies of the platform
and application manifests. Repository URLs pointed to an isolated fixture Git
server. The Cloudflare connector was scaled to zero, and all supplied service
credentials were fake. Real application images and the Argo CD Helm repository
were used.

This verifies clean-VM provisioning, GitOps reconciliation, application startup,
storage, and internal HTTP routing. It does **not** verify GitHub App authentication,
Cloudflare token validity, public DNS, tunnel routing, or Access policies.

Production was not contacted or changed. The existing OVH Terraform state retained
its original lineage and serial 6. Disposable test VMs were removed after evidence
was collected. The existing unrelated Multipass VM was left unchanged.
