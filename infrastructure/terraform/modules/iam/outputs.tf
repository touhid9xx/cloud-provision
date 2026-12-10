output "role_arn" {
  value       = aws_iam_role.this.arn
  description = "The IAM role ARN."
}

output "role_name" {
  value       = aws_iam_role.this.name
  description = "The IAM role name."
}
