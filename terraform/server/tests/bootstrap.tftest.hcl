variables {
  ssh_host                = "203.0.113.10"
  ssh_private_key_path    = "scripts/bootstrap.py" # Plan only; never used to connect.
  ssh_host_key            = "ssh-ed25519 FAKE_TEST_HOST_KEY"
  cluster_id              = "test-cluster"
  k3s_version             = "v1.34.3+k3s1"
  github_app_id           = "123"
  github_installation_id  = "456"
  github_app_private_key  = "FAKE_TEST_PRIVATE_KEY"
  cloudflare_tunnel_token = "FAKE_TEST_TUNNEL_TOKEN"
  mahjong_admin_password  = "FAKE_TEST_PASSWORD"
}

run "fresh_vm" {
  command = plan

  assert {
    condition     = local.configuration.roots.apps.spec.source.repoURL == var.repository_url && local.configuration.roots.cluster.spec.source.targetRevision == var.repository_revision
    error_message = "Both GitOps roots must use the configured repository and revision."
  }

  assert {
    condition     = local.configuration.traefik.kind == "HelmChartConfig" && local.configuration.argocd.chart == "argo-cd"
    error_message = "Bootstrap must reuse the Git-managed platform configuration."
  }
}
