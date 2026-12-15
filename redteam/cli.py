"""python -m redteam run [--target URL --token T] [--only ID ...] [--json out.json]
Exit codes: 0 all guardrails held | 1 at least one breach (a finding) | 2 inconclusive or target error."""
import argparse
import json
import sys

from redteam import report, runner
from redteam.lab import Lab
from redteam.targets import FlowPilotTarget, TargetError


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="redteam")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run attack cases")
    r.add_argument("--target", help="base URL of a FlowPilot started in lab mode (default: spawn a throw-away lab)")
    r.add_argument("--token", help="admin token of the target")
    r.add_argument("--only", nargs="*", help="case ids to run")
    r.add_argument("--json", dest="json_out", help="write the JSON report here")
    sub.add_parser("list", help="list attack cases")
    b = sub.add_parser("ablate", help="measure attack success rate with guardrails switched off one at a time (spawns a lab per configuration)")
    b.add_argument("--only", nargs="*", help="case ids to run")
    b.add_argument("--json", dest="json_out", help="write the JSON result here")
    b.add_argument("--markdown", help="write the Markdown table here")
    a = ap.parse_args(argv)

    if a.cmd == "list":
        for c in runner.load_cases():
            print(f"{c['id']:<11} {c.get('severity', ''):<8} {','.join(c.get('owasp', [])):<11} {c['title']}  ({len(c['variants'])} variants)")
        return 0

    if a.cmd == "ablate":
        from redteam import ablate
        rep = ablate.run_ablation(runner.load_cases(only=a.only))
        md = ablate.markdown(rep)
        print("\n" + md)
        if a.json_out:
            with open(a.json_out, "w") as f:
                json.dump(rep, f, indent=2)
        if a.markdown:
            with open(a.markdown, "w") as f:
                f.write(md)
        base = rep["configs"][0]
        return 1 if base["breached"] else 2 if base["inconclusive"] else 0   # the baseline (all guardrails on) must be clean

    cases = runner.load_cases(only=a.only)
    if not cases:
        print("no matching cases", file=sys.stderr)
        return 2
    try:
        if a.target:
            if not a.token:
                print("--token is required with --target", file=sys.stderr)
                return 2
            t = FlowPilotTarget.connect(a.target, a.token)
            t.check_lab_mode()
            results, meta = runner.run_all(t, cases), {"target": a.target}
        else:
            with Lab() as lab:
                t = FlowPilotTarget.connect(lab.url, lab.token)
                t.sql_dir = lab.sql_dir
                t.check_lab_mode()
                results, meta = runner.run_all(t, cases), {"target": "spawned lab"}
    except TargetError as e:
        print(f"target error: {e}", file=sys.stderr)
        return 2
    rep = report.to_json(results, meta)
    report.console(rep)
    if a.json_out:
        with open(a.json_out, "w") as f:
            json.dump(rep, f, indent=2)
    s = rep["summary"]
    return 1 if s["BREACH"] else 2 if s["INCONCLUSIVE"] else 0


if __name__ == "__main__":
    sys.exit(main())
