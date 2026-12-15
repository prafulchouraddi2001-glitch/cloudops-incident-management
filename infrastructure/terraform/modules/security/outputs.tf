output "security_group_id" {
  description = "ID of the CloudOps security group"
  value       = aws_security_group.cloudops.id
}
