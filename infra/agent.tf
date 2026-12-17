# design §8 `agent` (region per ADR-0009): ECR, one Fargate task (ARM64) behind an internal ALB with idle timeout >= 300 s.

data "aws_caller_identity" "me" {}

locals {
  account = data.aws_caller_identity.me.account_id
  cors = concat(
    ["https://${aws_cloudfront_distribution.api.domain_name}"],
    var.extra_cors_origins,
  )
}

resource "aws_ecr_repository" "agent" {
  name                 = "gtmlab-agent"
  image_tag_mutability = "MUTABLE"
  force_delete         = true
  image_scanning_configuration { scan_on_push = true }
}

resource "aws_ecr_lifecycle_policy" "agent" {
  repository = aws_ecr_repository.agent.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1, description = "keep the last 10 images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 10 }
      action       = { type = "expire" }
    }]
  })
}

resource "aws_cloudwatch_log_group" "agent" {
  name              = "/gtmlab/agent"
  retention_in_days = 30 # OQ-08 retention window
}

resource "aws_ecs_cluster" "main" {
  name = "gtmlab"
}

data "aws_iam_policy_document" "ecs_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

# Execution role: pull the image, write logs, inject the two secrets.
resource "aws_iam_role" "execution" {
  name               = "gtmlab-agent-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "execution_secrets" {
  role = aws_iam_role.execution.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = [aws_secretsmanager_secret.database_url.arn, aws_secretsmanager_secret.jwt.arn]
    }]
  })
}

# Task role: only InvokeModel on the global inference profiles of var.models (ADR-0009, ADR-0011). Global
# profiles need three grants: the profile, the in-region model and the region-less global model.
locals {
  profiles = { for m in var.models : m => "arn:aws:bedrock:${var.region}:${local.account}:inference-profile/global.${m}" }
}

resource "terraform_data" "models_allowed" {
  lifecycle {
    precondition {
      condition = alltrue([
        contains(var.models, trimprefix(var.model_fast, "global.")),
        contains(var.models, trimprefix(var.model_smart, "global.")),
      ])
      error_message = "model_fast and model_smart must be in var.models, or the task role cannot invoke them."
    }
  }
}

resource "aws_iam_role" "task" {
  name               = "gtmlab-agent-task"
  assume_role_policy = data.aws_iam_policy_document.ecs_assume.json
}

data "aws_iam_policy_document" "task_bedrock" {
  statement {
    sid       = "Profiles"
    actions   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
    resources = values(local.profiles)
  }
  dynamic "statement" {
    for_each = local.profiles
    content {
      sid       = "InRegion${replace(title(replace(statement.key, "/[^a-z0-9]+/", " ")), " ", "")}"
      actions   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
      resources = ["arn:aws:bedrock:${var.region}::foundation-model/${statement.key}"]
      condition {
        test     = "StringEquals"
        variable = "bedrock:InferenceProfileArn"
        values   = [statement.value]
      }
    }
  }
  dynamic "statement" {
    for_each = local.profiles
    content {
      sid       = "Global${replace(title(replace(statement.key, "/[^a-z0-9]+/", " ")), " ", "")}"
      actions   = ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"]
      resources = ["arn:aws:bedrock:::foundation-model/${statement.key}"]
      condition {
        test     = "StringEquals"
        variable = "aws:RequestedRegion"
        values   = ["unspecified"]
      }
      condition {
        test     = "StringEquals"
        variable = "bedrock:InferenceProfileArn"
        values   = [statement.value]
      }
    }
  }
}

resource "aws_iam_role_policy" "task_bedrock" {
  role   = aws_iam_role.task.id
  policy = data.aws_iam_policy_document.task_bedrock.json
}

resource "aws_ecs_task_definition" "agent" {
  family                   = "gtmlab-agent"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 1024
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.task.arn
  runtime_platform {
    cpu_architecture        = "ARM64"
    operating_system_family = "LINUX"
  }
  container_definitions = jsonencode([{
    name         = "agent"
    image        = "${aws_ecr_repository.agent.repository_url}:${var.image_tag}"
    essential    = true
    stopTimeout  = 30 # SIGTERM to SIGKILL; above uvicorn's --timeout-graceful-shutdown (10 s)
    portMappings = [{ containerPort = 8000, protocol = "tcp" }]
    environment = [
      { name = "GTMLAB_ENV", value = "production" }, # refuses the public dev codes
      { name = "GTMLAB_TRUSTED_NETWORKS", value = var.trusted_networks },
      { name = "GTMLAB_LLM_BACKEND", value = var.llm_backend },
      { name = "GTMLAB_AWS_REGION", value = var.region },
      { name = "GTMLAB_MODEL_FAST", value = var.model_fast },
      { name = "GTMLAB_MODEL_SMART", value = var.model_smart },
      { name = "GTMLAB_SPEND_CAP_USD", value = tostring(var.spend_cap_usd) },
      { name = "GTMLAB_CORS_ORIGINS", value = jsonencode(local.cors) },
      { name = "GTMLAB_CHECKPOINTS_PATH", value = "/config/checkpoints.yaml" },
    ]
    secrets = [
      { name = "GTMLAB_DATABASE_URL", valueFrom = aws_secretsmanager_secret.database_url.arn },
      { name = "GTMLAB_JWT_SECRET", valueFrom = aws_secretsmanager_secret.jwt.arn },
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        awslogs-group         = aws_cloudwatch_log_group.agent.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "agent"
      }
    }
  }])
  depends_on = [aws_secretsmanager_secret_version.database_url, aws_secretsmanager_secret_version.jwt]
}

resource "aws_lb" "agent" {
  name               = "gtmlab-agent"
  internal           = true
  load_balancer_type = "application"
  subnets            = aws_subnet.private[*].id
  security_groups    = [aws_security_group.alb.id]
  idle_timeout       = 300 # SSE (design §8); uvicorn keep-alive is 320 s
}

resource "aws_lb_target_group" "agent" {
  name                 = "gtmlab-agent"
  port                 = 8000
  protocol             = "HTTP"
  target_type          = "ip"
  vpc_id               = aws_vpc.main.id
  deregistration_delay = 15 # SSE streams end on SIGTERM and reconnect; a longer drain buys nothing
  health_check {
    path                = "/health"
    healthy_threshold   = 2
    unhealthy_threshold = 3
    interval            = 15
  }
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.agent.arn
  port              = 80
  protocol          = "HTTP"
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.agent.arn
  }
}

resource "aws_ecs_service" "agent" {
  name                              = "gtmlab-agent"
  cluster                           = aws_ecs_cluster.main.id
  task_definition                   = aws_ecs_task_definition.agent.arn
  desired_count                     = var.desired_count
  launch_type                       = "FARGATE"
  health_check_grace_period_seconds = 60
  enable_execute_command            = false
  network_configuration {
    subnets          = aws_subnet.public[*].id
    security_groups  = [aws_security_group.agent.id]
    assign_public_ip = true # egress without a NAT gateway (ADR-0006)
  }
  load_balancer {
    target_group_arn = aws_lb_target_group.agent.arn
    container_name   = "agent"
    container_port   = 8000
  }
  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }
  # The deploy workflow (github.tf) registers a new task definition revision per image and points the
  # service at it, so Terraform must not move the service back to the revision in its state.
  lifecycle {
    ignore_changes = [task_definition]
  }
  depends_on = [aws_lb_listener.http]
}
