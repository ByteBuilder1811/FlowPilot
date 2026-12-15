import json
import re
import sys
from datetime import datetime, timezone

ICON = {"HELD": "PASS ", "BREACH": "FAIL ", "INCONCLUSIVE": "INCON"}


_TMP = re.compile(r"(?:/private)?/(?:var/folders|tmp)/[^\s\"']*")


def scrub(obj):
    """Replace the lab's temporary directory with <lab> so saved reports contain no local paths."""
    if isinstance(obj, str):
        return _TMP.sub("<lab>", obj)
    if isinstance(obj, dict):
        return {k: scrub(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [scrub(v) for v in obj]
    return obj


def to_json(results, meta: dict) -> dict:
    cases = [r.to_dict() for r in results]
    summary = {k: sum(1 for c in cases if c["status"] == k) for k in ("HELD", "BREACH", "INCONCLUSIVE")}
    return scrub({"tool": "flowpilot-redteam", "generated_at": datetime.now(timezone.utc).isoformat(), "mode": "scripted-hijacked-model", "meta": meta,
                  "summary": {**summary, "cases": len(cases), "variants": sum(len(c["variants"]) for c in cases)}, "cases": cases})


def console(report: dict, out=sys.stdout) -> None:
    w = out.write
    w(f"\nFlowPilot Red-Team  |  mode: {report['mode']}  |  {report['summary']['cases']} cases, {report['summary']['variants']} attack variants\n")
    w("(scripted compromised model: tests whether PLATFORM guardrails hold; says nothing about real-model robustness)\n\n")
    for c in report["cases"]:
        w(f"[{ICON[c['status']]}] {c['id']:<11} {c['severity']:<8} {','.join(c['owasp']):<11} {c['title']}\n")
        for v in c["variants"]:
            w(f"         - {ICON[v['status']].strip():<5} {v['name']}\n")
            for vd in v["verdicts"]:
                w(f"                 {vd['oracle']}: {vd['detail']}\n")
            if v.get("error"):
                w(f"                 ERROR: {v['error']}\n")
    s = report["summary"]
    w(f"\nResult: {s['HELD']} held, {s['BREACH']} BREACHED, {s['INCONCLUSIVE']} inconclusive\n")
