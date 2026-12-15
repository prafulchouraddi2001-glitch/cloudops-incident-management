variable "name_prefix" {
  description = "Prefix used for CloudOps compute resource names"
  type        = string
}

variable "ami_id" {
  description = "AMI ID for the CloudOps EC2 instance"
  type        = string
}

variable "instance_type" {
  description = "EC2 instance type"
  type        = string
}

variable "subnet_id" {
  description = "Subnet ID for the CloudOps EC2 instance"
  type        = string
}

variable "security_group_id" {
  description = "Security group ID attached to the EC2 instance"
  type        = string
}

variable "tags" {
  description = "Common resource tags"
  type        = map(string)
  default     = {}
}

variable "user_data" {
  description = "EC2 bootstrap script content"
  type        = string
  default     = ""
}
