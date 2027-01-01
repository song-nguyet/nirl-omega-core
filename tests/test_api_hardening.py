"""API hardening tests: security headers, request IDs in audit log, and
enforced max_request_bytes (413) with fail-closed config validation."""
import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app

TOKEN = "hardening-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}
REVIEWER = {**AUTH, "X-NIRL-Role": "reviewer"}

HEADERS = ("X-Content-Type-Options", "Referrer-Policy", "Cache-Control",
           "X-Frame-Options", "X-Request-ID")


def _assert_security_headers(r):
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("Referrer-Policy") == "no-referrer"
    assert r.headers.get("Cache-Control") == "no-store"
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("X-Request-ID")


def test_security_headers_and_request_ids():
    c = TestClient(create_app(token=TOKEN))
    r1 = c.get("/api/v1/health")
    r2 = c.get("/api/v1/health")
    _assert_security_headers(r1)
    _assert_security_headers(r2)
    assert r1.headers["X-Request-ID"] != r2.headers["X-Request-ID"]
    r = c.get("/api/v1/projects", headers=AUTH)
    _assert_security_headers(r)
    # request id is recorded in the audit event detail
    req_id = r.headers["X-Request-ID"]
    aud = c.get("/api/v1/audit", headers=REVIEWER).json()
    event = [e for e in aud["events"]
             if e["action"] == "GET /api/v1/projects"][-1]
    assert event["detail"]["request_id"] == req_id


def test_max_request_bytes_rejects_large_body_with_413():
    c = TestClient(create_app(token=TOKEN, max_request_bytes=200))
    big = {"name": "x" * 500}
    r = c.post("/api/v1/projects", headers=RESEARCHER, json=big)
    assert r.status_code == 413
    _assert_security_headers(r)
    # small body still works
    r = c.post("/api/v1/projects", headers=RESEARCHER, json={"name": "ok"})
    assert r.status_code == 201
    # rejected oversized request is audited
    aud = c.get("/api/v1/audit", headers=REVIEWER).json()
    actions = [(e["action"], e["outcome"]) for e in aud["events"]]
    assert ("request_too_large", "rejected") in actions
    with pytest.raises(ValueError):
        create_app(token=TOKEN, max_request_bytes=0)
    with pytest.raises(TypeError):
        create_app(token=TOKEN, max_request_bytes="big")


def test_default_limit_enforced_without_sending_huge_payload():
    # default is 1 MiB; a declared Content-Length above it is refused early
    c = TestClient(create_app(token=TOKEN))
    r = c.post("/api/v1/projects", headers={
        **RESEARCHER, "Content-Length": str(2 * 1024 * 1024)},
        content=b"{}")
    assert r.status_code == 413
    _assert_security_headers(r)


def test_429_response_has_security_headers():
    c = TestClient(create_app(token=TOKEN, rate_limit=2,
                              rate_window_seconds=60))
    codes = [c.get("/api/v1/projects", headers=AUTH).status_code
             for _ in range(4)]
    assert 429 in codes
    r = c.get("/api/v1/projects", headers=AUTH)
    assert r.status_code == 429
    _assert_security_headers(r)
