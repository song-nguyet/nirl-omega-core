"""Token-role auth tests: server-side role binding from bearer token (header
role ignored), hashed token env table, fail-closed config, legacy mode kept."""
import json

import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.security import hash_token

RESEARCHER_TOKEN = "tok-researcher-secret"
REVIEWER_TOKEN = "tok-reviewer-secret"
ADMIN_TOKEN = "tok-admin-secret"


def _app():
    return create_app(token_roles={
        RESEARCHER_TOKEN: "researcher",
        REVIEWER_TOKEN: "reviewer",
        ADMIN_TOKEN: "admin",
    })


def test_token_roles_bind_server_side_and_ignore_header():
    c = TestClient(_app())
    # researcher token can create a project
    r = c.post("/api/v1/projects", headers={
        "Authorization": f"Bearer {RESEARCHER_TOKEN}"},
        json={"name": "p1"})
    assert r.status_code == 201
    # researcher token cannot escalate by sending admin header
    r = c.get("/api/v1/audit", headers={
        "Authorization": f"Bearer {RESEARCHER_TOKEN}",
        "X-NIRL-Role": "admin"})
    assert r.status_code == 403
    # reviewer token reads audit without any role header
    r = c.get("/api/v1/audit", headers={
        "Authorization": f"Bearer {REVIEWER_TOKEN}"})
    assert r.status_code == 200 and r.json()["chain"]["valid"] is True
    # admin token also reads audit
    assert c.get("/api/v1/audit", headers={
        "Authorization": f"Bearer {ADMIN_TOKEN}"}).status_code == 200
    # health reports auth_mode
    h = c.get("/api/v1/health").json()
    assert h["auth_mode"] == "token_roles" and h["auth_configured"] is True


def test_token_roles_reject_missing_and_unknown_tokens():
    c = TestClient(_app())
    assert c.get("/api/v1/projects").status_code == 401
    assert c.get("/api/v1/projects", headers={
        "Authorization": "Bearer wrong-token"}).status_code == 401
    # legacy env token is not accepted once token_roles is configured
    c2 = TestClient(create_app(token=RESEARCHER_TOKEN, token_roles={
        RESEARCHER_TOKEN: "researcher"}))
    assert c2.get("/api/v1/projects", headers={
        "Authorization": f"Bearer {RESEARCHER_TOKEN}"}).status_code == 200
    assert c2.get("/api/v1/audit", headers={
        "Authorization": f"Bearer {RESEARCHER_TOKEN}",
        "X-NIRL-Role": "admin"}).status_code == 403


def test_env_hashed_token_table_and_invalid_config_fails_closed(monkeypatch):
    env_val = json.dumps({
        hash_token(RESEARCHER_TOKEN): "researcher",
        "sha256:" + hash_token(REVIEWER_TOKEN): "reviewer",
    })
    monkeypatch.setenv("NIRL_API_TOKEN_HASHES", env_val)
    c = TestClient(create_app())
    r = c.get("/api/v1/audit", headers={
        "Authorization": f"Bearer {REVIEWER_TOKEN}"})
    assert r.status_code == 200
    assert c.post("/api/v1/projects", headers={
        "Authorization": f"Bearer {RESEARCHER_TOKEN}"},
        json={"name": "p"}).status_code == 201
    with pytest.raises(ValueError):
        create_app(token_roles={RESEARCHER_TOKEN: "superuser"})
    with pytest.raises(ValueError):
        create_app(token_roles={})
    monkeypatch.setenv("NIRL_API_TOKEN_HASHES", "{bad json")
    with pytest.raises(ValueError):
        create_app()
    monkeypatch.setenv("NIRL_API_TOKEN_HASHES", json.dumps({"nothex": "viewer"}))
    with pytest.raises(ValueError):
        create_app()


def test_legacy_single_token_header_role_still_works():
    c = TestClient(create_app(token="legacy-token"))
    headers = {"Authorization": "Bearer legacy-token"}
    assert c.get("/api/v1/projects", headers=headers).status_code == 200
    assert c.post("/api/v1/projects", headers={
        **headers, "X-NIRL-Role": "researcher"},
        json={"name": "legacy project"}).status_code == 201
    assert c.get("/api/v1/health").json()["auth_mode"] == "single_token"
