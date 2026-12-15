variable "aws_region" {
  description = "AWS region for CloudOps infrastructure"
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Project name used for resource naming and tagging"
  type        = string
  default     = "dhyasora"
}

variable "environment" {
  description = "Deployment environment"
  type        = string
  default     = "dev"
}

variable "instance_type" {
  description = "EC2 instance type for the CloudOps application"
  type        = string
  default     = "t3.small"
}
