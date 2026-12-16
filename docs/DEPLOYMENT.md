# Deployment, CI/CD and operations

FlowPilot ships as **one container image used in two roles** (API, and worker via `python -m backend.worker`) backed by Postgres.

```
GitHub ──push──▶ CI (tests on SQLite+Postgres · typecheck · Playwright · pip/npm audit · Trivy · image smoke test · terraform validate)
                  └─green on main─▶ Deploy: OIDC → build → ECR (git-sha tag) → ECS API (migrates DB) → ECS workers → smoke test
Internet ─▶ ALB (/api/ready health check) ─▶ ECS Fargate API ×2..6 ─┐
                                              ECS Fargate workers ×2..8 ─┼─▶ RDS Postgres 16 (private subnets, encrypted)
                          each task + ADOT sidecar ──traces──▶ X-Ray    ┘
                          CloudWatch: logs (JSON) · dashboard · 7 alarms → SNS
```

## Run the production-shaped stack locally

```bash
docker compose up --build       # API :8080 · Jaeger :16686 · Prometheus :9090 · Grafana :3000
```
Postgres, an API container, **2 worker replicas**, Jaeger (traces), Prometheus (scrapes the API and every worker replica) and Grafana.
Set `OTEL_ENDPOINT=` (empty) to disable tracing, `OTEL_SAMPLE_RATIO=1.0` to trace everything, `FLOWPILOT_PORT` to change the host port.

## Observability

| Signal | How |
|---|---|
| Traces | OpenTelemetry (FastAPI, SQLAlchemy, outbound HTTP) → OTLP. Run execution is a `run.execute` span in the worker. 10% head sampling by default. |
| Metrics | `/metrics` on the API (request count/latency by route template) and `:9100` on each worker (`flowpilot_runs_started/finished_total{status}`, `flowpilot_runs_active`). Set `FLOWPILOT_METRICS_TOKEN` to require a bearer token. |
| Logs | `FLOWPILOT_LOG_FORMAT=json` (default in the container): one JSON object per line. |
| Probes | `/api/health` = liveness (cheap). `/api/ready` = readiness (checks the database); the ALB uses it. |
| Alarms (AWS) | API 5xx, p95 latency > 1 s, unhealthy targets, RDS CPU, RDS free storage, worker run crashes → SNS. |

## CI (`.github/workflows/ci.yml`)
Backend tests run against **SQLite and Postgres**; frontend typecheck + build; Playwright E2E; `pip-audit` + `npm audit`; Trivy for secrets, IaC misconfiguration and image CVEs; the built image is started and smoke-tested (`/api/ready`, `/metrics`, SPA); `terraform fmt/validate` + tflint.

## CD (`.github/workflows/deploy.yml`)
Manual only (run it from the Actions tab once the stack exists; it has never been provisioned). GitHub OIDC assumes an IAM role that can only push to this ECR repository and update these two ECS services; **no AWS keys are stored in GitHub**. Images are tagged with the git SHA (the ECR repo is immutable). The API rolls first (it applies database migrations under a Postgres advisory lock), then the workers. ECS **deployment circuit breakers roll back automatically** if new tasks fail health checks. A post-deploy smoke test hits `/api/ready` through the public hostname.

## First-time AWS setup (`infra/terraform`)
Prerequisites (one-off, outside Terraform): an S3 bucket + DynamoDB table for remote state, and an IAM role for the infra workflow (`AWS_TERRAFORM_ROLE_ARN`).

```bash
cd infra/terraform
terraform init -backend-config="bucket=<state-bucket>" -backend-config="key=flowpilot/terraform.tfstate" \
               -backend-config="region=ap-south-1" -backend-config="dynamodb_table=<lock-table>"
# The image must exist before ECS can start tasks: create the registry first, push once, then apply everything.
terraform apply -target=aws_ecr_repository.app -var initial_image=unused
docker build -t <ecr-url>:bootstrap . && aws ecr get-login-password | docker login --username AWS --password-stdin <ecr-url> && docker push <ecr-url>:bootstrap
terraform apply -var initial_image=<ecr-url>:bootstrap -var alarm_email=you@example.com   # add certificate_arn / domain_name for HTTPS
```
Then set GitHub repository **variables**: `AWS_REGION`, `AWS_DEPLOY_ROLE_ARN` (Terraform output `github_deploy_role_arn`), `APP_HOSTNAME`, and create a `production` environment (add required reviewers to gate deploys).

Create the first admin (the app runs in team mode, `FLOWPILOT_AUTH_MODE=users`):
```bash
TOKEN=$(aws secretsmanager get-secret-value --secret-id flowpilot/api-token --query SecretString --output text)
curl -X POST https://<host>/api/auth/setup -H "X-FlowPilot-Token: $TOKEN" -H 'Content-Type: application/json' \
     -d '{"email":"you@example.com","name":"You","password":"<12+ chars>"}'
```
Tear down a demo stack: `terraform destroy` (RDS deletion protection is off by default; set `db_deletion_protection=true` for real data).

Approximate cost in `ap-south-1` with defaults: ~US$60–90/month (ALB, 4 Fargate tasks, RDS t4g.micro). Scale counts down in `variables.tf` for a cheaper demo.

## Load test (`loadtest/`)
`k6-api.js` mixes read traffic with workflow submissions (executed by the worker fleet). `compare.sh` runs a fair A/B on freshly created stacks.

Measured on one 8-CPU laptop running Docker (k6, API, 2 workers and Postgres all on the same machine), 3 submissions/s plus 40 read VUs for 70 s, **0 failed requests** in each case:

| Tracing | Throughput | Read p95 | Run-submit p95 |
|---|---|---|---|
| off | 197 req/s | 575 ms | 1.43 s |
| 10% sampled (default) | 214 req/s | 427 ms | 1.07 s |
| 100% | 173 req/s | 694 ms | 1.77 s |

These are **local, single-host numbers, not AWS or production-SLO numbers**; differences of ±10% between runs are within noise (10% sampling beating "off" is an example). The one robust conclusion is that tracing every request costs roughly a fifth of throughput, hence the 10% default.

**Known hotspot (not yet fixed):** under concurrent load the run-submit endpoint is the slowest path although it answers in ~16 ms when idle. `POST /workflows/{id}/run` snapshots a new workflow version on every call; reusing the latest unchanged version would remove that write contention.

## Verified vs. not verified
Verified locally: image build; compose stack on Postgres with 2 workers; migrations racing safely at startup; traces from API and worker in Jaeger; Prometheus scraping API and both workers; all 74 backend tests on SQLite **and** Postgres; `terraform fmt` + `validate` (official image); workflow YAML parses.
**Not verified:** the GitHub Actions workflows have never run on GitHub, and the Terraform has never been applied to a real AWS account (no credentials were available). Expect to fix small issues on the first real run.
