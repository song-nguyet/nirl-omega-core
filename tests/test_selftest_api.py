"""Selftest API endpoint tests: GET /api/v1/system/selftest."""
import json

from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.durable import DurableStore
from nirl_omega.ledger import Ledger, generate_seed
from nirl_omega.security import AuditLog

TOKEN = "selftest-api-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _checks(body):
    return {c["name"]: c for c in body["checks"]}


def test_selftest_api_with_artifacts_and_not_run(tmp_path):
    lp = tmp_path / "ledger.jsonl"
    Ledger(lp, signing_seed=generate_seed()).append(
        {"claim_id": "c", "status": "PASS", "evidence_level": "E1",
         "raw_result": {"v": 1}})
    db = tmp_path / "runtime.db"
    s = DurableStore(db)
    s.upsert_node("n1", "claim", "x", "p")
    s.close()
    ap = tmp_path / "audit.jsonl"
    AuditLog(path=ap).record("alice", "a", "ok")
    c = TestClient(create_app(token=TOKEN, ledger_path=str(lp),
                              fabric_db_path=str(db),
                              audit_log_path=str(ap)))
    r = c.get("/api/v1/system/selftest", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "PASS"
    checks = _checks(body)
    assert checks["ledger"]["status"] == "PASS"
    assert checks["runtime"]["status"] == "PASS"
    assert checks["audit"]["status"] == "PASS"
    assert c.get("/api/v1/system/selftest").status_code == 401

    # without artifacts -> NOT_RUN for optionals, still PASS
    c2 = TestClient(create_app(token=TOKEN,
                               ledger_path=str(tmp_path / "none.jsonl")))
    body2 = c2.get("/api/v1/system/selftest", headers=AUTH).json()
    assert body2["status"] == "PASS"
    checks2 = _checks(body2)
    assert checks2["ledger"]["status"] == "NOT_RUN"
    assert checks2["runtime"]["status"] == "NOT_RUN"
    assert checks2["audit"]["status"] == "NOT_RUN"

    # tampered ledger -> FAIL result (HTTP 200 with status FAIL) and audit
    # log has at least one event; unauth still 401
    rec = json.loads(lp.read_text().splitlines()[0])
    rec["raw_result"] = {"v": 99}
    lp.write_text(json.dumps(rec) + "\n")
    c3 = TestClient(create_app(token=TOKEN, ledger_path=str(lp)))
    body3 = c3.get("/api/v1/system/selftest", headers=AUTH).json()
    assert body3["status"] == "FAIL"
    assert _checks(body3)["ledger"]["status"] == "FAIL"
