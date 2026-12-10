output "key_id" {
  value       = aws_kms_key.this.key_id
  description = "The KMS key ID."
}

output "key_arn" {
  value       = aws_kms_key.this.arn
  description = "The KMS key ARN."
}
