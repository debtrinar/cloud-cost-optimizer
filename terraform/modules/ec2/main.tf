# Look up the latest Amazon Linux 2023 image ID from AWS itself
data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

# Firewall: no inbound traffic allowed, all outbound allowed
resource "aws_security_group" "this" {
  name        = "costopt-${var.environment}-sg"
  description = "No inbound access, all outbound"
  vpc_id      = var.vpc_id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(var.tags, {
    Name        = "costopt-${var.environment}-sg"
    Environment = var.environment
  })
}

# One EC2 instance per entry in var.instances
resource "aws_instance" "this" {
  for_each = var.instances

  ami                    = data.aws_ssm_parameter.al2023.value
  instance_type          = each.value.instance_type
  subnet_id              = var.subnet_id
  vpc_security_group_ids = [aws_security_group.this.id]

  credit_specification {
    cpu_credits = "standard"
  }

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    volume_size = 8
    volume_type = "gp3"
    encrypted   = true
  }

  tags = merge(var.tags, {
    Name        = "costopt-${var.environment}-${each.key}"
    Environment = var.environment
    Schedule    = each.value.schedule
    Purpose     = each.value.purpose
  })
}