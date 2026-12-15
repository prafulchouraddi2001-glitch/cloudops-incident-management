variable "name_prefix" {
  description = "Prefix used for CloudOps security resource names"
  type        = string
}

variable "vpc_id" {
  description = "VPC ID where the CloudOps security group will be created"
  type        = string
}

variable "tags" {
  description = "Common resource tags"
  type        = map(string)
  default     = {}
}
