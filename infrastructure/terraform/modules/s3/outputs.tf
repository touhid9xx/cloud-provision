output "bucket_id" {
  value       = aws_s3_bucket.this.id
  description = "The bucket name."
}

output "bucket_arn" {
  value       = aws_s3_bucket.this.arn
  description = "The bucket ARN."
}
