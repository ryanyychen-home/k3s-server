output "argocd_url" {
  description = "Trial Argo CD URL, after configuring the dedicated Cloudflare Tunnel."
  value       = "https://${local.argocd_application.spec.source.helm.valuesObject.server.ingress.hostname}"
}

output "terraform_workspace_name" {
  description = "Dedicated HCP workspace; never initialize this root against home-k3s."
  value       = "ovh-k3s-trial"
}
