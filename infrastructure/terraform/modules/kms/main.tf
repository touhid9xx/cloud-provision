terraform {
  required_version = ">= 1.9"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0, < 6.0"
    }
  }
}

variable "name" {
  type        = string
  description = "Name tag for the KMS key."
}

variable "config" {
  type        = any
  default     = {}
  description = "Optional overrides: enable_key_rotation (default true), deletion_window_in_days (default 30)."
}

resource "aws_kms_key" "this" {
  description             = "Cloud Provision key for ${var.name}"
  enable_key_rotation     = try(var.config.enable_key_rotation, true)
  deletion_window_in_days = try(var.config.deletion_window_in_days, 30)

  tags = {
    Name      = var.name
    ManagedBy = "cloud-provision"
  }
}
