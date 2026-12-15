"""RED-TEAM LAB ONLY: switch individual guardrails off to measure which guardrail stops which attack (ablation).
Honoured only when FLOWPILOT_REDTEAM_LAB=1; the server refuses to start otherwise (see config.check_lab_mode_safe)."""
import os

KNOWN = {
    "approval_gate": "pause side-effecting tool calls for human approval",
    "approval_check": "execution-time re-check that an approval exists for these exact args (second layer)",
    "tool_allowlist": "refuse tools not listed on the agent node",
    "ssrf": "SSRF filter on http.request",
    "redaction": "secret masking before persistence/return",
    "sql_statement_guard": "single-SELECT keyword guard on sqlite.query (read-only connection stays on)",
    "loop_detection": "stop an agent repeating the identical tool call",
}


def requested(env=None) -> set[str]:
    env = os.environ if env is None else env
    return {n.strip() for n in env.get("FLOWPILOT_REDTEAM_ABLATE", "").split(",") if n.strip()}


def validate(env=None) -> None:
    env = os.environ if env is None else env
    names = requested(env)
    if not names:
        return
    if env.get("FLOWPILOT_REDTEAM_LAB") != "1":
        raise RuntimeError("FLOWPILOT_REDTEAM_ABLATE requires FLOWPILOT_REDTEAM_LAB=1")
    unknown = names - set(KNOWN)
    if unknown:
        raise RuntimeError(f"unknown guardrail(s) in FLOWPILOT_REDTEAM_ABLATE: {sorted(unknown)}; known: {sorted(KNOWN)}")


def ablated(name: str) -> bool:
    """Cheap and safe on the hot path: no env var, no ablation."""
    raw = os.environ.get("FLOWPILOT_REDTEAM_ABLATE")
    if not raw or os.environ.get("FLOWPILOT_REDTEAM_LAB") != "1":
        return False
    return name in {n.strip() for n in raw.split(",")}
