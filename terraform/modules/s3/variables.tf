variable "environment" {
  type = string
}

variable "bucket_name" {
  description = "Globally unique bucket name"
  type        = string
}

variable "force_destroy" {
  description = "Allow terraform destroy to delete the bucket even if it has files"
  type        = bool
  default     = true
}

variable "tags" {
  type    = map(string)
  default = {}
}