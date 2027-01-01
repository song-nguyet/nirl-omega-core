"""Audit log filters API tests: actor/action/outcome filters before pagination."""
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.security import AuditLog

TOKEN = "audit-filter-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
REVIEWER = {**AUTH, "X-NIRL-Role": "reviewer"}


def test_audit_filters(tmp_path):
    ap = tmp_path / "audit.jsonl"
    log = AuditLog(path=ap)
    log.record("alice", "a1", "ok")
    log.record("bob", "a2", "ok")
    log.record("alice", "a3", outcome="rejected")
    log.record("bob", "a1", "ok")
    c = TestClient(create_app(token=TOKEN, audit_log_path=str(ap)))
    body = c.get("/api/v1/audit", headers=REVIEWER,
                 params={"actor": "alice"}).json()
    assert body["total"] == 2
    assert [e["action"] for e in body["events"]] == ["a1", "a3"]
    assert body["filters"]["actor"] == "alice"
    body = c.get("/api/v1/audit", headers=REVIEWER,
                 params={"outcome": "rejected"}).json()
    assert body["total"] == 1
    assert body["events"][0]["actor"] == "alice"
    body = c.get("/api/v1/audit", headers=REVIEWER,
                 params={"action": "a1"}).json()
    assert body["total"] == 2
    # filter + pagination
    body = c.get("/api/v1/audit", headers=REVIEWER,
                 params={"action": "a1", "limit": 1, "offset": 1}).json()
    assert body["count"] == 1 and body["total"] == 2
    assert body["events"][0]["actor"] == "alice"
    # combined filter with no match
    body = c.get("/api/v1/audit", headers=REVIEWER,
                 params={"actor": "bob", "outcome": "rejected"}).json()
    assert body["total"] == 0 and body["events"] == []
