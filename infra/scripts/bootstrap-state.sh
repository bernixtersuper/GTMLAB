#!/usr/bin/env bash
# One-time: S3 bucket for Terraform state (versioned, encrypted, private). Idempotent. ADR-0008.
set -euo pipefail
export AWS_PAGER=""
REGION=sa-east-1
export AWS_REGION=$REGION
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET="gtmlab-tfstate-${ACCOUNT}-sae1"

if aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  echo "state bucket $BUCKET already exists"
else
  aws s3api create-bucket --bucket "$BUCKET" --region "$REGION" \
    --create-bucket-configuration LocationConstraint="$REGION"
  aws s3api put-bucket-versioning --bucket "$BUCKET" --versioning-configuration Status=Enabled
  aws s3api put-bucket-encryption --bucket "$BUCKET" --server-side-encryption-configuration \
    '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
  aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
  aws s3api put-bucket-tagging --bucket "$BUCKET" --tagging 'TagSet=[{Key=project,Value=gtmlab}]'
  echo "created state bucket $BUCKET"
fi
