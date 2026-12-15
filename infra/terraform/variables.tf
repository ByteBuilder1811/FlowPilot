variable "region" {
  description = "AWS region"
  type        = string
  default     = "ap-south-1"
}

variable "environment" {
  type    = string
  default = "production"
}

variable "name" {
  description = "Name prefix for all resources (also the ECS cluster name used by the deploy workflow)"
  type        = string
  default     = "flowpilot"
}

variable "vpc_cidr" {
  type    = string
  default = "10.20.0.0/16"
}

variable "initial_image" {
  description = "Image for the first task-definition revision (push one to the ECR repo first; CD replaces it on every deploy)"
  type        = string
}

variable "certificate_arn" {
  description = "ACM certificate for HTTPS. Empty = HTTP-only listener (demo use)."
  type        = string
  default     = ""
}

variable "domain_name" {
  description = "Public hostname that points at the load balancer (added to the API host allow-list). Optional."
  type        = string
  default     = ""
}

variable "api_desired_count" {
  type    = number
  default = 2
}

variable "api_max_count" {
  type    = number
  default = 6
}

variable "worker_desired_count" {
  type    = number
  default = 2
}

variable "worker_max_count" {
  type    = number
  default = 8
}

variable "api_cpu" {
  type    = number
  default = 512
}

variable "api_memory" {
  type    = number
  default = 1024
}

variable "worker_cpu" {
  type    = number
  default = 512
}

variable "worker_memory" {
  type    = number
  default = 1024
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "db_multi_az" {
  type    = bool
  default = false
}

variable "db_deletion_protection" {
  description = "Keep true for real data; set false (and apply) before terraform destroy of a demo stack"
  type        = bool
  default     = false
}

variable "alarm_email" {
  description = "Email subscribed to the alarm topic (confirm the subscription mail). Empty = no subscription."
  type        = string
  default     = ""
}

variable "log_retention_days" {
  type    = number
  default = 30
}

variable "github_repo" {
  description = "owner/repo allowed to assume the deploy role through GitHub OIDC"
  type        = string
  default     = "ByteBuilder1811/FlowPilot"
}

variable "create_github_oidc_provider" {
  description = "Set false if the account already has the token.actions.githubusercontent.com OIDC provider"
  type        = bool
  default     = true
}

variable "trace_sample_ratio" {
  description = "Fraction of requests traced (load tests showed tracing every request cost ~19% throughput vs 10% sampling in clean A/B load tests)"
  type        = number
  default     = 0.1
}
