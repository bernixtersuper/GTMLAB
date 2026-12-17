output "region" {
  value = var.region
}

output "api_url" {
  value = "https://${aws_cloudfront_distribution.api.domain_name}"
}

output "ecr_repository" {
  value = aws_ecr_repository.agent.repository_url
}

output "cluster" {
  value = aws_ecs_cluster.main.name
}

output "service" {
  value = aws_ecs_service.agent.name
}

output "task_definition_family" {
  value = aws_ecs_task_definition.agent.family
}

output "task_network" {
  value = {
    subnets         = aws_subnet.public[*].id
    security_groups = [aws_security_group.agent.id]
  }
}

output "organizer_code_secret" {
  value = aws_secretsmanager_secret.organizer_code.name
}

output "deploy_role_arn" {
  value       = aws_iam_role.deploy.arn
  description = "Set as the AWS_DEPLOY_ROLE_ARN variable in GitHub Actions."
}

output "task_definition_arn" {
  value       = aws_ecs_task_definition.agent.arn
  description = "Revision Terraform last registered. The service ignores it (CD owns it), so scripts roll it explicitly."
}
