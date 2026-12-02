output "instance_ids" {
  value = { for name, inst in aws_instance.this : name => inst.id }
}