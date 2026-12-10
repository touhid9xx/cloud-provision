output "cluster_name" {
  value       = aws_eks_cluster.this.name
  description = "The EKS cluster name."
}

output "cluster_endpoint" {
  value       = aws_eks_cluster.this.endpoint
  description = "The EKS API endpoint."
}
