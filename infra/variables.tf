variable "region" {
  type    = string
  default = "us-east-1" # ADR-0006
}

variable "vpc_cidr" {
  type    = string
  default = "10.40.0.0/16" # the account's other VPCs use 10.0/16 and 172.31/16
}

# Zone names, not IDs: us-east-1a/b are use1-az1/az2 in this account, both supported by CloudFront VPC origins.
variable "azs" {
  type    = list(string)
  default = ["us-east-1a", "us-east-1b"]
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
