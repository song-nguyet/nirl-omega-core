"""Hashed token table loaded from a 0600 JSON file (fail-closed)."""
import json
import os

import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.security import hash_token

RESEARCHER = "hashes-file-researcher"
REVIEWER = "hashes-file-reviewer"


def _write_hashes(path, mode=0o600):
    path.write_text(json.dumps({
        hash_token(RESEARCHER): "researcher",
        "sha256:" + hash_token(REVIEWER): "reviewer",
    }))
    os.chmod(path, mode)
    return path


def test_hashes_file_loads_token_table(tmp_path, monkeypatch):
    path = _write_hashes(tmp_path / "hashes.json")
    monkeypatch.delenv("NIRL_API_TOKEN_HASHES", raising=False)
    monkeypatch.setenv("NIRL_API_TOKEN_HASHES_FILE", str(path))
    c = TestClient(create_app())
    assert c.post("/api/v1/projects", headers={
        "Authorization": f"Bearer {RESEARCHER}"},
        json={"name": "p"}).status_code == 201
    assert c.get("/api/v1/audit", headers={
        "Authorization": f"Bearer {REVIEWER}"}).status_code == 200
    # header escalation still ignored in token-role mode
    assert c.get("/api/v1/audit", headers={
        "Authorization": f"Bearer {RESEARCHER}",
        "X-NIRL-Role": "admin"}).status_code == 403
    assert c.get("/api/v1/health").json()["auth_mode"] == "token_roles"


def test_hashes_env_takes_precedence_over_file(tmp_path, monkeypatch):
    path = _write_hashes(tmp_path / "hashes.json")
    monkeypatch.setenv("NIRL_API_TOKEN_HASHES_FILE", str(path))
    monkeypatch.setenv("NIRL_API_TOKEN_HASHES", json.dumps({
        hash_token("env-only-token"): "researcher"}))
    c = TestClient(create_app())
    assert c.get("/api/v1/projects", headers={
        "Authorization": "Bearer env-only-token"}).status_code == 200
    assert c.get("/api/v1/projects", headers={
        "Authorization": f"Bearer {REVIEWER}"}).status_code == 401


def test_hashes_file_fails_closed(tmp_path, monkeypatch):
    monkeypatch.delenv("NIRL_API_TOKEN_HASHES", raising=False)
    loose = _write_hashes(tmp_path / "loose.json", mode=0o644)
    monkeypatch.setenv("NIRL_API_TOKEN_HASHES_FILE", str(loose))
    if os.name == "posix":
        with pytest.raises(ValueError):
            create_app()
    monkeypatch.setenv("NIRL_API_TOKEN_HASHES_FILE",
                       str(tmp_path / "missing.json"))
    with pytest.raises(ValueError):
        create_app()
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    os.chmod(bad, 0o600)
    monkeypatch.setenv("NIRL_API_TOKEN_HASHES_FILE", str(bad))
    with pytest.raises(ValueError):
        create_app()
    # invalid hash/role inside valid JSON fails closed
    bad2 = tmp_path / "bad2.json"
    bad2.write_text(json.dumps({"nothex": "viewer"}))
    os.chmod(bad2, 0o600)
    monkeypatch.setenv("NIRL_API_TOKEN_HASHES_FILE", str(bad2))
    with pytest.raises(ValueError):
        create_app()
