"""Read API completeness: audit log pagination and single ledger record by
hash."""
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.ledger import Ledger, generate_seed
from nirl_omega.security import AuditLog

TOKEN = "read-api-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
REVIEWER = {**AUTH, "X-NIRL-Role": "reviewer"}


def test_audit_pagination_offset_total(tmp_path):
    ap = tmp_path / "audit.jsonl"
    log = AuditLog(path=ap)
    for i in range(5):
        log.record("alice", f"a{i}", "ok")
    c = TestClient(create_app(token=TOKEN, audit_log_path=str(ap)))
    # default returns all newest window in chronological order
    body = c.get("/api/v1/audit", headers=REVIEWER).json()
    assert body["total"] == 5 and body["count"] == 5
    # Each /audit request itself is audited after responding, so totals grow
    # by one between calls; check windows accordingly.
    body = c.get("/api/v1/audit", headers=REVIEWER,
                 params={"limit": 2}).json()
    assert body["count"] == 2 and body["total"] == 6
    assert [e["action"] for e in body["events"]] == ["a4",
                                                     "GET /api/v1/audit"]
    # offset walks backwards from newest in stable chunks
    body = c.get("/api/v1/audit", headers=REVIEWER,
                 params={"limit": 2, "offset": 2}).json()
    assert body["count"] == 2 and body["total"] == 7
    assert [e["action"] for e in body["events"]] == ["a3", "a4"]
    body = c.get("/api/v1/audit", headers=REVIEWER,
                 params={"limit": 2, "offset": 4}).json()
    assert body["count"] == 2 and body["total"] == 8
    assert [e["action"] for e in body["events"]] == ["a2", "a3"]
    body = c.get("/api/v1/audit", headers=REVIEWER,
                 params={"limit": 2, "offset": 100}).json()
    assert body["events"] == [] and body["total"] >= 9
    assert c.get("/api/v1/audit", headers=REVIEWER,
                 params={"limit": 0}).status_code == 422
    assert c.get("/api/v1/audit", headers=REVIEWER,
                 params={"offset": -1}).status_code == 422
    assert c.get("/api/v1/audit", headers=REVIEWER,
                 params={"limit": 9999}).json()["limit"] == 200


def test_ledger_record_by_hash(tmp_path):
    lp = tmp_path / "ledger.jsonl"
    led = Ledger(lp, signing_seed=generate_seed())
    r1 = led.append({"claim_id": "c1", "status": "PASS",
                     "evidence_level": "E1", "raw_result": {"v": 1}})
    led.append({"claim_id": "c2", "status": "FAIL",
                "evidence_level": "E2", "raw_result": {"v": 2}})
    c = TestClient(create_app(token=TOKEN, ledger_path=str(lp)))
    r = c.get(f"/api/v1/ledger/records/{r1['record_hash']}", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["claim_id"] == "c1"
    assert body["raw_result"] == {"v": 1}
    assert body["record_hash"] == r1["record_hash"]
    assert r.json()["signing_mode"] == "strict-signed"
    assert c.get("/api/v1/ledger/records/" + "0" * 64,
                 headers=AUTH).status_code == 404
    assert c.get("/api/v1/ledger/records/not-a-hash",
                 headers=AUTH).status_code == 422
    assert c.get(f"/api/v1/ledger/records/{r1['record_hash']}").status_code == 401
    c2 = TestClient(create_app(token=TOKEN,
                               ledger_path=str(tmp_path / "missing.jsonl")))
    assert c2.get(f"/api/v1/ledger/records/{r1['record_hash']}",
                  headers=AUTH).status_code == 404
