terraform {
  required_version = ">= 1.9"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0, < 6.0"
    }
  }
}

# Placeholder-grade module: broker subnet IDs must be supplied via config.
# Floci's MSK emulation is control-plane only today; the module exists so
# requests validate and plan, with apply recorded as failed until the
# emulator (or a real account) can host brokers. See modules/README.md.

variable "name" {
  type        = string
  description = "Cluster name."
}

variable "config" {
  type        = any
  default     = {}
  description = "Required at apply: subnet_ids. Optional: kafka_version, number_of_broker_nodes, instance_type, kms_key_arn."
}

resource "aws_msk_cluster" "this" {
  cluster_name           = var.name
  kafka_version          = try(var.config.kafka_version, "3.7.0")
  number_of_broker_nodes = try(var.config.number_of_broker_nodes, 3)

  broker_node_group_info {
    instance_type   = try(var.config.instance_type, "kafka.t3.small")
    client_subnets  = try(var.config.subnet_ids, [])
    security_groups = try(var.config.security_groups, [])
    storage_info {
      ebs_storage_info {
        volume_size = try(var.config.volume_size, 100)
      }
    }
  }

  tags = {
    Name      = var.name
    ManagedBy = "cloud-provision"
  }
}
