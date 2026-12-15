locals {
  common_tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "Terraform"
    Application = "Dhyasora Operations Platform"
  }

  name_prefix = "${var.project_name}-${var.environment}"
}
