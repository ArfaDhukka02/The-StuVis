terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Team setup: keep state in S3 with locking instead of a local file.
  # Create the bucket once, then uncomment and run `terraform init -migrate-state`.
  # backend "s3" {
  #   bucket       = "stuvis-terraform-state-<your-account-id>"
  #   key          = "stuvis/terraform.tfstate"
  #   region       = "us-east-1"
  #   encrypt      = true
  #   use_lockfile = true
  # }
}

provider "aws" {
  region = var.aws_region

  # Every resource gets these tags without repeating them
  default_tags {
    tags = {
      Project   = "StuVis"
      ManagedBy = "Terraform"
    }
  }
}
