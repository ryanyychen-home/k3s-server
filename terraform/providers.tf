terraform {
  required_version = ">= 1.6.0"

  # Production state was relocated intact from environments/ovhcloud/terraform.
  # State is ignored by Git. Use this management computer until it is migrated.
  backend "local" {
    path = "ovhcloud.tfstate"
  }

  required_providers {
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.17"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.32"
    }
  }
}

provider "kubernetes" {
  config_path    = pathexpand(var.kubeconfig_path)
  config_context = var.kube_context
}

provider "helm" {
  kubernetes {
    config_path    = pathexpand(var.kubeconfig_path)
    config_context = var.kube_context
  }
}
