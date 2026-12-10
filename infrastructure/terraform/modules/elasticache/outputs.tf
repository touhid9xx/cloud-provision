output "cluster_id" {
  value       = aws_elasticache_cluster.this.cluster_id
  description = "The ElastiCache cluster ID."
}

output "cache_nodes" {
  value       = aws_elasticache_cluster.this.cache_nodes
  description = "The cache node endpoints."
}
