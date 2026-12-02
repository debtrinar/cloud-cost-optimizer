variable "environment" {
  description = "Environment name, e.g. dev or staging"
  type        = string
}

variable "vpc_id" {
  description = "VPC where the instances live"
  type        = string
}

variable "subnet_id" {
  description = "Subnet where the instances live"
  type        = string
}

variable "instances" {
  description = "Map of instance name => settings"
  type = map(object({
    instance_type = string
    schedule      = string # "office-hours" or "always-on"
    purpose       = string # free text label, e.g. "idle-test"
  }))
}

variable "tags" {
  description = "Extra tags added to every resource"
  type        = map(string)
  default     = {}
}