#!/usr/bin/env bash
# Fair A/B: every configuration starts from a freshly created stack so backlog from earlier runs cannot skew results.
#   ./loadtest/compare.sh  → prints k6 summary lines for: tracing off | 10% sampled | 100% sampled
set -euo pipefail
cd "$(dirname "$0")/.."
run() {
  docker compose down -v >/dev/null 2>&1
  env "$@" docker compose up -d >/dev/null 2>&1
  sleep 50
  docker run --rm -i --network flowpilot_default -e BASE_URL=http://api:8000 -e TOKEN=dev-service-token -e RATE=3 \
    -v "$PWD/loadtest:/s" grafana/k6 run --summary-trend-stats="avg,p(95)" /s/k6-api.js 2>&1 \
    | grep -E "scenario:reads|run_submit_ms\.|http_req_failed\.|http_reqs\." || true
}
echo "== tracing OFF";        run OTEL_ENDPOINT=
echo "== tracing 10% sampled"; run OTEL_SAMPLE_RATIO=0.1
echo "== tracing 100%";        run OTEL_SAMPLE_RATIO=1.0
