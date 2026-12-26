# The serving function, applied by the Deploy workflow. Needs ../bootstrap first.

terraform {
  required_version = ">= 1.10"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # State lives in R2 through its S3 API. The bucket, endpoint and keys are passed to `init`.
  backend "s3" {
    key                         = "terraform/app.tfstate"
    region                      = "auto"
    use_lockfile                = true
    use_path_style              = true
    skip_credentials_validation = true
    skip_metadata_api_check     = true
    skip_region_validation      = true
    skip_requesting_account_id  = true
    skip_s3_checksum            = true
  }
}

provider "aws" {} # region and credentials come from the environment

variable "image_uri" {
  description = "Image pinned by digest, so each apply releases one exact model and code pair"
  type        = string

  validation {
    condition     = strcontains(var.image_uri, "@sha256:")
    error_message = "Pin the image by digest (repository@sha256:...)."
  }
}

variable "public_access" {
  description = "true lets anyone on the internet call the API; false requires AWS-signed requests"
  type        = bool
  default     = false
}

data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

resource "aws_lambda_function" "api" {
  function_name = "mlops-ci"
  package_type  = "Image"
  image_uri     = var.image_uri
  role          = "arn:${data.aws_partition.current.partition}:iam::${data.aws_caller_identity.current.account_id}:role/mlops-ci-function"
  architectures = ["x86_64"]
  memory_size   = 2048 # CPU scales with memory, which shortens the scikit-learn import on cold start
  timeout       = 60
}

resource "aws_lambda_function_url" "api" {
  function_name      = aws_lambda_function.api.function_name
  authorization_type = var.public_access ? "NONE" : "AWS_IAM"
}

# Public function URLs need both permissions.
resource "aws_lambda_permission" "public_url" {
  count                  = var.public_access ? 1 : 0
  statement_id           = "public-url"
  function_name          = aws_lambda_function.api.function_name
  action                 = "lambda:InvokeFunctionUrl"
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "public_invoke" {
  count                    = var.public_access ? 1 : 0
  statement_id             = "public-invoke"
  function_name            = aws_lambda_function.api.function_name
  action                   = "lambda:InvokeFunction"
  principal                = "*"
  invoked_via_function_url = true
}

output "url" {
  value = aws_lambda_function_url.api.function_url
}
