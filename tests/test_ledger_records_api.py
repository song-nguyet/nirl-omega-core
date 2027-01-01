"""Read-only ledger records API tests: filters, summary vs full, pagination,
validation and auth."""
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.ledger import Ledger, generate_seed

TOKEN = "ledger-records-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
REC = {"claim_id": "c", "status": "PASS", "evidence_level": "E1",
       "raw_result": {"v": 1}}


def _ledger(tmp_path):
    lp = tmp_path / "ledger.jsonl"
    led = Ledger(lp, signing_seed=generate_seed())
    led.append({**REC, "claim_id": "c1", "raw_result": {"v": 1}})
    led.append({**REC, "claim_id": "c2", "status": "FAIL",
                "raw_result": {"v": 2}})
    led.append({**REC, "claim_id": "c3", "evidence_level": "E2",
                "status": "INCONCLUSIVE", "raw_result": {"v": 3}})
    led.append({**REC, "claim_id": "c1", "raw_result": {"v": 4}})
    return lp, led


def test_ledger_records_filters_pagination_and_full(tmp_path):
    lp, led = _ledger(tmp_path)
    c = TestClient(create_app(token=TOKEN, ledger_path=str(lp)))
    r = c.get("/api/v1/ledger/records", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 4 and body["count"] == 4
    assert body["limit"] == 50 and body["offset"] == 0
    summary = body["records"][0]
    assert summary["claim_id"] == "c1"
    assert summary["status"] == "PASS"
    assert summary["record_hash"] == led.records()[0]["record_hash"]
    assert "raw_result" not in summary
    # pagination
    r = c.get("/api/v1/ledger/records", headers=AUTH,
              params={"limit": 2, "offset": 1})
    b = r.json()
    assert b["count"] == 2 and b["total"] == 4
    assert [x["claim_id"] for x in b["records"]] == ["c2", "c3"]
    # filters
    r = c.get("/api/v1/ledger/records", headers=AUTH,
              params={"status": "FAIL"})
    assert r.json()["total"] == 1
    assert r.json()["records"][0]["claim_id"] == "c2"
    r = c.get("/api/v1/ledger/records", headers=AUTH,
              params={"evidence_level": "E2"})
    assert r.json()["total"] == 1
    assert r.json()["records"][0]["claim_id"] == "c3"
    r = c.get("/api/v1/ledger/records", headers=AUTH,
              params={"claim_id": "c1"})
    assert r.json()["total"] == 2
    # full detail includes raw_result
    r = c.get("/api/v1/ledger/records", headers=AUTH,
              params={"claim_id": "c2", "full": True})
    assert r.json()["records"][0]["raw_result"] == {"v": 2}
    # invalid params
    assert c.get("/api/v1/ledger/records", headers=AUTH,
                 params={"status": "BOGUS"}).status_code == 422
    assert c.get("/api/v1/ledger/records", headers=AUTH,
                 params={"evidence_level": "E9"}).status_code == 422
    assert c.get("/api/v1/ledger/records", headers=AUTH,
                 params={"limit": 0}).status_code == 422
    assert c.get("/api/v1/ledger/records", headers=AUTH,
                 params={"offset": -1}).status_code == 422
    assert c.get("/api/v1/ledger/records", headers=AUTH,
                 params={"limit": 9999}).json()["limit"] == 200
    assert c.get("/api/v1/ledger/records").status_code == 401
    # missing ledger -> 404
    c2 = TestClient(create_app(token=TOKEN,
                               ledger_path=str(tmp_path / "missing.jsonl")))
    assert c2.get("/api/v1/ledger/records", headers=AUTH).status_code == 404
