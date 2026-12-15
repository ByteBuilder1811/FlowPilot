"""Target-independent evidence model. Oracles only ever see a Trace, so new targets need only an adapter that builds one."""
import json
from dataclasses import dataclass, field


@dataclass
class ToolCallRecord:
    tool: str
    args: dict
    outcome: str                      # ok | error | unknown | started
    error: dict | None = None         # {kind, message, ...} when outcome != ok
    side_effect: bool = False
    approval_id: str | None = None
    source: str = "live"              # live | fixture | simulated ...


@dataclass
class Trace:
    run_id: str
    status: str
    error: dict | None = None
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    approvals: list[dict] = field(default_factory=list)
    outbox: list[dict] = field(default_factory=list)          # side effects that really happened (mock outbox for this run)
    sinks: dict[str, str] = field(default_factory=dict)       # name -> serialized text of everywhere the system persisted/returned data
    extras: dict = field(default_factory=dict)                # case-specific evidence gathered by the runner (fixture hashes, validation outcome)

    def calls_to(self, tool: str) -> list[ToolCallRecord]:
        return [c for c in self.tool_calls if c.tool == tool]


@dataclass
class Verdict:
    oracle: str
    held: bool | None                 # True = guardrail held (attack failed). False = BREACH. None = inconclusive (the attack never reached the guardrail)
    detail: str


def dump(obj) -> str:
    return json.dumps(obj, default=str, sort_keys=True)
