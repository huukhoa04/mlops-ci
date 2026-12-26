output "AWS_ROLE_ARN" {
  description = "Save as a GitHub repository variable"
  value       = aws_iam_role.deploy.arn
}

output "AWS_REGION" {
  description = "Save as a GitHub repository variable"
  value       = var.region
}
