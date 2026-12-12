locals {
  argocd = yamldecode(file("${path.module}/../../cluster/argocd.yaml"))
  roots = {
    for name in ["apps", "cluster"] : name => {
      apiVersion = "argoproj.io/v1alpha1"
      kind       = "Application"
      metadata   = { name = name, namespace = "argocd" }
      spec = {
        project = "default"
        source = {
          repoURL        = var.repository_url
          targetRevision = var.repository_revision
          path           = name
          directory      = { recurse = false }
        }
        destination = { server = "https://kubernetes.default.svc", namespace = "argocd" }
        syncPolicy = {
          automated   = { prune = true, selfHeal = true }
          syncOptions = ["CreateNamespace=true", "ApplyOutOfSyncOnly=true"]
        }
      }
    }
  }
  configuration = {
    cluster_id             = var.cluster_id
    ssh_port               = var.ssh_port
    k3s_version            = var.k3s_version
    helm_version           = var.helm_version
    argocd                 = local.argocd.spec.source
    roots                  = local.roots
    github_app_id          = var.github_app_id
    github_installation_id = var.github_installation_id
    health_timeout_seconds = var.health_timeout_seconds
    # Apply before Argo CD so Traefik never exposes host web ports during startup.
    traefik = yamldecode(file("${path.module}/../../manifests/traefik/helmchartconfig.yaml"))
  }
}

resource "terraform_data" "bootstrap" {
  triggers_replace = {
    host          = var.ssh_host
    user          = var.ssh_user
    host_key      = var.ssh_host_key
    configuration = sha256(jsonencode(local.configuration))
    script        = filesha256("${path.module}/scripts/bootstrap.py")
    revision      = var.bootstrap_revision
  }

  connection {
    type        = "ssh"
    host        = var.ssh_host
    user        = var.ssh_user
    port        = var.ssh_port
    private_key = file(pathexpand(var.ssh_private_key_path))
    host_key    = var.ssh_host_key
    timeout     = "5m"
  }

  provisioner "remote-exec" {
    inline = ["umask 077; mkdir -m 700 /tmp/k3s-bootstrap-${self.id}"]
  }

  provisioner "file" {
    source      = "${path.module}/scripts/bootstrap.py"
    destination = "/tmp/k3s-bootstrap-${self.id}/bootstrap.py"
  }

  provisioner "file" {
    content = jsonencode(merge(local.configuration, {
      github_app_private_key  = var.github_app_private_key
      cloudflare_tunnel_token = var.cloudflare_tunnel_token
      mahjong_admin_password  = var.mahjong_admin_password
    }))
    destination = "/tmp/k3s-bootstrap-${self.id}/configuration.json"
  }

  provisioner "remote-exec" {
    inline = [<<-SHELL
      set -eu
      task_dir=/tmp/k3s-bootstrap-${self.id}
      trap 'sudo -n rm -rf -- "$task_dir"' EXIT HUP INT TERM
      . /etc/os-release
      case "$ID" in ubuntu|debian) ;; *) echo 'Requires Ubuntu or Debian with systemd.' >&2; exit 1;; esac
      sudo -n apt-get update -qq
      sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 curl ca-certificates ufw tar
      sudo -n python3 -u "$task_dir/bootstrap.py" "$task_dir/configuration.json"
    SHELL
    ]
  }
}

output "cluster" {
  value = {
    host       = var.ssh_host
    node       = var.cluster_id
    argocd_url = "https://${local.argocd.spec.source.helm.valuesObject.server.ingress.hostname}"
  }
  depends_on = [terraform_data.bootstrap]
}
