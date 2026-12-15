import json

from backend.api import routes


def test_security_endpoint_serves_saved_results(client):
    r = client.get("/api/security/redteam")
    assert r.status_code == 200
    d = r.json()
    assert d["run"]["summary"]["BREACH"] == 0 and d["run"]["summary"]["cases"] >= 11
    assert d["ablation"]["configs"][0]["breached"] == 0          # baseline: every guardrail on
    assert d["ablation"]["configs"][-1]["breached"] > 0          # all off: the tests can fail
    assert "real-model" in d["caveat"]


def test_saved_results_contain_no_local_paths_or_secrets():
    for name in ("redteam_latest.json", "redteam_ablation.json"):
        text = open(f"{routes._SECURITY_DATA}/{name}").read()
        assert "/var/folders" not in text and "/Users/" not in text and "/private/" not in text
        json.loads(text)


def test_security_endpoint_is_read_only_and_degrades_without_data(client, monkeypatch, tmp_path):
    monkeypatch.setattr(routes, "_SECURITY_DATA", str(tmp_path))
    d = client.get("/api/security/redteam").json()
    assert d["run"] is None and d["ablation"] is None
    assert client.post("/api/security/redteam", json={}).status_code in (404, 405)    # nothing here can trigger an attack


def test_runs_list_accepts_several_statuses_and_a_mode(api):
    """The Overview 'Failed / timed out' card links to ?status=failed,timed_out&mode=live and must list exactly those."""
    from backend.db.models import Run, WorkflowVersion
    from backend.db.session import new_id, now, session
    wf = api.post("/api/workflows", json={"name": "multi status"}).json()["id"]
    api.post(f"/api/workflows/{wf}/versions", json={"note": "t"})
    with session() as s:
        vid = s.query(WorkflowVersion).filter_by(workflow_id=wf).first().id
        for st, mode in [("failed", "live"), ("timed_out", "live"), ("succeeded", "live"), ("failed", "fixture_replay"), ("timed_out", "fixture_replay")]:
            s.add(Run(id=new_id("run"), workflow_id=wf, version_id=vid, status=st, mode=mode, created_at=now()))
        s.commit()
    got = api.get(f"/api/runs?workflow_id={wf}&status=failed,timed_out&mode=live").json()
    assert got["total"] == 2 and {r["status"] for r in got["runs"]} == {"failed", "timed_out"} and {r["mode"] for r in got["runs"]} == {"live"}
    assert api.get(f"/api/runs?workflow_id={wf}&status=failed").json()["total"] == 2     # single status unchanged (live + replay)
    assert api.get(f"/api/runs?workflow_id={wf}").json()["total"] == 5
