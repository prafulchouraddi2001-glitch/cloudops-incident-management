output "repository_name" {
  description = "Dhyasora ECR repository name"
  value       = aws_ecr_repository.dhyasora.name
}

output "repository_url" {
  description = "Dhyasora ECR repository URL"
  value       = aws_ecr_repository.dhyasora.repository_url
}

output "repository_arn" {
  description = "Dhyasora ECR repository ARN"
  value       = aws_ecr_repository.dhyasora.arn
}
