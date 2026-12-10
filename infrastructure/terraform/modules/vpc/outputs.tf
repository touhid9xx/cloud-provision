output "vpc_id" {
  value       = aws_vpc.this.id
  description = "The VPC ID."
}

output "internet_gateway_id" {
  value       = aws_internet_gateway.this.id
  description = "The internet gateway ID."
}
