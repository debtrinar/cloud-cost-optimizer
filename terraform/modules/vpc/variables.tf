variable "environment" {
  description = "Environment name, e.g. dev or staging"
  type        = string
}

variable "vpc_cidr" {
  description = "IP range of the VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "public_subnet_cidr" {
  description = "IP range of the public subnet"
  type        = string
  default     = "10.0.1.0/24"
}

variable "tags" {
  description = "Extra tags added to every resource"
  type        = map(string)
  default     = {}
}