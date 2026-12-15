data "aws_ami" "amazon_linux" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-x86_64"]
  }

  filter {
    name   = "architecture"
    values = ["x86_64"]
  }

  filter {
    name   = "root-device-type"
    values = ["ebs"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

module "security" {
  source = "../../modules/security"

  name_prefix = local.name_prefix
  vpc_id      = data.aws_vpc.default.id
  tags        = local.common_tags
}

module "compute" {
  source = "../../modules/compute"

  name_prefix       = local.name_prefix
  ami_id            = data.aws_ami.amazon_linux.id
  instance_type     = var.instance_type
  subnet_id         = data.aws_subnet.selected.id
  security_group_id = module.security.security_group_id
  tags              = local.common_tags
  user_data         = file("${path.module}/../../scripts/install-docker.sh")
}

module "registry" {
  source = "../../modules/registry"

  name_prefix = local.name_prefix
  tags        = local.common_tags
}
