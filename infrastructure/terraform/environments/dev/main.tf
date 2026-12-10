terraform {
  required_version = ">= 1.9"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0, < 6.0"
    }
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "name_prefix" {
  type    = string
  default = "dev"
}

variable "floci_endpoint" {
  type        = string
  default     = "http://127.0.0.1:4566"
  description = "Local AWS emulator endpoint (Floci). Empty string targets real AWS with ambient credentials."
}

provider "aws" {
  region                      = var.region
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true

  dynamic "endpoints" {
    for_each = var.floci_endpoint == "" ? [] : [var.floci_endpoint]
    content {
      s3  = endpoints.value
      sts = endpoints.value
      ec2 = endpoints.value
      iam = endpoints.value
      kms = endpoints.value
    }
  }
}

module "data_bucket" {
  source = "../../modules/s3"
  name   = "${var.name_prefix}-data"
  config = {}
}

module "network" {
  source = "../../modules/vpc"
  name   = "${var.name_prefix}-vpc"
  config = {
    cidr_block = "10.0.0.0/16"
  }
}
