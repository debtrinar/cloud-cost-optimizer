# Ask AWS which availability zones exist in this region
data "aws_availability_zones" "available" {
  state = "available"
}

# 1. The VPC: your private network
resource "aws_vpc" "this" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = merge(var.tags, {
    Name        = "costopt-${var.environment}-vpc"
    Environment = var.environment
  })
}

# 2. Internet gateway: the door to the internet
resource "aws_internet_gateway" "this" {
  vpc_id = aws_vpc.this.id

  tags = merge(var.tags, {
    Name        = "costopt-${var.environment}-igw"
    Environment = var.environment
  })
}

# 3. Public subnet: a slice of the VPC where instances will live
resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.this.id
  cidr_block              = var.public_subnet_cidr
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = true

  tags = merge(var.tags, {
    Name        = "costopt-${var.environment}-public-subnet"
    Environment = var.environment
  })
}

# 4. Route table: traffic rules, sending internet-bound traffic to the gateway
resource "aws_route_table" "public" {
  vpc_id = aws_vpc.this.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.this.id
  }

  tags = merge(var.tags, {
    Name        = "costopt-${var.environment}-public-rt"
    Environment = var.environment
  })
}

# 5. Attach the route table to the subnet
resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}