# terraform init -backend-config=backend.hcl  (bucket created by scripts/bootstrap-state.sh)
bucket       = "gtmlab-tfstate-979627728565-sae1"
key          = "gtmlab/terraform.tfstate"
region       = "sa-east-1"
encrypt      = true
use_lockfile = true
