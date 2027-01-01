"""Token-from-file support tests: 0600 file, env precedence, fail-closed on
missing/empty/overly-open/directory paths."""
import os

import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app


def _write_token(path, token="file-secret-token", mode=0o600):
    path.write_text(token + "\n")
    os.chmod(path, mode)
    return path


def test_token_file_is_read_when_env_token_absent(tmp_path, monkeypatch):
    token_file = _write_token(tmp_path / "token")
    monkeypatch.delenv("NIRL_API_TOKEN", raising=False)
    monkeypatch.setenv("NIRL_API_TOKEN_FILE", str(token_file))
    c = TestClient(create_app())
    assert c.get("/api/v1/health").json()["auth_configured"] is True
    assert c.get("/api/v1/projects", headers={
        "Authorization": "Bearer file-secret-token"}).status_code == 200
    assert c.get("/api/v1/projects", headers={
        "Authorization": "Bearer wrong"}).status_code == 401


def test_env_token_takes_precedence_over_token_file(tmp_path, monkeypatch):
    token_file = _write_token(tmp_path / "token")
    monkeypatch.setenv("NIRL_API_TOKEN_FILE", str(token_file))
    monkeypatch.setenv("NIRL_API_TOKEN", "env-secret-token")
    c = TestClient(create_app())
    assert c.get("/api/v1/projects", headers={
        "Authorization": "Bearer env-secret-token"}).status_code == 200
    assert c.get("/api/v1/projects", headers={
        "Authorization": "Bearer file-secret-token"}).status_code == 401


def test_token_file_fails_closed_on_bad_files(tmp_path, monkeypatch):
    monkeypatch.delenv("NIRL_API_TOKEN", raising=False)
    # overly open permissions
    loose = _write_token(tmp_path / "loose", mode=0o644)
    monkeypatch.setenv("NIRL_API_TOKEN_FILE", str(loose))
    if os.name == "posix":
        with pytest.raises(ValueError):
            create_app()
    # missing file
    monkeypatch.setenv("NIRL_API_TOKEN_FILE", str(tmp_path / "missing"))
    with pytest.raises(ValueError):
        create_app()
    # empty file
    empty = tmp_path / "empty"
    empty.write_text("\n")
    os.chmod(empty, 0o600)
    monkeypatch.setenv("NIRL_API_TOKEN_FILE", str(empty))
    with pytest.raises(ValueError):
        create_app()
    # whitespace inside token rejected
    bad = _write_token(tmp_path / "multi", token="a b")
    monkeypatch.setenv("NIRL_API_TOKEN_FILE", str(bad))
    with pytest.raises(ValueError):
        create_app()
    # directory rejected
    monkeypatch.setenv("NIRL_API_TOKEN_FILE", str(tmp_path))
    with pytest.raises(ValueError):
        create_app()
