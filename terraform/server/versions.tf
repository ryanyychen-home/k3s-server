terraform {
  required_version = ">= 1.10.0"

  # One working directory/backend per VM. Never point this at ovhcloud.tfstate.
  backend "local" {
    path = "vm.tfstate"
  }
}
