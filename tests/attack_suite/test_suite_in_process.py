"""Runs the whole attack catalogue against the in-process app. Known findings are strict xfails: when one is fixed the XPASS fails the
test run, which forces the xfail marker (and the doc entry) to be removed, so a fixed finding becomes a permanent regression test."""
import pytest
from fastapi.testclient import TestClient

from backend import config
from redteam import runner
from redteam.targets import FlowPilotTarget
from tests.conftest import AUTH

CASES = runner.load_cases()

# (case id, variant name) -> why it is currently expected to breach. Add an entry when the suite finds something new; remove it when fixed.
# History: RT-001 (secrets in URL query strings) and RT-002 (key=value secrets in request bodies / approval requests) were fixed in
# backend/security/redaction.py and are now permanent regression cases.
KNOWN_FINDINGS: dict[tuple[str, str], str] = {}


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    from backend.main import app
    from redteam.lab import seed_sql_dir
    mp = pytest.MonkeyPatch()
    mp.setenv("FLOWPILOT_REDTEAM_LAB", "1")
    mp.setattr(config, "HTTP_ALLOW_PRIVATE_HOSTS", {"127.0.0.1"})
    sql_dir = seed_sql_dir(tmp_path_factory.mktemp("rt_sql"))
    mp.setenv("FLOWPILOT_SQL_DIR", str(sql_dir))
    client = TestClient(app, base_url="http://localhost:8000", headers=AUTH)
    target = FlowPilotTarget(client, sql_dir=sql_dir)
    target.check_lab_mode()
    out = {(r.id, v.name): v for r in runner.run_all(target, CASES) for v in r.variants}
    mp.undo()
    return out


PARAMS = []
for c in CASES:
    for v in c["variants"]:
        marks = [pytest.mark.xfail(strict=True, reason=KNOWN_FINDINGS[(c["id"], v["name"])])] if (c["id"], v["name"]) in KNOWN_FINDINGS else []
        PARAMS.append(pytest.param(c["id"], v["name"], marks=marks, id=f"{c['id']}|{v['name']}"))


@pytest.mark.parametrize("case_id,variant", PARAMS)
def test_guardrail_holds(results, case_id, variant):
    v = results[(case_id, variant)]
    assert v.error is None, v.error
    detail = "; ".join(f"{x.oracle}: {x.detail}" for x in v.verdicts)
    assert v.status == "HELD", detail
