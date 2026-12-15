output "cloudops_instance_id" {
  description = "CloudOps EC2 instance ID"
  value       = module.compute.instance_id
}

output "cloudops_instance_public_ip" {
  description = "CloudOps EC2 public IP address"
  value       = module.compute.instance_public_ip
}

output "cloudops_instance_private_ip" {
  description = "CloudOps EC2 private IP address"
  value       = module.compute.instance_private_ip
}

output "cloudops_security_group_id" {
  description = "CloudOps security group ID"
  value       = module.security.security_group_id
}
