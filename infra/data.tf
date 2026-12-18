# design §8 `data`: RDS Postgres db.t4g.micro single-AZ with PITR, secrets in Secrets Manager.

resource "random_password" "db" {
  length  = 32
  special = false # goes into a URL
}

resource "random_password" "jwt" {
  length  = 48
  special = false
}

resource "aws_db_subnet_group" "main" {
  name       = "gtmlab"
  subnet_ids = aws_subnet.private[*].id
}

resource "aws_db_instance" "main" {
  identifier                 = "gtmlab"
  engine                     = "postgres"
  engine_version             = "16"
  instance_class             = "db.t4g.micro"
  allocated_storage          = 20
  storage_type               = "gp3"
  storage_encrypted          = true
  db_name                    = "gtmlab"
  username                   = "gtmlab"
  password                   = random_password.db.result
  db_subnet_group_name       = aws_db_subnet_group.main.name
  vpc_security_group_ids     = [aws_security_group.db.id]
  publicly_accessible        = false
  multi_az                   = false # ADR-0006
  backup_retention_period    = 7     # point-in-time recovery
  auto_minor_version_upgrade = true
  apply_immediately          = true
  deletion_protection        = true
  skip_final_snapshot        = false
  final_snapshot_identifier  = "gtmlab-final"
}

resource "aws_secretsmanager_secret" "database_url" {
  name                    = "gtmlab/database-url"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "database_url" {
  secret_id     = aws_secretsmanager_secret.database_url.id
  secret_string = "postgresql://gtmlab:${random_password.db.result}@${aws_db_instance.main.address}:5432/gtmlab?sslmode=require"
}

resource "aws_secretsmanager_secret" "jwt" {
  name                    = "gtmlab/jwt-secret"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "jwt" {
  secret_id     = aws_secretsmanager_secret.jwt.id
  secret_string = random_password.jwt.result
}

# The organizer (main admin) code. Created and rotated only by scripts/rotate-organizer-code.sh,
# which sets the value; the DB keeps just a hash. Recover it with:
# aws secretsmanager get-secret-value --region sa-east-1 --secret-id gtmlab/organizer-code --query SecretString --output text
# No other login code is kept in plain text (teams and staff codes are shown once in the app).
resource "aws_secretsmanager_secret" "organizer_code" {
  name                    = "gtmlab/organizer-code"
  recovery_window_in_days = 0
}
