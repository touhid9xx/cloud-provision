terraform {
  required_version = ">= 1.9"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0, < 6.0"
    }
  }
}

# Placeholder-grade module: valid HCL that plans, but a real cluster needs a
# caller-supplied IAM role ARN and subnet IDs via config, which Floci's
# EKS emulation does not meaningfully support yet. Becomes a real module
# when the target environment can run clusters (see modules/README.md).

variable "name" {
  type        = string
  description = "Cluster name."
}

variable "config" {
  type        = any
  default     = {}
  description = "Required at apply: role_arn, subnet_ids. Optional: version (default 1.30)."
}

resource "aws_eks_cluster" "this" {
  name     = var.name
  role_arn = try(var.config.role_arn, "")
  version  = try(var.config.version, "1.30")

  vpc_config {
    subnet_ids = try(var.config.subnet_ids, [])
  }

  tags = {
    Name      = var.name
    ManagedBy = "cloud-provision"
  }
}
