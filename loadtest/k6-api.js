// Load test: mixed read traffic plus workflow submissions (which the worker fleet executes asynchronously).
// RATE = workflow submissions per second (default 3). Start from a clean stack: `docker compose down -v && docker compose up -d`.
//   docker run --rm -i --network flowpilot_default -e BASE_URL=http://api:8000 -e TOKEN=dev-service-token \
//     -v "$PWD/loadtest:/s" grafana/k6 run /s/k6-api.js
import http from 'k6/http'
import { check, sleep } from 'k6'
import { Trend, Counter } from 'k6/metrics'

const BASE = __ENV.BASE_URL || 'http://localhost:8080'
const TOKEN = __ENV.TOKEN || 'dev-service-token'
const H = { headers: { 'X-FlowPilot-Token': TOKEN, 'Content-Type': 'application/json' } }

const submitLatency = new Trend('run_submit_ms', true)
const runsSubmitted = new Counter('runs_submitted')

export const options = {
  scenarios: {
    reads: { executor: 'ramping-vus', exec: 'reads', startVUs: 5, stages: [{ duration: '20s', target: 40 }, { duration: '40s', target: 40 }, { duration: '10s', target: 0 }] },
    submit: { executor: 'constant-arrival-rate', exec: 'submit', rate: Number(__ENV.RATE || 3), timeUnit: '1s', duration: '70s', preAllocatedVUs: 20, maxVUs: 60 },
  },
  thresholds: {
    'http_req_failed': ['rate<0.01'],
    // Regression gate calibrated to the single-laptop compose baseline (see docs/DEPLOYMENT.md), not a production SLO.
    'http_req_duration{scenario:reads}': ['p(95)<600'],
    'run_submit_ms': ['p(95)<1500'],
  },
}

export function setup() {
  const r = http.post(`${BASE}/api/examples/research/load`, null, H)
  check(r, { 'example loaded': (x) => x.status === 200 })
  return { wid: r.json('id') }
}

export function reads() {
  const r = http.batch([['GET', `${BASE}/api/ready`], ['GET', `${BASE}/api/workflows`, null, H], ['GET', `${BASE}/api/runs?limit=20`, null, H]])
  check(r[0], { 'ready 200': (x) => x.status === 200 })
  check(r[1], { 'workflows 200': (x) => x.status === 200 })
  sleep(0.2)
}

export function submit(data) {
  const r = http.post(`${BASE}/api/workflows/${data.wid}/run`, JSON.stringify({ input: { topic: 'bounded retries' } }), H)
  submitLatency.add(r.timings.duration)
  if (check(r, { 'run accepted': (x) => x.status === 200 })) runsSubmitted.add(1)
}
