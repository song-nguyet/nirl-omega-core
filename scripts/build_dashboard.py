"""Render a static dashboard from the integrated research report (real data:
institutes, registries, ledger, reproducibility, protocols, audit, runtime)."""
import html
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:  # allow `python scripts/build_dashboard.py` without install
    sys.path.insert(0, str(_ROOT))

from nirl_omega.report import build_report


def build_dashboard(root: str | Path = ".", db_path=None, audit_log_path=None,
                    ledger_path=None) -> dict:
    root = Path(root)
    if ledger_path is None:
        ledger_path = root / "evidence" / "ledger" / "ledger.jsonl"
    report = build_report(ledger_path=ledger_path, db_path=db_path, root=root,
                          audit_log_path=audit_log_path)
    inst = report["institutes"]
    reg = report["registries"]
    led = report["ledger"]
    repro = led["reproducibility"]
    prot = report["protocols"]
    aud = report["audit"]
    rt = report["runtime"]
    audit_valid = (aud.get("verify", {}).get("valid")
                   if aud.get("present") else None)
    rows = "".join(f"<tr><td>{html.escape(i['id'])}</td>"
                   f"<td>{html.escape(i['name'])}</td>"
                   f"<td>{html.escape(i['execution_capability'])}</td></tr>"
                   for i in report_institutes())
    runtime_html = ""
    if rt.get("present"):
        obs = rt.get("observatory", {})
        ing = rt.get("ingestion", {})
        runtime_html = (
            f"<p>Runtime: Fabric nodes: {rt['fabric_nodes']} | Edges: "
            f"{rt['fabric_edges']} | Memory records: {rt['memory_records']} | "
            f"Workflows: {rt['workflows']} | World models: "
            f"{rt['world_models']} | Kalman filters: "
            f"{rt.get('kalman_filters', 0)} | Observatory indicators: "
            f"{obs.get('indicators', 0)} | Ingestion entries: "
            f"{ing.get('entries', 0)} | Review cases: "
            f"{rt.get('review_cases', 0)} | Campaigns: "
            f"{rt.get('campaigns', 0)} | Claims: "
            f"{rt.get('claims', 0)}</p>")
    else:
        runtime_html = "<p>Runtime state not provided.</p>"
    lim = "".join(f"<li>{html.escape(x)}</li>"
                  for x in report.get("limitations", []))
    page = f"""<!doctype html><title>NIRL Omega Dashboard</title>
<h1>NIRL Ω Core Dashboard</h1>
<p>System status: operational (static render). Institutes: {inst['count']}.
Engines: {reg['engines']}. Layers: {reg['layers']}.
Logical institutes: {reg['institutes']} ({reg['institutes_tested']} tested / {reg['institutes_proposed']} proposed).
Evidence records: {led['records']}. Ledger valid: {led['verify'].get('valid')}.
Ledger head: {str(led.get('head_hash', ''))[:16]}…</p>
<p>Protocols valid: {prot['valid']} ({prot['tested']} tested / {prot['proposed']} proposed).
Reproducibility: {repro['reproduced']} reproduced / {repro['failed']} not reproduced.</p>
<p>Audit log: present {aud.get('present')} valid {audit_valid}.</p>
{runtime_html}
<table><tr><th>Institute</th><th>Name</th><th>Capability</th></tr>{rows}</table>
<h2>Limitations</h2><ul>{lim}</ul>
<p>Benchmark results, agent activity, security alerts and resource consumption
are served by the API (/api/v1/*); this static page shows report data.</p>"""
    out = root / "frontend" / "dashboard" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    info = {
        "institutes": inst["count"], "engines": reg["engines"],
        "evidence_records": led["records"],
        "ledger_valid": bool(led["verify"].get("valid")),
        "ledger_head": led.get("head_hash"),
        "layers": reg["layers"], "institutes_60": reg["institutes"],
        "protocols_valid": bool(prot["valid"]),
        "audit_present": bool(aud.get("present")),
        "audit_valid": audit_valid,
        "reproduced": repro["reproduced"],
        "not_reproduced": repro["failed"],
        "runtime_present": bool(rt.get("present")),
    }
    if rt.get("present"):
        info.update({
            "fabric_nodes": rt["fabric_nodes"],
            "workflows": rt["workflows"],
            "world_models": rt["world_models"],
            "kalman_filters": rt.get("kalman_filters", 0),
            "review_cases": rt.get("review_cases", 0),
            "ingestion_entries": rt.get("ingestion", {}).get("entries", 0),
            "campaigns": rt.get("campaigns", 0),
            "claims": rt.get("claims", 0),
        })
    return info


def report_institutes():
    from nirl_omega.institutes import INSTITUTES
    return INSTITUTES


if __name__ == "__main__":
    print(json.dumps(build_dashboard(".")))
