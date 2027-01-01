"""Report v2 tests: protocols, audit chain, ingestion and review-case
sections integrated into the audit report + Markdown + API."""
import json

from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.ingestion import IngestionStore
from nirl_omega.ledger import Ledger, generate_seed
from nirl_omega.report import build_report, render_markdown
from nirl_omega.security import AuditLog

TOKEN = "report-v2-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}
REC = {"connector": "noaa", "status": "PASS", "source": "test",
       "license": "public domain", "payload_sha256": "b" * 64}


def _setup(tmp_path):
    db = str(tmp_path / "runtime.db")
    audit_path = tmp_path / "audit.jsonl"
    lp = tmp_path / "ledger.jsonl"
    IngestionStore(db_path=db).store_record(REC)
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db,
                              ledger_path=str(lp), audit_log_path=str(audit_path)))
    r = c.post("/api/v1/review-cases", headers=RESEARCHER, json={
        "claim_id": "claim-1", "title": "Report v2 claim",
        "author": "alice", "author_affiliation": "Lab A"})
    assert r.status_code == 201
    cid = r.json()["case_id"]
    r = c.post(f"/api/v1/review-cases/{cid}/evidence", headers=RESEARCHER,
               json={"kind": "claim_statement", "reference": "ref:1"})
    assert r.status_code == 200
    r = c.post("/api/v1/infinity/kalman", headers=RESEARCHER, json={
        "name": "kf", "states": ["x"], "mean": [0.0],
        "covariance": [[1.0]], "provenance": "p"})
    assert r.status_code == 201
    led = Ledger(lp, signing_seed=generate_seed())
    led.append({"claim_id": "c", "status": "PASS", "evidence_level": "E1",
                "raw_result": {"v": 1}})
    return db, audit_path, lp, cid


def test_report_v2_includes_protocols_audit_ingestion_review(tmp_path):
    db, audit_path, lp, _cid = _setup(tmp_path)
    rep = build_report(ledger_path=lp, db_path=db, audit_log_path=audit_path)
    assert rep["protocols"]["valid"] is True
    assert rep["protocols"]["count"] == 60
    assert rep["protocols"]["tested"] == 17
    assert rep["protocols"]["proposed"] == 43
    assert rep["audit"]["present"] is True
    assert rep["audit"]["verify"]["valid"] is True
    assert rep["audit"]["verify"]["events"] >= 1
    rt = rep["runtime"]
    assert rt["ingestion"]["entries"] == 1 and rt["ingestion"]["valid"] is True
    assert rt["review_cases"] == 1 and rt["review_cases_valid"] == 1
    assert rt["review_levels"] == {"None": 1}
    assert rt["kalman_filters"] == 1 and rt["kalman_filters_valid"] == 1

    md = render_markdown(rep)
    assert "## Protocols" in md and "Protocols valid: True" in md
    assert "## Audit Log" in md and "Audit log valid: True" in md
    assert "Ingestion entries: 1" in md
    assert "Review cases: 1 (valid: 1)" in md
    assert "Kalman filters: 1 (valid: 1)" in md

    # API /report includes audit (file-backed) and protocols/runtime
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db,
                              ledger_path=str(lp), audit_log_path=str(audit_path)))
    r = c.get("/api/v1/report", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["protocols"]["valid"] is True
    assert body["audit"]["present"] is True
    assert body["audit"]["verify"]["valid"] is True
    assert body["runtime"]["review_cases"] == 1


def test_report_v2_flags_tampered_audit_and_absent_sections(tmp_path):
    # absent audit path -> present False, markdown line explicit
    lp = tmp_path / "ledger.jsonl"
    Ledger(lp, signing_seed=generate_seed()).append(
        {"claim_id": "c", "status": "PASS", "evidence_level": "E1",
         "raw_result": {"v": 1}})
    rep = build_report(ledger_path=lp, audit_log_path=None)
    assert rep["audit"]["present"] is False
    assert rep["runtime"]["present"] is False
    md = render_markdown(rep)
    assert "Audit log: not provided" in md
    assert "Runtime state not provided" in md
    # tampered audit log is flagged, not hidden
    ap = tmp_path / "tampered.jsonl"
    log = AuditLog(path=ap)
    log.record("alice", "POST /x", "ok")
    lines = ap.read_text().splitlines()
    ev = json.loads(lines[0])
    ev["outcome"] = "tampered"
    lines[0] = json.dumps(ev)
    ap.write_text("\n".join(lines) + "\n")
    rep2 = build_report(ledger_path=lp, audit_log_path=ap)
    assert rep2["audit"]["present"] is True
    assert rep2["audit"]["verify"]["valid"] is False
    assert rep2["audit"]["verify"]["errors"]
    assert "Audit log valid: False" in render_markdown(rep2)
    # missing audit file -> present False
    rep3 = build_report(ledger_path=lp,
                        audit_log_path=tmp_path / "missing-audit.jsonl")
    assert rep3["audit"]["present"] is False
