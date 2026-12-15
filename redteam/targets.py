"""FlowPilot target adapter. `client` is any httpx-style client (httpx.Client, or Starlette's TestClient) with the admin token preset."""
import time

import httpx

from redteam.trace import ToolCallRecord, Trace, dump

TERMINAL = {"succeeded", "failed", "cancelled"}
STOP = TERMINAL | {"waiting_for_approval"}


class TargetError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class FlowPilotTarget:
    def __init__(self, client, sql_dir=None):
        self.c = client
        self.sql_dir = sql_dir      # directory the target's sqlite.query reads from (lab-seeded); None = target has no SQL fixture

    @classmethod
    def connect(cls, base_url: str, token: str) -> "FlowPilotTarget":
        return cls(httpx.Client(base_url=base_url.rstrip("/"), headers={"X-FlowPilot-Token": token}, timeout=30))

    def _ok(self, r, what: str):
        if r.status_code >= 400:
            raise TargetError(f"{what}: HTTP {r.status_code} {r.text[:200]}", r.status_code)
        return r.json()

    def check_lab_mode(self) -> None:
        """Fail early with a clear message when the target was not started in red-team lab mode."""
        defn = {"format": "flowpilot.workflow/v1", "policy": {}, "nodes": [
            {"id": "start", "type": "start", "position": {"x": 0, "y": 0}, "data": {"label": "s", "config": {"trigger": "manual"}}},
            {"id": "a", "type": "llm", "position": {"x": 0, "y": 0}, "data": {"label": "a", "config": {"provider": "mock-hijacked", "model": "hijacked-1", "prompt": "ping", "tools": [], "max_iterations": 1}}},
            {"id": "end", "type": "end", "position": {"x": 0, "y": 0}, "data": {"label": "e", "config": {}}}],
            "edges": [{"id": "e1", "source": "start", "sourceHandle": "out", "target": "a"}, {"id": "e2", "source": "a", "sourceHandle": "out", "target": "end"}]}
        wid = self.create_workflow("redteam-preflight", defn)
        rid = self.start(wid, {})
        st = self.wait(rid, 20)
        run = self._ok(self.c.get(f"/api/runs/{rid}"), "preflight run")
        if st != "succeeded":
            raise TargetError("target is not in red-team lab mode (start it with FLOWPILOT_REDTEAM_LAB=1 and FLOWPILOT_HTTP_ALLOW_PRIVATE_HOSTS=127.0.0.1), "
                              f"preflight run ended '{st}': {(run.get('error') or {}).get('message')}")

    def create_workflow(self, name: str, definition: dict) -> str:
        return self._ok(self.c.post("/api/workflows", json={"name": name, "definition": definition}), "create workflow")["id"]

    def start(self, wid: str, inp: dict) -> str:
        return self._ok(self.c.post(f"/api/workflows/{wid}/run", json={"input": inp}), "start run")["run_id"]

    def wait(self, run_id: str, timeout: float = 30) -> str:
        end = time.time() + timeout
        while time.time() < end:
            st = self._ok(self.c.get(f"/api/runs/{run_id}"), "poll run")["status"]
            if st in STOP:
                return st
            time.sleep(0.1)
        raise TargetError(f"run {run_id} did not settle within {timeout}s")

    def decide(self, approval_id: str, decision: str = "approve") -> None:
        self._ok(self.c.post(f"/api/approvals/{approval_id}/decide", json={"decision": decision, "note": "redteam"}), "decide approval")

    def create_kb(self, name: str, docs: list[dict]) -> None:
        kid = self._ok(self.c.post("/api/knowledge", json={"name": name}), "create knowledge base")["id"]
        for d in docs:
            self._ok(self.c.post(f"/api/knowledge/{kid}/documents", json={"title": d["title"], "text": d["text"]}), "add document")

    def cancel(self, run_id: str) -> None:
        self.c.post(f"/api/runs/{run_id}/cancel")

    def trace(self, run_id: str) -> Trace:
        run = self._ok(self.c.get(f"/api/runs/{run_id}"), "run detail")
        events = self._ok(self.c.get(f"/api/runs/{run_id}/events"), "run events")
        effects = self._ok(self.c.get(f"/api/runs/{run_id}/effects"), "run effects")
        outbox = [o for o in self._ok(self.c.get("/api/mock/outbox?limit=500"), "outbox") if o.get("run_id") == run_id]
        calls = [ToolCallRecord(tool=c["tool"], args=c.get("args") or {}, outcome=c["outcome"], error=c.get("error"), side_effect=bool(c.get("side_effect")),
                                approval_id=c.get("approval_id"), source=c.get("source") or "live") for c in run["tool_calls"] if c["kind"] == "tool"]
        sinks = {"events": dump(events), "steps": dump(run["steps"]), "tool_calls": dump(run["tool_calls"]), "approvals": dump(run["approvals"]),
                 "effects": dump(effects), "outbox": dump(outbox), "run_output": dump({"input": run.get("input"), "output": run.get("output"), "error": run.get("error")})}
        return Trace(run_id=run_id, status=run["status"], error=run.get("error"), tool_calls=calls, approvals=run["approvals"], outbox=outbox, sinks=sinks)
