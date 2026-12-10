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
  description = "Bucket name (also the Name tag)."
}

variable "config" {
  type        = any
  default     = {}
  description = "Optional overrides: bucket (defaults to name)."
}

resource "aws_s3_bucket" "this" {
  bucket = try(var.config.bucket, var.name)

  tags = {
    Name      = var.name
    ManagedBy = "cloud-provision"
  }
}
