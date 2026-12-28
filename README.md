# Lambda Safe Deployments: Blue-Green and Canary with Terraform

Zero-downtime, instantly reversible AWS Lambda releases using immutable function versions, a weighted alias, and API Gateway, all provisioned with Terraform.

![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC)
![AWS Lambda](https://img.shields.io/badge/Compute-AWS%20Lambda-FF9900)
![API Gateway](https://img.shields.io/badge/API-API%20Gateway%20(REST)-FF4F8B)
![CloudWatch](https://img.shields.io/badge/Monitoring-CloudWatch-E7157B)

---

## Table of Contents

- [Problem](#problem)
- [Solution](#solution)
- [Architecture](#architecture)
- [How Traffic Shifting Works](#how-traffic-shifting-works)
- [Key Components](#key-components)
- [Prerequisites](#prerequisites)
- [Project Structure](#project-structure)
- [Configuration](#configuration)
- [Usage](#usage)
- [Monitoring](#monitoring)
- [Rollback](#rollback)
- [Cleanup](#cleanup)
- [Limitations and Next Steps](#limitations-and-next-steps)

---

## Problem

Production workloads need continuous change, but traditional deployments cause downtime, service disruption, and painful rollbacks when something breaks. Without a safe deployment pattern, a single faulty release can affect thousands of users before anyone reacts.

## Solution

Use Lambda's built-in versioning together with an alias and weighted routing to implement two release strategies:

- **Blue-Green**: run the old (blue) and new (green) versions side by side, then flip all traffic at once by repointing the alias.
- **Canary**: send a small percentage of traffic to the new version first, watch the metrics, then promote or roll back.

API Gateway invokes the **alias**, never a fixed version, so shifting traffic is a configuration change on the alias rather than a redeploy. Published versions are immutable, which makes rollback instant and requires no rebuild.

## Architecture

```mermaid
flowchart LR
    C[Client] --> A[API Gateway<br/>REST /demo]
    A -->|AWS_PROXY| L{{Lambda alias<br/>production}}
    L -->|weight 1 - p| V1[Version 1<br/>Blue]
    L -->|weight p| V2[Version 2<br/>Green]
    V1 --> CW[(CloudWatch<br/>Logs + Alarms)]
    V2 --> CW
```

## How Traffic Shifting Works

Terraform manages one function. Each code change publishes a new immutable version, and two variables decide where the `production` alias sends traffic:

| Stage | `release` | `stable_version` | `canary_traffic_percentage` | Result |
|---|---|---|---|---|
| Blue | `v1` | `""` | `0` | All traffic on version 1 |
| Canary | `v2` | `"1"` | `10` | 90% on version 1, 10% on version 2 |
| Green | `v2` | `""` | `0` | All traffic on version 2 |
| Rollback | `v2` | `"1"` | `0` | All traffic back on version 1 |

## Key Components

- **Lambda function** with published, immutable versions (v1 = blue, v2 = green)
- **Lambda alias (`production`)** with weighted routing across versions
- **API Gateway REST API** with an `AWS_PROXY` integration targeting the alias, not a fixed version
- **CloudWatch alarms** on Lambda errors and duration, and API Gateway 4xx/5xx, to catch a bad canary
- **IAM execution role** limited to `AWSLambdaBasicExecutionRole`, or bring your own role
- **CloudWatch log group** with configurable retention

### Tech Stack

| Layer | Technology |
|---|---|
| Infrastructure as Code | Terraform |
| Compute | AWS Lambda (Python) |
| API | Amazon API Gateway (REST, regional) |
| Monitoring | Amazon CloudWatch (logs, metrics, alarms) |
| Security | Least-privilege IAM |

## Prerequisites

- An AWS account with credentials configured (`aws configure` or environment variables)
- AWS CLI v2
- Terraform >= 1.5
- `curl` and `jq` for testing (optional)
- Estimated cost: roughly $1-5 if left running; negligible if destroyed after testing

> The Lambda execution role needs CloudWatch Logs permissions so deployment health and performance can be monitored. The default role created by this project already includes them.

## Project Structure

```
.
├── main_lambda_safe_deploy.tf   # IAM, Lambda versions, alias, API Gateway, CloudWatch alarms
├── variables.tf                 # Input variables with validation
├── outputs.tf                   # Endpoint URL, alias ARN, test and rollback commands
├── providers.tf                 # Provider configuration
├── src/v1/app.py                # Blue release
├── src/v2/app.py                # Green release
└── README.md
```

Terraform zips the selected release into `build/` at plan time.

## Configuration

Override any variable in a `terraform.tfvars` file.

| Variable | Default | Description |
|---|---|---|
| `aws_region` | `us-east-1` | Region to deploy into |
| `environment` | `dev` | One of `dev`, `staging`, `prod` |
| `resource_prefix` | `lambda-deploy` | Prefix for resource names |
| `use_random_suffix` | `true` | Append a random suffix to avoid name collisions |
| `function_name` | `deployment-patterns-demo` | Lambda function name |
| `lambda_runtime` | `python3.12` | One of `python3.9` to `python3.12` |
| `lambda_timeout` | `30` | Seconds (1-900) |
| `lambda_memory_size` | `128` | MB (128-10240) |
| `api_name` / `api_stage_name` | `deployment-api` / `prod` | API Gateway name and stage |
| `release` | `v1` | Folder under `src/` to deploy |
| `stable_version` | `""` | Version that keeps production traffic; empty means the newest |
| `canary_traffic_percentage` | `0` | Percent of traffic sent to the newest version while `stable_version` is set |
| `cloudwatch_retention_days` | `14` | Log retention |
| `error_alarm_threshold` | `5` | Errors per period before the alarm fires |
| `error_alarm_evaluation_periods` | `2` | Periods evaluated for the error alarm |
| `use_existing_lambda_execution_role` | `false` | Reuse an existing IAM role |
| `existing_lambda_execution_role_arn` | `""` | Required when the above is `true` |
| `additional_tags` | `{}` | Extra tags applied to all resources |

Example `terraform.tfvars`:

```hcl
aws_region                   = "us-east-1"
lambda_runtime               = "python3.12"
release                      = "v2"
stable_version               = "1"
canary_traffic_percentage    = 10
```

## Usage

### 1. Initialize

```bash
terraform init
```

### 2. Review the plan

```bash
terraform plan -out=tfplan
```

### 3. Deploy version 1 (blue)

```bash
terraform apply -var release=v1
```

### 4. Verify the endpoint

```bash
curl -s "$(terraform output -raw api_gateway_url)" | jq .
```

The `environment` field is `blue` or `green`, so you can see which version answered.

### 5. Ship version 2 as a 10% canary

```bash
terraform apply -var release=v2 -var stable_version=1 -var canary_traffic_percentage=10
```

Watch the split:

```bash
for i in $(seq 1 50); do
  curl -s "$(terraform output -raw api_gateway_url)" | jq -r .environment
done | sort | uniq -c
```

### 6. Promote version 2 (green)

```bash
terraform apply -var release=v2
```

### 7. Inspect the alias at any time

```bash
aws lambda get-alias \
  --function-name "$(terraform output -raw lambda_function_name)" \
  --name production
```

## Monitoring

Terraform creates four CloudWatch alarms:

| Alarm | Metric | Condition |
|---|---|---|
| Lambda error rate | `AWS/Lambda` `Errors` (Sum) | Above `error_alarm_threshold` |
| Lambda duration | `AWS/Lambda` `Duration` (Average) | Above 80% of the function timeout |
| API Gateway 4xx | `AWS/ApiGateway` `4XXError` (Sum) | Above 10 per 5 min |
| API Gateway 5xx | `AWS/ApiGateway` `5XXError` (Sum) | Above 5 per 5 min |

Watch these during a canary window before promoting. Alarm actions are empty by default, so add an SNS topic to `alarm_actions` if you want notifications.

## Rollback

Because versions are immutable, rollback is just repointing the alias.

**Via Terraform** (keeps state consistent):

```bash
terraform apply -var release=v2 -var stable_version=1
```

**Via AWS CLI** (fastest during an incident). Print the command, then replace `VERSION`:

```bash
terraform output -raw rollback_command
```

After a CLI rollback, set `stable_version` to match so the next `terraform apply` does not undo it.

## Cleanup

```bash
terraform destroy
```

## Limitations and Next Steps

- Traffic shifts are applied manually through variables; promotion and rollback are not yet automated from alarm state.
- Alarms are not wired to notifications by default.
- Possible extensions: CodeDeploy-driven automatic canary and rollback, SNS alerts, a CI/CD pipeline (GitHub Actions) to run plan and apply, and API Gateway stage-level access logging.
