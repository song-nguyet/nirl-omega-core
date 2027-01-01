"""Rate-limit identity tests: valid bearer tokens get separate buckets per
token; invalid/anonymous requests fall back to IP bucket."""
from fastapi.testclient import TestClient

from nirl_omega.api import create_app

TOK_A = "rl-researcher-token"
TOK_B = "rl-reviewer-token"


def test_token_role_buckets_are_per_valid_token():
    c = TestClient(create_app(
        token_roles={TOK_A: "researcher", TOK_B: "reviewer"},
        rate_limit=2, rate_window_seconds=60))
    a = {"Authorization": f"Bearer {TOK_A}"}
    b = {"Authorization": f"Bearer {TOK_B}"}
    assert c.get("/api/v1/projects", headers=a).status_code == 200
    assert c.get("/api/v1/projects", headers=a).status_code == 200
    assert c.get("/api/v1/projects", headers=a).status_code == 429
    # reviewer token from the same IP has its own bucket
    assert c.get("/api/v1/audit", headers=b).status_code == 200
    assert c.get("/api/v1/audit", headers=b).status_code == 200
    assert c.get("/api/v1/audit", headers=b).status_code == 429


def test_invalid_tokens_share_ip_bucket_not_unique_token_buckets():
    c = TestClient(create_app(token_roles={TOK_A: "researcher"},
                              rate_limit=2, rate_window_seconds=60))
    # each unique invalid token must NOT create its own bucket
    assert c.get("/api/v1/projects", headers={
        "Authorization": "Bearer bad-one"}).status_code == 401
    assert c.get("/api/v1/projects", headers={
        "Authorization": "Bearer bad-two"}).status_code == 401
    # IP bucket exhausted -> 429 even with another invalid/valid token
    assert c.get("/api/v1/projects", headers={
        "Authorization": "Bearer bad-three"}).status_code == 429
    # a VALID token has its own bucket and is not blocked by invalid-token spam
    assert c.get("/api/v1/projects", headers={
        "Authorization": f"Bearer {TOK_A}"}).status_code == 200


def test_legacy_single_token_uses_token_bucket():
    token = "legacy-rl-token"
    c = TestClient(create_app(token=token, rate_limit=2,
                              rate_window_seconds=60))
    h = {"Authorization": f"Bearer {token}"}
    assert c.get("/api/v1/projects", headers=h).status_code == 200
    assert c.get("/api/v1/projects", headers=h).status_code == 200
    assert c.get("/api/v1/projects", headers=h).status_code == 429
    # unauthenticated requests are on the IP bucket (not yet exhausted)
    assert c.get("/api/v1/projects").status_code == 401
    assert c.get("/api/v1/projects").status_code == 401
    assert c.get("/api/v1/projects").status_code == 429
