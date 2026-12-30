"""Render a static dashboard from real institutes/ledger data."""
import html
import json
from pathlib import Path

from nirl_omega.institutes import INSTITUTES
from nirl_omega.ledger import Ledger

ledger = Ledger("evidence/ledger/ledger.jsonl")
recs = ledger.records()
rows = "".join(f"<tr><td>{html.escape(i['id'])}</td><td>{html.escape(i['name'])}</td>"
               f"<td>{html.escape(i['execution_capability'])}</td></tr>" for i in INSTITUTES)
page = f"""<!doctype html><title>NIRL Omega Dashboard</title>
<h1>NIRL Ω Core Dashboard</h1>
<p>System status: operational (static render). Institutes: {len(INSTITUTES)}.
Evidence records: {len(recs)}. Ledger head: {ledger.head_hash()[:16]}…</p>
<table><tr><th>Institute</th><th>Name</th><th>Capability</th></tr>{rows}</table>
<p>Benchmark results, agent activity, security alerts and resource consumption
are served by the API (/api/v1/*); this static page shows registry data only.</p>"""
out = Path("frontend/dashboard/index.html")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(page)
print(json.dumps({"institutes": len(INSTITUTES), "evidence_records": len(recs)}))
