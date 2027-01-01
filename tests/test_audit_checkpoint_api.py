"""Audit checkpoint API tests: POST /api/v1/audit/verify-checkpoint."""
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.ledger import generate_seed, public_key_of
from nirl_omega.security import AuditLog

TOKEN = "audit-cp-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
REVIEWER = {**AUTH, "X-NIRL-Role": "reviewer"}


def test_audit_verify_checkpoint_api(tmp_path):
    audit_path = tmp_path / "audit.jsonl"
    c = TestClient(create_app(token=TOKEN, audit_log_path=str(audit_path)))
    assert c.get("/api/v1/projects", headers=AUTH).status_code == 200
    seed = generate_seed()
    cp = c.app.state.audit.checkpoint(seed)
    pk_hex = public_key_of(seed).hex()
    r = c.post("/api/v1/audit/verify-checkpoint", headers=REVIEWER,
               json={"checkpoint": cp, "public_key_hex": pk_hex})
    assert r.status_code == 200
    body = r.json()
    assert body["valid"] is True and body["chain"]["valid"] is True
    assert body["checkpoint_events"] == cp["events"]
    # wrong key pin -> invalid
    other = public_key_of(generate_seed()).hex()
    r = c.post("/api/v1/audit/verify-checkpoint", headers=REVIEWER,
               json={"checkpoint": cp, "public_key_hex": other})
    assert r.status_code == 200 and r.json()["valid"] is False
    # viewer lacks view_audit; unauth 401; bad hex 422
    assert c.post("/api/v1/audit/verify-checkpoint", headers=AUTH,
                  json={"checkpoint": cp}).status_code == 403
    assert c.post("/api/v1/audit/verify-checkpoint",
                  json={"checkpoint": cp}).status_code == 401
    assert c.post("/api/v1/audit/verify-checkpoint", headers=REVIEWER,
                  json={"checkpoint": cp,
                        "public_key_hex": "zz"}).status_code == 422
    # checkpoint (validly signed) over MORE events than the live log ->
    # truncated/invalid
    longer = AuditLog(path=tmp_path / "longer.jsonl")
    for i in range(100):
        longer.record("a", f"a{i}", "ok")
    long_cp = longer.checkpoint(seed)
    r = c.post("/api/v1/audit/verify-checkpoint", headers=REVIEWER,
               json={"checkpoint": long_cp})
    assert r.status_code == 200 and r.json()["valid"] is False
    assert any("truncated" in e for e in r.json()["errors"])
