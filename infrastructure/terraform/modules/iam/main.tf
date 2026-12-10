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
  description = "IAM role name."
}

variable "config" {
  type        = any
  default     = {}
  description = "Optional overrides: service_principal (default ec2.amazonaws.com), path."
}

resource "aws_iam_role" "this" {
  name = var.name
  path = try(var.config.path, "/cloud-provision/")

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = try(var.config.service_principal, "ec2.amazonaws.com")
        }
        Action = "sts:AssumeRole"
      }
    ]
  })

  tags = {
    Name      = var.name
    ManagedBy = "cloud-provision"
  }
}
