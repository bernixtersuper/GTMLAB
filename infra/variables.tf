variable "region" {
  type    = string
  default = "sa-east-1" # ADR-0009: closest region to Argentina
}

variable "vpc_cidr" {
  type    = string
  default = "10.40.0.0/16" # the account's other VPCs use 10.0/16 and 172.31/16
}

# sa-east-1a/b are sae1-az1/az2 in this account; CloudFront VPC origins support all sa-east-1 AZs.
variable "azs" {
  type    = list(string)
  default = ["sa-east-1a", "sa-east-1b"]
}

variable "image_tag" {
  type        = string
  default     = "latest"
  description = "Agent image tag in ECR; scripts/deploy.sh pushes the git SHA and passes it here."
}

variable "desired_count" {
  type    = number
  default = 1 # 2 on event night (design §8); 0 to pause compute
}

variable "models" {
  type        = list(string)
  default     = ["anthropic.claude-haiku-5-5", "anthropic.claude-sonnet-5-5"]
  description = "Foundation models the task role may invoke through their global. inference profiles."
}

variable "llm_backend" {
  type    = string
  default = "bedrock"
  validation {
    condition     = contains(["bedrock", "fake"], var.llm_backend)
    error_message = "bedrock or fake"
  }
}

variable "spend_cap_usd" {
  type    = number
  default = 20 # in-app kill switch (ADR-0007); 25 on event night
}

variable "extra_cors_origins" {
  type        = list(string)
  default     = ["http://localhost:3000"]
  description = "Origins allowed besides the CloudFront domain (the Next.js app when it exists)."
}

variable "budget_email" {
  type        = string
  default     = ""
  description = "Who gets the AWS Budgets alerts at USD 50/80/100. Empty = no budget created."
}

# Web hosting (Amplify). Empty repository = no web resources. Pass the token as TF_VAR_web_access_token
# (a GitHub PAT with repo access; it ends up in Terraform state like the DB password).
variable "web_repository" {
  type        = string
  default     = ""
  description = "GitHub repo URL for the Amplify app, e.g. https://github.com/bernixtersuper/GTMLAB. Empty = no web app."
}

variable "web_branch" {
  type        = string
  default     = "main"
  description = "Branch Amplify builds and serves as the production site."
}

variable "web_access_token" {
  type        = string
  default     = ""
  sensitive   = true
  description = "GitHub personal access token Amplify uses to clone and set up the webhook."
}
