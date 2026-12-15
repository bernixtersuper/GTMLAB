# Spec 003 T-50, ADR-0006: Next.js on Amplify Hosting (WEB_COMPUTE, SSR). Off unless `web_repository`
# is set, so a plain `terraform apply` never creates it. The browser calls the CloudFront API URL
# directly (NEXT_PUBLIC_API_URL is baked in at build time); Next.js never touches the database.

locals {
  web      = var.web_repository != ""
  web_host = local.web ? "${replace(var.web_branch, "/", "-")}.${aws_amplify_app.web[0].default_domain}" : ""
}

resource "aws_amplify_app" "web" {
  count        = local.web ? 1 : 0
  name         = "gtmlab-web"
  repository   = var.web_repository
  access_token = var.web_access_token
  platform     = "WEB_COMPUTE"

  environment_variables = {
    AMPLIFY_MONOREPO_APP_ROOT = "web"
    NEXT_PUBLIC_API_URL       = "https://${aws_cloudfront_distribution.api.domain_name}"
  }

  build_spec = <<-EOT
    version: 1
    applications:
      - appRoot: web
        frontend:
          phases:
            preBuild:
              commands:
                - npm ci
            build:
              commands:
                - npm run build
          artifacts:
            baseDirectory: .next
            files:
              - '**/*'
          cache:
            paths:
              - node_modules/**/*
              - .next/cache/**/*
  EOT
}

resource "aws_amplify_branch" "web" {
  count             = local.web ? 1 : 0
  app_id            = aws_amplify_app.web[0].id
  branch_name       = var.web_branch
  framework         = "Next.js - SSR"
  stage             = "PRODUCTION"
  enable_auto_build = true
}
