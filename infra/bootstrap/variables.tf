variable "region" {
  description = "AWS region for everything, e.g. ap-southeast-1"
  type        = string
}

variable "github_repo" {
  description = <<-EOT
    OWNER@OWNER_ID/REPO@REPO_ID, as printed by the Deploy workflow's setup job.
    Repositories created before 2026-07-15 use OWNER/REPO instead.
  EOT
  type        = string

  validation {
    condition     = can(regex("^[^/*?]+/[^/*?]+$", var.github_repo))
    error_message = "Use OWNER@OWNER_ID/REPO@REPO_ID, without wildcards."
  }
}

variable "create_oidc_provider" {
  description = "Set to false if this AWS account already has the GitHub OIDC provider"
  type        = bool
  default     = true
}
