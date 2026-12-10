output "argocd_url" {
  description = "Argo CD URL served by OVH Cloud through the existing k3s-server Cloudflare Tunnel."
  value       = "https://${local.argocd_application.spec.source.helm.valuesObject.server.ingress.hostname}"
}

output "terraform_state_file" {
  description = "Isolated local OVH Cloud state; never use the desktop state for this root."
  value       = "ovhcloud.tfstate"
}
