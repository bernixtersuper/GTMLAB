terraform {
  required_version = ">= 1.10"
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 6.0" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
  # State bucket is created once by scripts/bootstrap-state.sh (ADR-0008). Values in backend.hcl.
  backend "s3" {}
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { project = "gtmlab", managed_by = "terraform", spec = "001" }
  }
}
