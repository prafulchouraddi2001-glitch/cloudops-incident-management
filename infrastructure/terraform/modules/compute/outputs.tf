output "instance_id" {
  description = "ID of the CloudOps EC2 instance"
  value       = aws_instance.cloudops.id
}

output "instance_public_ip" {
  description = "Public IP address of the CloudOps EC2 instance"
  value       = aws_instance.cloudops.public_ip
}

output "instance_private_ip" {
  description = "Private IP address of the CloudOps EC2 instance"
  value       = aws_instance.cloudops.private_ip
}
