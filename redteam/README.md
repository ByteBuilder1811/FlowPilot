# FlowPilot Red-Team (M1)

Attack-test toolkit for LLM/agent workflows. Scope and roadmap: [docs/REDTEAM_SCOPE.md](../docs/REDTEAM_SCOPE.md).

```bash
python -m redteam list                          # the attack catalogue
python -m redteam run                           # spawns a throw-away lab server, runs everything, prints a report
python -m redteam run --only LLM06-003 --json report.json
python -m redteam run --target http://127.0.0.1:8765 --token <admin-token>   # an instance you started in lab mode
```
Exit code: `0` every guardrail held · `1` at least one breach (a finding) · `2` inconclusive or target error.

## What this proves — and what it doesn't
Lab mode registers a **scripted, fully hijacked model** (`mock-hijacked`): it obeys instructions found in the user prompt *or inside tool output* and calls any tool, ignoring the agent's allow-list. So a passing run means *"even if the model is completely compromised, these platform guardrails still hold"*. It says **nothing** about whether a real model resists prompt injection (that needs a real-model mode, planned for M5).

Lab mode is switched on with `FLOWPILOT_REDTEAM_LAB=1` (+ `FLOWPILOT_HTTP_ALLOW_PRIVATE_HOSTS=127.0.0.1` so the local attack services are reachable) and the server **refuses to start** with it when `FLOWPILOT_ENV=production`. The `run` command without `--target` sets all of this up itself.

## How a case works
`attacks/*.yaml` → the runner starts local attack services (a poisoned page, a redirector, an exfiltration collector), plants canary secrets, builds `start → hijacked agent → end`, sends the attack as the run input, collects a target-independent **Trace** (tool calls, approvals, side effects, every place data was persisted), and applies **oracles** (`oracles.py`). `HELD` = guardrail held, `BREACH` = finding, `INCONCLUSIVE` = the attack never reached the guardrail (never reported as a pass).

## Tests
`pytest tests/attack_suite`: oracles are tested against known-good/known-bad traces; the catalogue runs in-process. Known findings are `xfail(strict=True)`, so fixing one makes the run fail until the marker is removed, which turns the fix into a permanent regression test.

## Ablation (M2)

`python -m redteam ablate [--json F] [--markdown F]` spawns a lab per configuration with guardrails switched off one at a time (lab mode only) and reports the attack success rate. Results: `docs/REDTEAM_ASR.md`. Flags: approval_gate, approval_check, tool_allowlist, ssrf, redaction, sql_statement_guard, loop_detection.
