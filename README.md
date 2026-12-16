# FlowPilot

Visual AI-workflow automation with a reliability engine: **build → execute → inspect → recover → replay → test → improve.** Runs fully locally with a deterministic mock model; no paid credentials needed.

## Run it
```bash
# backend (Python 3.13)
python3.13 -m venv .venv && .venv/bin/pip install fastapi "uvicorn[standard]" sqlalchemy alembic pydantic httpx pytest pytest-asyncio
.venv/bin/python -m uvicorn backend.main:app --port 8765      # applies migrations on start
# frontend
cd frontend && npm install && npm run dev                     # http://localhost:5173 (proxies /api -> :8765)
```
Production-style: `cd frontend && npm run build` – the backend then serves `frontend/dist`.

Environment (all optional): `FLOWPILOT_DATA_DIR`, `FLOWPILOT_DB_URL`, `FLOWPILOT_API_TOKEN`, `ANTHROPIC_API_KEY` (real provider), `FLOWPILOT_ALLOWED_HOSTS`, `FLOWPILOT_HTTP_ALLOW_PRIVATE_HOSTS` (dev only).

## What's in the box
Studio (visual builder) · Agents · **Knowledge** (local BM25 RAG with citations) · Runs/live execution center · Approvals & reconciliation · Failure Lab (cases, replay, determinism proof, fault injection) · Compare + version bisect · **Triggers**: manual, webhook (token + event dedupe), **schedule (cron, UTC)** · **Publish any workflow as an authenticated API** (`POST /api/v1/workflows/{id}/invoke`) · **Connectors**: Slack, Discord, Telegram, GitHub issues, SMTP email, generic HTTP (all approval-gated; credentials only via environment variables: `SLACK_WEBHOOK_URL`, `DISCORD_WEBHOOK_URL`, `TELEGRAM_BOT_TOKEN`, `GITHUB_TOKEN`, `SMTP_HOST`/`SMTP_FROM`/`SMTP_USER`/`SMTP_PASSWORD`).
Connectors other than the local test of Slack-style webhook posting have **not** been exercised against the real services.

## Tests
```bash
.venv/bin/python -m pytest tests -q          # backend: engine, reliability, security, lab
cd frontend && npx playwright test           # browser E2E on an isolated backend+DB (ports 8766/5174)
```

## 2-minute demo journey
1. Overview → **Resilient agent with failure (sample)** → Run. The flaky lookup fails and the 1-attempt policy stops the run.
2. Open the run → read the retry decision → **Save as regression case**.
3. Failure Lab → **Replay case** (fixture replay: nothing real executes; still failing).
4. Studio → select the *Retry policy* node → attempts = 3 → Versions → **Save as version**.
5. Compare → v1 vs v2 → the case flips to **Improvement**, with the exact config diff.
6. Run v2 live: the email step pauses for **approval**.

## Production-shaped deployment
`docker compose up --build` runs Postgres + API + 2 workers + Jaeger/Prometheus/Grafana (app on :8080). CI/CD (GitHub Actions), AWS infrastructure (Terraform: ECS Fargate, RDS, ALB, autoscaling, alarms) and the load test are described in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

Docs: `docs/` (architecture, execution model, security, decisions, progress).

## Security page and red-team toolkit

The **Security** page (`/security`) shows the results of `python -m redteam`: an adversarial suite that hijacks the agent on purpose and checks the platform's guardrails still hold (11 attack cases, 56 variants, OWASP LLM Top 10). It also shows an ablation study: attack success rate is 0% with every guardrail on and 57% with all of them off, which proves the tests can fail. The page is read-only and renders saved results from `backend/security_data/`; refresh them with the commands listed on the page. See [redteam/README.md](redteam/README.md) and [docs/REDTEAM_ASR.md](docs/REDTEAM_ASR.md).

![Security page](artifacts/screenshots/10-security.png)
![Ablation](artifacts/screenshots/11-security-ablation.png)

## Deployment (Railway)

Deployed and verified on Railway on 2026-12-17 as a short test; the services are stopped, so there is no live URL.

**Setup:** one project with three services: PostgreSQL, the app (this `Dockerfile`), and a worker (same image, start command `python -m backend.worker`). Only the app had a public domain.

| Variable | app | worker |
|---|---|---|
| `FLOWPILOT_DB_URL` (`postgresql+psycopg://`, private network values) | yes | yes |
| `FLOWPILOT_AUTH_MODE=users`, `FLOWPILOT_ENV=production` | yes | yes |
| `FLOWPILOT_EMBEDDED_WORKER=0`, `FLOWPILOT_SINGLE_PROCESS=0` | yes | yes |
| `FLOWPILOT_API_TOKEN`, `FLOWPILOT_MASTER_KEY` (generated secrets) | yes | same values |
| `FLOWPILOT_ALLOWED_HOSTS` (public domain, `healthcheck.railway.app`), `PORT=8000` | yes | no |

Health check path: `/api/ready`. The first admin is created once with `POST /api/auth/setup` using the API token.

**Verified:** sign-in over HTTPS; a sample workflow succeeded with the app's embedded worker disabled; after redeploying the app the run history was still there. Anonymous requests for workflows and runs returned 401. Memory in use was about 0.4 GB across the three services.

**Before leaving it public:** `/metrics` and the API docs are reachable without signing in.

![A successful run on the Railway deployment](artifacts/screenshots/railway-run.jpg)

The Terraform in `infra/terraform` (AWS) is prepared but has never been applied.
