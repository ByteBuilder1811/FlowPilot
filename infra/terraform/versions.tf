terraform {
  required_version = ">= 1.9.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Remote state with locking. Supply bucket/table at init time (see docs/DEPLOYMENT.md):
  #   terraform init -backend-config="bucket=..." -backend-config="key=flowpilot/terraform.tfstate" \
  #                  -backend-config="region=..." -backend-config="dynamodb_table=..."
  backend "s3" {}
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project     = "flowpilot"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}
