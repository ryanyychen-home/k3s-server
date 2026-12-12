variable "ssh_host" {
  description = "Address of the existing Debian/Ubuntu VM. No cloud-provider API is used."
  type        = string
}

variable "ssh_user" {
  type    = string
  default = "ubuntu"
}

variable "ssh_port" {
  type    = number
  default = 22
  validation {
    condition     = var.ssh_port >= 1 && var.ssh_port <= 65535 && floor(var.ssh_port) == var.ssh_port
    error_message = "Use a valid TCP port."
  }
}

variable "ssh_private_key_path" {
  description = "Local unencrypted SSH key path. Contents are only read by the SSH connection."
  type        = string
}

variable "ssh_host_key" {
  description = "VM's SSH host public key, verified using the provider console or another trusted channel."
  type        = string
  validation {
    condition     = can(regex("^ssh-(ed25519|rsa) ", var.ssh_host_key)) || can(regex("^ecdsa-sha2-", var.ssh_host_key))
    error_message = "Provide an SSH host public key, not a fingerprint or known_hosts line."
  }
}

variable "cluster_id" {
  description = "Unique stable identity for this VM, also used as the Kubernetes node name."
  type        = string
  validation {
    condition     = can(regex("^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$", var.cluster_id))
    error_message = "Use a DNS label of at most 63 lowercase letters, digits, or hyphens."
  }
}

variable "k3s_version" {
  description = "Explicit pinned K3s release, for example v1.34.3+k3s1. Upgrades are deliberately separate."
  type        = string
  validation {
    condition     = can(regex("^v[0-9]+\\.[0-9]+\\.[0-9]+\\+k3s[0-9]+$", var.k3s_version))
    error_message = "Pin an exact K3s release."
  }
}

variable "helm_version" {
  type    = string
  default = "v3.19.0"
  validation {
    condition     = can(regex("^v3\\.[0-9]+\\.[0-9]+$", var.helm_version))
    error_message = "Pin a Helm 3 release."
  }
}

variable "repository_url" {
  type    = string
  default = "https://github.com/ryanyychen-home/k3s-server.git"
}

variable "repository_revision" {
  type    = string
  default = "main"
}

variable "github_app_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]+$", var.github_app_id))
    error_message = "Use the numeric GitHub App ID."
  }
}

variable "github_installation_id" {
  type = string
  validation {
    condition     = can(regex("^[0-9]+$", var.github_installation_id))
    error_message = "Use the numeric GitHub App installation ID."
  }
}

variable "github_app_private_key" {
  type      = string
  sensitive = true
  ephemeral = true
}

variable "cloudflare_tunnel_token" {
  description = "Token for a wired Cloudflare tunnel with DNS/routes and Access already configured."
  type        = string
  sensitive   = true
  ephemeral   = true
}

variable "mahjong_admin_password" {
  type      = string
  sensitive = true
  ephemeral = true
  validation {
    condition     = length(var.mahjong_admin_password) >= 12
    error_message = "Use at least 12 characters."
  }
}

variable "bootstrap_revision" {
  description = "Increment to reapply credentials or retry health checks. Secret values are deliberately not hashed into state."
  type        = string
  default     = "1"
}

variable "health_timeout_seconds" {
  type    = number
  default = 900
  validation {
    condition     = var.health_timeout_seconds >= 60 && var.health_timeout_seconds <= 3600 && floor(var.health_timeout_seconds) == var.health_timeout_seconds
    error_message = "Use an integer timeout between 60 and 3600 seconds."
  }
}
