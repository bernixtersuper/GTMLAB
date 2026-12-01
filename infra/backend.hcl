# terraform init -backend-config=backend.hcl  (bucket created by scripts/bootstrap-state.sh)
bucket       = "gtmlab-tfstate-979627728565"
key          = "gtmlab/terraform.tfstate"
region       = "us-east-1"
encrypt      = true
use_lockfile = true
