"""Persistent hash-chained API audit log tests: reload/continue chain,
tamper fail-closed, audit query API RBAC, CLI verify."""
import json

import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.security import AuditLog

TOKEN = "audit-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
REVIEWER = {**AUTH, "X-NIRL-Role": "reviewer"}


def test_audit_log_persists_and_continues_chain(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path=path)
    log.record("alice", "POST /x", "ok")
    log.record("bob", "GET /y", "ok")
    assert log.verify_chain()["valid"] is True
    # reload from disk: same events and chain continues
    log2 = AuditLog(path=path)
    assert [e["action"] for e in log2.events()] == ["POST /x", "GET /y"]
    assert log2.verify_chain()["valid"] is True
    log2.record("carol", "DELETE /z", "ok")
    log3 = AuditLog(path=path)
    assert len(log3.events()) == 3
    assert log3.verify_chain()["valid"] is True
    # tampering with a line makes reload fail closed
    lines = path.read_text().splitlines()
    ev = json.loads(lines[1])
    ev["action"] = "tampered"
    lines[1] = json.dumps(ev)
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError):
        AuditLog(path=path)
    # malformed JSON also fails closed
    bad = tmp_path / "bad.jsonl"
    bad.write_text("{not json}\n")
    with pytest.raises(ValueError):
        AuditLog(path=bad)


def test_api_audit_persist_across_restart_and_query_rbac(tmp_path):
    path = tmp_path / "api-audit.jsonl"
    c = TestClient(create_app(token=TOKEN, audit_log_path=str(path)))
    assert c.get("/api/v1/projects", headers=AUTH).status_code == 200
    assert c.get("/api/v1/health").status_code == 200  # health not audited
    assert path.is_file()
    # new app process with same audit file continues the chain
    c2 = TestClient(create_app(token=TOKEN, audit_log_path=str(path)))
    assert c2.get("/api/v1/system/status", headers=AUTH).status_code == 200
    r = c2.get("/api/v1/audit", headers=REVIEWER)
    assert r.status_code == 200
    body = r.json()
    assert body["chain"]["valid"] is True
    assert body["count"] >= 2
    actions = [e["action"] for e in body["events"]]
    assert "GET /api/v1/projects" in actions
    assert "GET /api/v1/system/status" in actions
    assert all("GET /api/v1/health" != a for a in actions)
    # viewer cannot read audit log, unauth gets 401
    assert c2.get("/api/v1/audit", headers=AUTH).status_code == 403
    assert c2.get("/api/v1/audit").status_code == 401
    # limit parameter
    r = c2.get("/api/v1/audit", headers=REVIEWER, params={"limit": 1})
    assert r.status_code == 200 and len(r.json()["events"]) == 1
    # tampered audit file fails app startup closed
    lines = path.read_text().splitlines()
    ev = json.loads(lines[0])
    ev["actor"] = "mallory"
    lines[0] = json.dumps(ev)
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError):
        create_app(token=TOKEN, audit_log_path=str(path))


def test_cli_audit_verify(tmp_path, capsys):
    from nirl_omega.cli import main
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path=path)
    log.record("alice", "POST /x", "ok")
    assert main(["audit-verify", "--log", str(path)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["valid"] is True and out["events"] == 1
    lines = path.read_text().splitlines()
    ev = json.loads(lines[0])
    ev["outcome"] = "tampered"
    lines[0] = json.dumps(ev)
    path.write_text("\n".join(lines) + "\n")
    assert main(["audit-verify", "--log", str(path)]) == 1
    assert main(["audit-verify", "--log", str(tmp_path / "missing.jsonl")]) == 1
