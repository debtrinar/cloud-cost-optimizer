variable "environment" {
  type = string
}

variable "bucket_arn" {
  description = "ARN of the S3 bucket the collector may write to"
  type        = string
}

variable "tags" {
  type    = map(string)
  default = {}
}