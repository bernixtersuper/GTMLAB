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
  default = 1 # stays 1 on event night: login rate limits and uploads are per task; 0 to pause compute
}

variable "models" {
  type = list(string)
  default = [
    "anthropic.claude-haiku-4-5-20251001-v1:0",
    "anthropic.claude-sonnet-4-6",
    "anthropic.claude-opus-4-6-v1",
    "anthropic.claude-haiku-5-5",
    "anthropic.claude-sonnet-5-5",
  ]
  description = "Foundation models the task role may invoke through their global. inference profiles (ADR-0011: Sonnet 4.6 and Opus 4.6 in use, Haiku 4.5 and 5.5 kept so switching needs no IAM change)."
}

variable "model_fast" {
  type        = string
  default     = "global.anthropic.claude-sonnet-4-6"
  description = "Inference profile ID for the fast roles (classifier, voseo, wording, survey options, influencer, market chat, eval). Becomes GTMLAB_MODEL_FAST; must have a price in agent/src/gtmlab_agent/llm/pricing.py."
  validation {
    condition     = startswith(var.model_fast, "global.")
    error_message = "Use a global. inference profile ID."
  }
}

variable "model_smart" {
  type        = string
  default     = "global.anthropic.claude-opus-4-6-v1"
  description = "Inference profile ID for the smart roles (assessor, brief, jury Q&A, case assessor). Becomes GTMLAB_MODEL_SMART."
  validation {
    condition     = startswith(var.model_smart, "global.")
    error_message = "Use a global. inference profile ID."
  }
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
  default = 150 # in-app kill switch (ADR-0007, lifted by the owner on 17 Dec); the organizer panel warns at 80%
}

variable "extra_cors_origins" {
  type        = list(string)
  default     = ["https://gtmlab-bice.vercel.app"]
  description = "Origins allowed besides the CloudFront domain: the Vercel production domain (project gtmlab, team bernardo-ortizs-projects, root directory web). Local dev is not listed: the app default in settings.py allows http://localhost:3000 when GTMLAB_CORS_ORIGINS is unset. Only main deploys on Vercel (ADR-0010), so there are no preview origins."
}

variable "budget_email" {
  type        = string
  default     = ""
  description = "Who gets the AWS Budgets alerts at USD 50/80/100. Empty = no budget created."
}

variable "budget_limit_usd" {
  type        = number
  default     = 100
  description = "Limit of the AWS Budgets alert. The notifications stay at absolute USD 50/80/100. The in-app kill switch (spend_cap_usd) is separate."
}

# GitHub Actions deploys (ADR-0010).
variable "github_repository" {
  type        = string
  default     = "bernixtersuper/GTMLAB"
  description = "owner/repo allowed to assume the deploy role, from main only."
}

variable "create_github_oidc_provider" {
  type        = bool
  default     = true
  description = "false if the account already has a token.actions.githubusercontent.com provider (one per account); it is then looked up instead."
}

variable "trusted_networks" {
  type        = string
  default     = ""
  description = "Venue public IPs or CIDRs, comma-separated (GTMLAB_TRUSTED_NETWORKS). Login limits are much looser there because almost everyone shares the venue wifi IP. The organizer can also mark the current network from the Cuentas tab."
}
