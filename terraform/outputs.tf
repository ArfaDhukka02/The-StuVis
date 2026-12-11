output "app_url" {
  description = "Dashboard URL (allow 5 to 10 minutes after apply for the boot script)"
  value       = "http://${aws_instance.stuvis_ec2.public_dns}:8080"
}

output "ec2_public_ip" {
  description = "Public IP of the EC2 instance"
  value       = aws_instance.stuvis_ec2.public_ip
}

output "ssm_connect_command" {
  description = "Open a shell on the instance without SSH"
  value       = "aws ssm start-session --target ${aws_instance.stuvis_ec2.id} --region ${var.aws_region}"
}

output "rds_endpoint" {
  description = "RDS MySQL endpoint (host:port)"
  value       = aws_db_instance.stuvis_rds.endpoint
}

output "rds_secret_arn" {
  description = "Secrets Manager secret holding the RDS master credentials"
  value       = aws_db_instance.stuvis_rds.master_user_secret[0].secret_arn
}
