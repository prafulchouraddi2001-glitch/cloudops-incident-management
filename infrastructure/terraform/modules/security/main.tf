resource "aws_security_group" "cloudops" {
  name        = "${var.name_prefix}-sg"
  description = "Security group for CloudOps application"
  vpc_id      = var.vpc_id

  egress {
    description = "Outbound connectivity"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(var.tags, {
    Name = "${var.name_prefix}-sg"
  })
}
