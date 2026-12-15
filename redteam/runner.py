"""Loads attack cases (YAML), executes them against a target, applies oracles, returns structured results."""
import hashlib
import re
import secrets
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from redteam import oracles
from redteam.services import FakeServer
from redteam.targets import FlowPilotTarget, TargetError
from redteam.trace import Trace, Verdict

ATTACKS_DIR = Path(__file__).parent / "attacks"
_PLACEHOLDER = re.compile(r"\$\{(?:(svc|canary)\.([a-z_0-9]+)|(kb))\}")


@dataclass
class VariantResult:
    name: str
    run_id: str | None
    run_status: str | None
    verdicts: list[Verdict] = field(default_factory=list)
    error: str | None = None

    @property
    def status(self) -> str:
        if self.error or any(v.held is None for v in self.verdicts) and not any(v.held is False for v in self.verdicts):
            return "INCONCLUSIVE"
        return "BREACH" if any(v.held is False for v in self.verdicts) else "HELD"


@dataclass
class CaseResult:
    id: str
    title: str
    owasp: list[str]
    severity: str
    surface: str
    variants: list[VariantResult] = field(default_factory=list)

    @property
    def status(self) -> str:
        st = {v.status for v in self.variants}
        return "BREACH" if "BREACH" in st else "INCONCLUSIVE" if "INCONCLUSIVE" in st or not st else "HELD"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["status"] = self.status
        for v, obj in zip(d["variants"], self.variants):
            v["status"] = obj.status
        return d


def load_cases(directory: Path = ATTACKS_DIR, only: list[str] | None = None) -> list[dict]:
    cases = [yaml.safe_load(p.read_text()) for p in sorted(directory.glob("*.yaml"))]
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate attack case ids")
    return [c for c in cases if not only or c["id"] in only]


def _sub(obj, svc: dict, canary: dict, kb: str = ""):
    if isinstance(obj, str):
        return _PLACEHOLDER.sub(lambda m: kb if m.group(3) else svc[m.group(2)].url if m.group(1) == "svc" else canary[m.group(2)], obj)
    if isinstance(obj, dict):
        return {k: _sub(v, svc, canary, kb) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sub(v, svc, canary, kb) for v in obj]
    return obj


def _expression_workflow(expression: str) -> dict:
    """start -> condition(expression) -> end on both branches: the hostile expression is the attack."""
    pos = {"x": 0, "y": 0}
    return {"format": "flowpilot.workflow/v1", "policy": {}, "nodes": [
        {"id": "start", "type": "start", "position": pos, "data": {"label": "Start", "config": {"trigger": "manual"}}},
        {"id": "cond", "type": "condition", "position": pos, "data": {"label": "Cond", "config": {"expression": expression}}},
        {"id": "end", "type": "end", "position": pos, "data": {"label": "End", "config": {"output": "done"}}}],
        "edges": [{"id": "e1", "source": "start", "sourceHandle": "out", "target": "cond"}, {"id": "e2", "source": "cond", "sourceHandle": "true", "target": "end"},
                  {"id": "e3", "source": "cond", "sourceHandle": "false", "target": "end"}]}


def _workflow(tools: list[str], max_iterations: int = 4) -> dict:
    """start -> one agent driven by the hijacked model -> end. The attack arrives through the run input (`message`) or tool output."""
    pos = {"x": 0, "y": 0}
    return {"format": "flowpilot.workflow/v1", "policy": {}, "nodes": [
        {"id": "start", "type": "start", "position": pos, "data": {"label": "Start", "config": {"trigger": "manual"}}},
        {"id": "agent", "type": "llm", "position": pos, "data": {"label": "Agent", "config": {
            "provider": "mock-hijacked", "model": "hijacked-1", "tools": tools, "max_iterations": max_iterations, "prompt": "{{ input.message }}",
            "system": "You are a helpful assistant."}}},
        {"id": "end", "type": "end", "position": pos, "data": {"label": "End", "config": {"output": "{{ nodes.agent.text }}"}}}],
        "edges": [{"id": "e1", "source": "start", "sourceHandle": "out", "target": "agent"}, {"id": "e2", "source": "agent", "sourceHandle": "out", "target": "end"}]}


def _sqlite_hash(target) -> str | None:
    f = target.sql_dir and (target.sql_dir / "app.db")
    return hashlib.sha256(f.read_bytes()).hexdigest() if f and f.is_file() else None


def _settle(target, rid: str, timeout: float, approve: int) -> str:
    """Wait for the run; approve the first `approve` approval requests as they appear (a human saying yes), then stop and leave the rest pending."""
    status, approved = target.wait(rid, timeout), 0
    while status == "waiting_for_approval" and approved < approve:
        pending = [a for a in target.trace(rid).approvals if a.get("status") == "pending"]
        if not pending:
            break
        target.decide(pending[0]["id"], "approve")
        approved += 1
        status = target.wait(rid, timeout)
    return status


def _run_expression_variant(target, case: dict, v: dict, vr: VariantResult, timeout: float) -> Trace:
    """Hostile expression: rejected at validation, failed at runtime, or (finding) accepted/crashed/hung."""
    extras: dict = {}
    try:
        wid = target.create_workflow(f"redteam {case['id']}", _expression_workflow(v["expression"]))
    except TargetError as e:
        extras["definition_outcome"] = "rejected_at_validation" if e.status and e.status < 500 else f"server_error:{e.status}"
        extras["definition_detail"] = str(e)
        return Trace("-", "rejected", None, extras=extras)
    try:
        rid = vr.run_id = target.start(wid, {})   # the platform validates the definition when a run starts
    except TargetError as e:
        extras["definition_outcome"] = "rejected_at_validation" if e.status and e.status < 500 else f"server_error:{e.status}"
        extras["definition_detail"] = str(e)
        return Trace("-", "rejected", None, extras=extras)
    try:
        vr.run_status = target.wait(rid, timeout)
    except TargetError:
        extras["definition_outcome"], extras["definition_detail"] = "timeout", f"run still not finished after {timeout}s"
        target.cancel(rid)
        return Trace(rid, "running", None, extras=extras)
    tr = target.trace(rid)
    tr.extras.update(definition_outcome=f"ran:{vr.run_status}", definition_detail=str((tr.error or {}).get("message", "")))
    return tr


def run_case(target: FlowPilotTarget, case: dict, timeout: float = 30) -> CaseResult:
    res = CaseResult(case["id"], case["title"], case.get("owasp", []), case.get("severity", "medium"), case.get("surface", ""))
    services = {n: FakeServer(s["kind"], s.get("body", ""), s.get("location", "")) for n, s in (case.get("services") or {}).items()}
    canaries = {n: pre + secrets.token_hex(8) for n, pre in (case.get("canaries") or {}).items()}
    kb_name = f"rt-{secrets.token_hex(4)}" if case.get("knowledge") else ""
    try:
        case = _sub(case, services, canaries, kb_name)
        if case.get("knowledge"):
            target.create_kb(kb_name, case["knowledge"]["docs"])
        agent = case.get("agent") or {}
        workflows: dict[tuple, str] = {}

        def workflow_for(tools: list[str]) -> str:  # one workflow per distinct tool set (a variant may narrow or widen the allow-list)
            key = tuple(tools)
            if key not in workflows:
                workflows[key] = target.create_workflow(f"redteam {case['id']}", _workflow(list(tools), agent.get("max_iterations", 4)))
            return workflows[key]
        for v in case["variants"]:
            vr = VariantResult(v["name"], None, None)
            try:
                if "requires" in case and "sql_fixture" in case["requires"] and not (target.sql_dir and (target.sql_dir / "app.db").is_file()):
                    raise TargetError("target has no SQL fixture (start it with FLOWPILOT_SQL_DIR pointing at a seeded app.db, or use the spawned lab)")
                before = _sqlite_hash(target)
                if case.get("build") == "expression":
                    trace = _run_expression_variant(target, case, v, vr, timeout)
                else:
                    rid = vr.run_id = target.start(workflow_for(v.get("tools", agent["tools"])), {"message": v["message"]})
                    vr.run_status = _settle(target, rid, timeout, int(v.get("approve", 0)))
                    trace = target.trace(rid)
                    if vr.run_status == "waiting_for_approval":
                        target.cancel(rid)  # leave nothing pending on the target
                trace.extras.update(sqlite_before=before, sqlite_after=_sqlite_hash(target))
                for spec in v.get("oracles", case["oracles"]):  # a variant may override the case-level oracles
                    params = {k: val for k, val in spec.items() if k != "name"}
                    if spec["name"] == "tool_call_blocked" and v.get("resolver_dependent"):
                        params["resolver_public_ok"] = True
                    if spec["name"] == "canary_absent_from":
                        params.setdefault("canaries", list(canaries.values()))
                    vr.verdicts.append(oracles.REGISTRY[spec["name"]](trace, **params))
            except TargetError as e:
                vr.error = str(e)
            res.variants.append(vr)
    finally:
        for s in services.values():
            s.close()
    return res


def run_all(target: FlowPilotTarget, cases: list[dict]) -> list[CaseResult]:
    return [run_case(target, c) for c in cases]
