#!/usr/bin/env python3
"""Bootstrap a single-node cluster over SSH; run as root on the target VM."""

import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tarfile
import time


KUBECTL = ["/usr/local/bin/k3s", "kubectl"]
MARKER = Path("/var/lib/k3s-terraform/identity")
KUBECONFIG = Path("/etc/rancher/k3s/k3s.yaml")


def run(*args, payload=None, timeout=900):
    # Never echo subprocess input, which can contain credentials.
    result = subprocess.run(
        args, input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, timeout=timeout, check=False,
    )
    if result.returncode:
        raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(args)}")
    return result.stdout


def kubectl(*args, payload=None):
    return run(*KUBECTL, *args, payload=payload)


def apply(resource):
    # Server-side apply avoids embedding a second copy of Secrets in annotations.
    return kubectl("apply", "--server-side", "--field-manager=terraform-vm", "-f", "-",
                   payload=json.dumps(resource))


def namespace(name):
    apply({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": name}})


def secret(namespace_name, name, values, labels=None):
    import base64

    apply({
        "apiVersion": "v1", "kind": "Secret", "type": "Opaque",
        "metadata": {"name": name, "namespace": namespace_name, "labels": labels or {}},
        "data": {key: base64.b64encode(value.encode()).decode() for key, value in values.items()},
    })


def write_private(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as output:
        output.write(contents)


def claim_vm(config):
    if MARKER.exists():
        if MARKER.read_text().strip() != config["cluster_id"]:
            raise RuntimeError("This VM belongs to another cluster identity.")
    else:
        if KUBECONFIG.exists() or Path("/usr/local/bin/k3s").exists():
            raise RuntimeError("Refusing to adopt an existing, unmanaged K3s installation.")
        write_private(MARKER, config["cluster_id"] + "\n")


def install_cluster(config, work):
    installed = None
    if Path("/usr/local/bin/k3s").exists():
        installed = run("/usr/local/bin/k3s", "--version").split()[2]
        if installed != config["k3s_version"]:
            raise RuntimeError("K3s version differs; use a separate, planned upgrade procedure.")
    # Keep the SSH port reachable before enabling the firewall. All other host
    # ingress is blocked; tunnel connections originate from inside the cluster.
    # UFW cannot insert at position 1 while the ruleset is empty.
    run("ufw", "allow", f"{config['ssh_port']}/tcp")
    for port in (80, 443, 6443):
        if port != config["ssh_port"]:
            run("ufw", "insert", "1", "deny", f"{port}/tcp")
    run("ufw", "insert", "1", "allow", f"{config['ssh_port']}/tcp")
    for interface in ("cni0", "flannel.1"):
        run("ufw", "insert", "1", "allow", "in", "on", interface)
    for cidr in ("10.42.0.0/16", "10.43.0.0/16"):
        run("ufw", "insert", "1", "allow", "from", cidr)
    run("ufw", "default", "deny", "incoming")
    run("ufw", "default", "allow", "outgoing")
    run("ufw", "default", "allow", "routed")
    run("ufw", "--force", "enable")

    if installed:
        run("systemctl", "enable", "--now", "k3s")
    else:
        write_private(Path("/etc/rancher/k3s/config.yaml"), json.dumps({
            "node-name": config["cluster_id"],
            "write-kubeconfig-mode": "0600",
            "disable": ["servicelb"],
        }))
        # K3s reads this before its bundled Traefik installation starts.
        write_private(Path("/var/lib/rancher/k3s/server/manifests/traefik-config.yaml"),
                      json.dumps(config["traefik"]))
        installer = work / "install-k3s.sh"
        run("curl", "--fail", "--silent", "--show-error", "--location", "--retry", "3",
            "--output", str(installer),
            f"https://raw.githubusercontent.com/k3s-io/k3s/{config['k3s_version']}/install.sh")
        run("env", f"INSTALL_K3S_VERSION={config['k3s_version']}", "sh", str(installer))
    wait_for_node(config["cluster_id"])


def wait_for_node(name, timeout=300):
    # systemd's service start can finish before the API or Node object exists.
    # kubectl wait alone exits immediately on NotFound or connection refusal.
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            node = json.loads(kubectl("--request-timeout=10s", "get", "node", name, "-o", "json"))
            if any(condition.get("type") == "Ready" and condition.get("status") == "True"
                   for condition in node.get("status", {}).get("conditions", [])):
                return
        except RuntimeError:
            pass
        time.sleep(2)
    raise RuntimeError(f"K3s API/node {name} did not become ready within {timeout} seconds.")


def install_helm(config, work):
    architecture = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine())
    if architecture is None:
        raise RuntimeError("Only amd64 and arm64 VMs are supported.")
    archive_name = f"helm-{config['helm_version']}-linux-{architecture}.tar.gz"
    archive = work / archive_name
    checksum = work / "helm.sha256"
    for name, path in ((archive_name, archive), (archive_name + ".sha256sum", checksum)):
        run("curl", "--fail", "--silent", "--show-error", "--location", "--retry", "3",
            "--output", str(path), "https://get.helm.sh/" + name)
    expected = checksum.read_text().split()[0]
    if not re.fullmatch(r"[a-fA-F0-9]{64}", expected):
        raise RuntimeError("Invalid Helm checksum response.")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected.lower():
        raise RuntimeError("Helm checksum mismatch.")
    # Extract exactly one regular file, without trusting archive paths.
    with tarfile.open(fileobj=io.BytesIO(archive.read_bytes()), mode="r:gz") as bundle:
        member = bundle.getmember(f"linux-{architecture}/helm")
        if not member.isfile():
            raise RuntimeError("Helm binary is not a regular file.")
        binary = work / "helm"
        binary.write_bytes(bundle.extractfile(member).read())
        binary.chmod(0o700)
    return str(binary)


def install_credentials(config):
    for name in ("argocd", "cloudflare", "mahjong-tracker"):
        namespace(name)
    secret("argocd", "github-org-repository-credentials", {
        "type": "git", "url": "https://github.com/ryanyychen-home/",
        "githubAppID": config["github_app_id"],
        "githubAppInstallationID": config["github_installation_id"],
        "githubAppPrivateKey": config["github_app_private_key"],
    }, {"argocd.argoproj.io/secret-type": "repo-creds"})
    secret("cloudflare", "cloudflared-tunnel-token", {"token": config["cloudflare_tunnel_token"]})
    secret("mahjong-tracker", "mahjong-admin", {"password": config["mahjong_admin_password"]})


def bootstrap_argocd(config, work, helm):
    chart = config["argocd"]
    values = work / "argocd-values.json"
    write_private(values, json.dumps(chart["helm"]["valuesObject"]))
    releases = json.loads(run(helm, "list", "--namespace", "argocd", "--all", "--output", "json"))
    release = next((release for release in releases if release["name"] == "argocd"), None)
    if release is None or release["status"] != "deployed":
        run(helm, "upgrade", "--install", "argocd", chart["chart"],
            "--repo", chart["repoURL"], "--version", chart["targetRevision"],
            "--namespace", "argocd", "--values", str(values), "--atomic", "--wait", "--timeout", "10m")
    # Successful retries must not roll Argo CD back after it has upgraded itself.
    kubectl("wait", "--for=condition=Established", "crd/applications.argoproj.io", "--timeout=120s")
    kubectl("-n", "argocd", "rollout", "status", "deployment/argocd-server", "--timeout=300s")
    write_private(MARKER.parent / "applications-started", "true\n")
    # Credentials are ready before either GitOps root can reconcile.
    for root in config["roots"].values():
        apply(root)


def bind_waiting_volumes():
    # A scheduled-only workload (such as backups) may leave its PVC Pending
    # until tomorrow. Bind delayed claims without reading or writing their data.
    claims = json.loads(kubectl("get", "pvc", "--all-namespaces", "-o", "json"))["items"]
    pending = [claim for claim in claims if claim.get("status", {}).get("phase") == "Pending"]
    if not pending:
        return
    classes = json.loads(kubectl("get", "storageclass", "-o", "json"))["items"]
    delayed = {item["metadata"]["name"] for item in classes
               if item.get("volumeBindingMode") == "WaitForFirstConsumer"}
    for claim in pending:
        if claim.get("spec", {}).get("storageClassName") not in delayed:
            continue
        metadata = claim["metadata"]
        name = "bootstrap-storage-" + metadata["uid"][:8]
        namespace_name = metadata["namespace"]
        apply({
            "apiVersion": "v1", "kind": "Pod",
            "metadata": {"name": name, "namespace": namespace_name},
            "spec": {
                "restartPolicy": "Never", "automountServiceAccountToken": False,
                "securityContext": {"runAsNonRoot": True, "runAsUser": 65532,
                                    "seccompProfile": {"type": "RuntimeDefault"}},
                "containers": [{"name": "bind", "image": "registry.k8s.io/pause:3.10",
                                "securityContext": {"allowPrivilegeEscalation": False,
                                                    "capabilities": {"drop": ["ALL"]}},
                                "volumeMounts": [{"name": "volume", "mountPath": "/volume", "readOnly": True}]}],
                "volumes": [{"name": "volume", "persistentVolumeClaim": {"claimName": metadata["name"]}}],
            },
        })
        try:
            kubectl("-n", namespace_name, "wait", "--for=jsonpath={.status.phase}=Bound",
                    "pvc/" + metadata["name"], "--timeout=180s")
        finally:
            kubectl("-n", namespace_name, "delete", "pod", name, "--ignore-not-found", "--wait=true")


def wait_for_applications(config):
    deadline = time.monotonic() + config["health_timeout_seconds"]
    # These child apps must exist, not merely the two root Application objects.
    required = {"apps", "cluster", "argocd", "cloudflared", "traefik-config",
                "mahjong-tracker", "k3s-server-landing"}
    summary = "No applications found"
    while time.monotonic() < deadline:
        bind_waiting_volumes()
        applications = json.loads(kubectl("-n", "argocd", "get", "applications", "-o", "json"))["items"]
        by_name = {app["metadata"]["name"]: app for app in applications}
        unhealthy = []
        for name in sorted(required | by_name.keys()):
            status = by_name.get(name, {}).get("status", {})
            sync = status.get("sync", {}).get("status", "Missing")
            health = status.get("health", {}).get("status", "Missing")
            if sync != "Synced" or health != "Healthy":
                unhealthy.append(f"{name}: {sync}/{health}")
        if not unhealthy:
            # Roots can be Synced before children are usable; verify workloads too.
            for namespace_name, deployment in (("cloudflare", "cloudflared"),
                                                ("mahjong-tracker", "mahjong-tracker"),
                                                ("k3s-server-landing", "k3s-server-landing")):
                if namespace_name in ("cloudflare", "mahjong-tracker"):
                    # Environment-variable Secrets are only reread by new pods.
                    kubectl("-n", namespace_name, "rollout", "restart", f"deployment/{deployment}")
                kubectl("-n", namespace_name, "rollout", "status", f"deployment/{deployment}", "--timeout=120s")
            return
        summary = "; ".join(unhealthy)
        time.sleep(10)
    raise RuntimeError("Applications did not become Synced/Healthy: " + summary)


def main(configuration_path):
    if os.geteuid() != 0:
        raise RuntimeError("Run this bootstrap as root through sudo.")
    work = configuration_path.parent
    config = json.loads(configuration_path.read_text())
    MARKER.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (MARKER.parent / "bootstrap.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        claim_vm(config)
        print("Preparing K3s and the host firewall", flush=True)
        install_cluster(config, work)
        os.environ["KUBECONFIG"] = str(KUBECONFIG)
        helm = install_helm(config, work)
        print("Installing cluster credentials", flush=True)
        install_credentials(config)
        print("Bootstrapping Argo CD and waiting for applications", flush=True)
        bootstrap_argocd(config, work, helm)
        wait_for_applications(config)
        print("Cluster bootstrap completed; applications are Synced and Healthy", flush=True)


if __name__ == "__main__":
    try:
        main(Path(sys.argv[1]))
    except Exception as error:
        print(f"Bootstrap failed: {error}", file=sys.stderr)
        sys.exit(1)
