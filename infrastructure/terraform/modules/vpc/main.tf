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
  description = "Name tag for the VPC."
}

variable "config" {
  type        = any
  default     = {}
  description = "Optional overrides: cidr_block (default 10.0.0.0/16)."
}

resource "aws_vpc" "this" {
  cidr_block           = try(var.config.cidr_block, "10.0.0.0/16")
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = {
    Name      = var.name
    ManagedBy = "cloud-provision"
  }
}

resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id

  tags = {
    Name      = "${var.name}-igw"
    ManagedBy = "cloud-provision"
  }
}
