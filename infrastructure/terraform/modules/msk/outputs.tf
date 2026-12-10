output "cluster_arn" {
  value       = aws_msk_cluster.this.arn
  description = "The MSK cluster ARN."
}
