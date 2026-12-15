output "alb_dns_name" {
  value = aws_lb.this.dns_name
}

output "app_url" {
  value = local.public_url
}

output "ecr_repository_url" {
  value = aws_ecr_repository.app.repository_url
}

output "ecs_cluster" {
  value = aws_ecs_cluster.this.name
}

output "github_deploy_role_arn" {
  description = "Set as the AWS_DEPLOY_ROLE_ARN repository variable"
  value       = aws_iam_role.github_deploy.arn
}

output "api_token_secret_arn" {
  description = "Service token used to bootstrap the first admin (aws secretsmanager get-secret-value)"
  value       = aws_secretsmanager_secret.api_token.arn
}

output "dashboard_url" {
  value = "https://${var.region}.console.aws.amazon.com/cloudwatch/home?region=${var.region}#dashboards:name=${aws_cloudwatch_dashboard.this.dashboard_name}"
}
