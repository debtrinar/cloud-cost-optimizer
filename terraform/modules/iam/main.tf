# Who is allowed to use this role: EC2 (for when the collector runs in AWS later)
data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "collector" {
  name               = "costopt-${var.environment}-collector-role"
  assume_role_policy = data.aws_iam_policy_document.assume.json

  tags = merge(var.tags, {
    Environment = var.environment
  })
}

# What the role may do
data "aws_iam_policy_document" "collector" {
  statement {
    sid = "ReadMetricsAndCosts"
    actions = [
      "cloudwatch:GetMetricStatistics",
      "cloudwatch:GetMetricData",
      "cloudwatch:ListMetrics",
      "ce:GetCostAndUsage",
      "ce:GetCostForecast",
      "ec2:DescribeInstances",
    ]
    resources = ["*"]
  }

  statement {
    sid = "WriteReports"
    actions = [
      "s3:PutObject",
      "s3:GetObject",
      "s3:ListBucket",
    ]
    resources = [
      var.bucket_arn,
      "${var.bucket_arn}/*",
    ]
  }
}

resource "aws_iam_policy" "collector" {
  name   = "costopt-${var.environment}-collector-policy"
  policy = data.aws_iam_policy_document.collector.json

  tags = merge(var.tags, {
    Environment = var.environment
  })
}

resource "aws_iam_role_policy_attachment" "collector" {
  role       = aws_iam_role.collector.name
  policy_arn = aws_iam_policy.collector.arn
}