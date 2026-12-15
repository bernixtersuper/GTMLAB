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

output "demo_codes_secret" {
  value = aws_secretsmanager_secret.demo_codes.name
}

output "web_url" {
  value = local.web ? "https://${local.web_host}" : null
}
