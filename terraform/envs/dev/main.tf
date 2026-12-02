terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = "us-east-1"
}

data "aws_caller_identity" "me" {}

module "vpc" {
  source      = "../../modules/vpc"
  environment = "dev"

  tags = {
    Project = "cloud-cost-optimizer"
  }
}

module "ec2" {
  source      = "../../modules/ec2"
  environment = "dev"
  vpc_id      = module.vpc.vpc_id
  subnet_id   = module.vpc.public_subnet_id

  instances = {
    "idle-1" = {
      instance_type = "t3.micro"
      schedule      = "always-on"
      purpose       = "idle-test"
    }
    "idle-2" = {
      instance_type = "t3.micro"
      schedule      = "always-on"
      purpose       = "idle-test"
    }
    "dev-24x7" = {
      instance_type = "t3.micro"
      schedule      = "office-hours"
      purpose       = "dev-box-running-all-day"
    }
  }

  tags = {
    Project = "cloud-cost-optimizer"
  }
}
module "s3" {
  source      = "../../modules/s3"
  environment = "dev"
  bucket_name = "costopt-dev-data-${data.aws_caller_identity.me.account_id}"

  tags = {
    Project = "cloud-cost-optimizer"
  }
}

module "iam" {
  source      = "../../modules/iam"
  environment = "dev"
  bucket_arn  = module.s3.bucket_arn

  tags = {
    Project = "cloud-cost-optimizer"
  }
}

output "account_id" {
  value = data.aws_caller_identity.me.account_id
}

output "vpc_id" {
  value = module.vpc.vpc_id
}

output "public_subnet_id" {
  value = module.vpc.public_subnet_id
}

output "instance_ids" {
  value = module.ec2.instance_ids
}
output "bucket_name" {
  value = module.s3.bucket_name
}

output "collector_role_arn" {
  value = module.iam.collector_role_arn
}