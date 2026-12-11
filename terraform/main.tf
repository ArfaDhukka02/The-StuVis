# ---------------------------------------------------------------------------
# Lookups
# ---------------------------------------------------------------------------

# Latest Ubuntu 22.04 image from Canonical, instead of a hardcoded,
# region-specific AMI ID that eventually gets deprecated.
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd/ubuntu-jammy-22.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

# ---------------------------------------------------------------------------
# Networking: one public subnet for the app host, two private subnets for RDS
# ---------------------------------------------------------------------------

resource "aws_vpc" "stuvis_vpc" {
  cidr_block           = "10.0.0.0/16"
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = {
    Name = "stuvis-vpc"
  }
}

resource "aws_internet_gateway" "stuvis_igw" {
  vpc_id = aws_vpc.stuvis_vpc.id

  tags = {
    Name = "stuvis-igw"
  }
}

resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.stuvis_vpc.id
  cidr_block              = "10.0.1.0/24"
  availability_zone       = "${var.aws_region}a"
  map_public_ip_on_launch = true

  tags = {
    Name = "stuvis-public-subnet"
  }
}

# An RDS subnet group must span at least two Availability Zones,
# even for a single-AZ database. This is not Multi-AZ failover.
resource "aws_subnet" "private_a" {
  vpc_id            = aws_vpc.stuvis_vpc.id
  cidr_block        = "10.0.2.0/24"
  availability_zone = "${var.aws_region}a"

  tags = {
    Name = "stuvis-private-subnet-a"
  }
}

resource "aws_subnet" "private_b" {
  vpc_id            = aws_vpc.stuvis_vpc.id
  cidr_block        = "10.0.3.0/24"
  availability_zone = "${var.aws_region}b"

  tags = {
    Name = "stuvis-private-subnet-b"
  }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.stuvis_vpc.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.stuvis_igw.id
  }

  tags = {
    Name = "stuvis-public-rt"
  }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

# ---------------------------------------------------------------------------
# Security groups
# ---------------------------------------------------------------------------

resource "aws_security_group" "ec2_sg" {
  name        = "stuvis-ec2-sg"
  description = "Dashboard on 8080; SSH only from one IP, if enabled"
  vpc_id      = aws_vpc.stuvis_vpc.id

  ingress {
    description = "Dashboard (NGINX)"
    from_port   = 8080
    to_port     = 8080
    protocol    = "tcp"
    cidr_blocks = [var.allowed_http_cidr]
  }

  # Only created when allowed_ssh_cidr is set; otherwise port 22 stays closed
  dynamic "ingress" {
    for_each = var.allowed_ssh_cidr == "" ? [] : [var.allowed_ssh_cidr]
    content {
      description = "SSH from one admin IP"
      from_port   = 22
      to_port     = 22
      protocol    = "tcp"
      cidr_blocks = [ingress.value]
    }
  }

  egress {
    description = "All outbound (package installs, git clone, RDS, AWS APIs)"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "stuvis-ec2-sg"
  }
}

resource "aws_security_group" "rds_sg" {
  name        = "stuvis-rds-sg"
  description = "MySQL from the app host only"
  vpc_id      = aws_vpc.stuvis_vpc.id

  ingress {
    description     = "MySQL from the EC2 security group"
    from_port       = 3306
    to_port         = 3306
    protocol        = "tcp"
    security_groups = [aws_security_group.ec2_sg.id]
  }

  tags = {
    Name = "stuvis-rds-sg"
  }
}

# ---------------------------------------------------------------------------
# RDS MySQL (private). RDS generates the master password and stores it in
# AWS Secrets Manager, so no password lives in variables, code or state.
# ---------------------------------------------------------------------------

resource "aws_db_subnet_group" "stuvis_db_subnet" {
  name       = "stuvis-db-subnet-group"
  subnet_ids = [aws_subnet.private_a.id, aws_subnet.private_b.id]

  tags = {
    Name = "stuvis-db-subnet-group"
  }
}

resource "aws_db_instance" "stuvis_rds" {
  identifier                  = "stuvis-mysql"
  engine                      = "mysql"
  engine_version              = "8.0"
  instance_class              = "db.t3.micro"
  allocated_storage           = 20
  storage_encrypted           = true
  db_name                     = "appdb"
  username                    = var.db_username
  manage_master_user_password = true
  db_subnet_group_name        = aws_db_subnet_group.stuvis_db_subnet.name
  vpc_security_group_ids      = [aws_security_group.rds_sg.id]
  publicly_accessible         = false
  multi_az                    = false # single AZ to stay in the free tier
  backup_retention_period     = 1

  # Demo project: allow `terraform destroy` without a final snapshot.
  # In production set this to false and turn on deletion_protection.
  skip_final_snapshot = true

  tags = {
    Name = "stuvis-rds"
  }
}

# ---------------------------------------------------------------------------
# IAM: the instance may read only the DB secret, and can be reached with
# SSM Session Manager (no open SSH port needed).
# ---------------------------------------------------------------------------

data "aws_iam_policy_document" "ec2_assume_role" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ec2.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "ec2" {
  name               = "stuvis-ec2-role"
  assume_role_policy = data.aws_iam_policy_document.ec2_assume_role.json
}

resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.ec2.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

data "aws_iam_policy_document" "read_db_secret" {
  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_db_instance.stuvis_rds.master_user_secret[0].secret_arn]
  }
}

resource "aws_iam_role_policy" "read_db_secret" {
  name   = "read-db-secret"
  role   = aws_iam_role.ec2.id
  policy = data.aws_iam_policy_document.read_db_secret.json
}

resource "aws_iam_instance_profile" "ec2" {
  name = "stuvis-ec2-profile"
  role = aws_iam_role.ec2.name
}

# ---------------------------------------------------------------------------
# EC2 app host. user_data installs Docker, reads the DB secret, seeds RDS
# once, and starts the containers, so `terraform apply` deploys the app.
# ---------------------------------------------------------------------------

resource "aws_key_pair" "stuvis_key" {
  count      = var.allowed_ssh_cidr == "" ? 0 : 1
  key_name   = "stuvis-key"
  public_key = file(var.public_key_path)
}

resource "aws_instance" "stuvis_ec2" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.ec2_sg.id]
  iam_instance_profile   = aws_iam_instance_profile.ec2.name
  key_name               = one(aws_key_pair.stuvis_key[*].key_name)

  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    aws_region  = var.aws_region
    secret_arn  = aws_db_instance.stuvis_rds.master_user_secret[0].secret_arn
    db_host     = aws_db_instance.stuvis_rds.address
    db_name     = aws_db_instance.stuvis_rds.db_name
    repo_url    = var.app_repo_url
    repo_branch = var.app_repo_branch
  })
  user_data_replace_on_change = true

  # Require IMDSv2 tokens for the instance metadata service
  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    volume_size = 16
    encrypted   = true
  }

  # The role policy must exist before the boot script asks for the secret
  depends_on = [aws_iam_role_policy.read_db_secret]

  tags = {
    Name = "stuvis-ec2"
  }
}
