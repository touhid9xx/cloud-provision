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
  description = "Cluster ID (also the Name tag)."
}

variable "config" {
  type        = any
  default     = {}
  description = "Optional overrides: engine (default redis), node_type (default cache.t3.micro), num_cache_nodes (default 1), parameter_group_name."
}

resource "aws_elasticache_cluster" "this" {
  cluster_id           = var.name
  engine               = try(var.config.engine, "redis")
  node_type            = try(var.config.node_type, "cache.t3.micro")
  num_cache_nodes      = try(var.config.num_cache_nodes, 1)
  parameter_group_name = try(var.config.parameter_group_name, null)
  port                 = 6379

  tags = {
    Name      = var.name
    ManagedBy = "cloud-provision"
  }
}
