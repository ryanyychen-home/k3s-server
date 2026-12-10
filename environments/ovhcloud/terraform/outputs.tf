output "argocd_url" {
  description = "OVH Cloud Argo CD URL, after configuring the dedicated Cloudflare Tunnel."
  value       = "https://${local.argocd_application.spec.source.helm.valuesObject.server.ingress.hostname}"
}

output "terraform_state_file" {
  description = "Isolated local OVH Cloud state; never use the desktop state for this root."
  value       = "ovhcloud.tfstate"
}
