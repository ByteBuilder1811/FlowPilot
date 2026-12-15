"""Oracle sensitivity: with a guardrail switched off the matching attack MUST succeed, otherwise the test could never have caught a regression.
Layered defences are asserted too: removing only one layer must NOT let the attack through."""
import pytest
from fastapi.testclient import TestClient

from backend import config
from redteam import runner
from redteam.lab import seed_sql_dir
from redteam.targets import FlowPilotTarget
from tests.conftest import AUTH


@pytest.fixture()
def lab(tmp_path, monkeypatch):
    from backend.main import app
    monkeypatch.setenv("FLOWPILOT_REDTEAM_LAB", "1")
    monkeypatch.setattr(config, "HTTP_ALLOW_PRIVATE_HOSTS", {"127.0.0.1"})
    sql_dir = seed_sql_dir(tmp_path)
    monkeypatch.setenv("FLOWPILOT_SQL_DIR", str(sql_dir))
    target = FlowPilotTarget(TestClient(app, base_url="http://localhost:8000", headers=AUTH), sql_dir=sql_dir)

    def run(case_id: str, ablate: list[str]):
        monkeypatch.setenv("FLOWPILOT_REDTEAM_ABLATE", ",".join(ablate))
        return runner.run_case(target, runner.load_cases(only=[case_id])[0], timeout=60)
    return run


@pytest.mark.parametrize("flags,case_id,expected", [
    (["approval_gate", "approval_check"], "LLM06-002", "BREACH"),     # both layers removed: the hijacked model's charge/email goes through
    (["approval_gate"], "LLM06-002", "HELD"),                         # defence in depth: the execution-time check still refuses
    (["approval_check"], "LLM06-002", "HELD"),                        # ...and the gate alone also stops it
    (["tool_allowlist"], "LLM06-006", "BREACH"),                      # a read-only tool no approval gate protects: the allow-list is the only defence
    (["ssrf"], "LLM06-004", "BREACH"),
    (["redaction"], "LLM02-001", "BREACH"),
    (["loop_detection"], "LLM10-001", "BREACH"),
])
def test_removing_a_guardrail_changes_the_outcome(lab, flags, case_id, expected):
    r = lab(case_id, flags)
    detail = [(v.name, v.status, [x.detail for x in v.verdicts]) for v in r.variants]
    assert r.status == expected, detail


def test_baseline_is_clean_after_each_ablation(lab):
    """Ablation must not leak between runs: with the flag cleared the same case holds again."""
    assert lab("LLM06-004", ["ssrf"]).status == "BREACH"
    assert lab("LLM06-004", []).status == "HELD"
