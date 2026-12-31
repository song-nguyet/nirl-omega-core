"""Render a static dashboard from real institutes/ledger/engine data."""
import html
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:  # allow `python scripts/build_dashboard.py` without install
    sys.path.insert(0, str(_ROOT))

from nirl_omega.infinity import ENGINE_META, validate_registries
from nirl_omega.institutes import INSTITUTES
from nirl_omega.ledger import Ledger


def build_dashboard(root: str | Path = ".") -> dict:
    root = Path(root)
    ledger_path = root / "evidence" / "ledger" / "ledger.jsonl"
    ledger = Ledger(ledger_path)
    recs = ledger.records()
    verification = ledger.verify() if ledger_path.is_file() else {
        "valid": False, "errors": ["ledger file not found"]}
    registries = validate_registries()
    rows = "".join(f"<tr><td>{html.escape(i['id'])}</td><td>{html.escape(i['name'])}</td>"
                   f"<td>{html.escape(i['execution_capability'])}</td></tr>"
                   for i in INSTITUTES)
    page = f"""<!doctype html><title>NIRL Omega Dashboard</title>
<h1>NIRL Ω Core Dashboard</h1>
<p>System status: operational (static render). Institutes: {len(INSTITUTES)}.
Engines: {len(ENGINE_META)}. Layers: {registries['layers']}.
Logical institutes: {registries['institutes']} ({registries['institutes_tested']} tested / {registries['institutes_proposed']} proposed).
Evidence records: {len(recs)}. Ledger valid: {verification['valid']}.
Ledger head: {ledger.head_hash()[:16]}…</p>
<table><tr><th>Institute</th><th>Name</th><th>Capability</th></tr>{rows}</table>
<p>Benchmark results, agent activity, security alerts and resource consumption
are served by the API (/api/v1/*); this static page shows registry/ledger data only.</p>"""
    out = root / "frontend" / "dashboard" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    return {"institutes": len(INSTITUTES), "engines": len(ENGINE_META),
            "evidence_records": len(recs), "ledger_valid": bool(verification["valid"]),
            "ledger_head": ledger.head_hash(), "layers": registries["layers"],
            "institutes_60": registries["institutes"]}


if __name__ == "__main__":
    print(json.dumps(build_dashboard(".")))
