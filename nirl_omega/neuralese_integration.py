"""NIRL Omega: read-only integration targets for the 14 neuralese repos.

Each target records the real HEAD commit SHA fetched from the public GitHub
API (api.github.com/repos/song-nguyet/<repo>, no token) plus repo metadata,
and a snapshot hash over SHA+metadata. Claims are kept strictly separate
from verified results: `claims` stays empty and `verified_results` stays
NOT_RUN until a check has actually been run — nothing is asserted here.

Write operations are refused unless the caller passes an explicit
`explicit_permission=True` flag (and even then this module performs no
network write; it only returns an authorisation record for the caller).
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request

OWNER = "song-nguyet"
API = "https://api.github.com"
UA = {"User-Agent": "NIRL-Omega-research/4.0 (independent research lab)",
      "Accept": "application/vnd.github+json"}

NEURALESE_REPOS = (
    "holoneuralese", "neuralese-sdk", "jko-neuralese", "neuralese-stego-sspj",
    "neuralese-pocket-lab", "sheaf-neuralese", "koopman-neuralese",
    "axiom-latentshark", "universal-cognitive-bus", "quantum-fisher-neuralese",
    "yang-mills-rg-neuralese", "ads-cft-neuralese", "category-topos-neuralese",
    "jepa-neuralese",
)
assert len(NEURALESE_REPOS) == 14


class WriteRefused(PermissionError):
    pass


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _get_json(url: str, timeout: float):
    if not url.startswith("https://api.github.com/"):
        raise ValueError("only api.github.com https URLs allowed")
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - scheme/host guard above
        return resp.status, json.loads(resp.read().decode("utf-8", "replace"))


def snapshot_hash(sha: str | None, metadata: dict) -> str:
    canonical = json.dumps({"sha": sha, "metadata": metadata},
                           sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def fetch_target(repo: str, timeout: float = 15.0) -> dict:
    """Fetch one repo's real HEAD SHA + metadata from the public GitHub API.

    Unauthenticated GitHub API is rate-limited (60 req/h/IP); a 403/429 or
    any network failure yields status NOT_RUN with the reason — no SHA is
    ever guessed or reused from memory."""
    if repo not in NEURALESE_REPOS:
        raise KeyError(f"{repo!r} is not one of the 14 neuralese targets")
    base = {"repo": repo, "owner": OWNER, "read_only": True,
            "claims": [],                      # nothing claimed, not yet checked
            "verified_results": {"status": "NOT_RUN",
                                 "reason": "no verification run performed by "
                                           "this integration module"},
            "fetched_at": _now(), "commit_sha": None, "snapshot_sha256": None}
    try:
        _, meta = _get_json(f"{API}/repos/{OWNER}/{repo}", timeout)
        branch = meta.get("default_branch") or "main"
        _, commit = _get_json(f"{API}/repos/{OWNER}/{repo}/commits/{branch}",
                              timeout)
    except urllib.error.HTTPError as e:
        reason = (f"HTTP {e.code} from GitHub API"
                  + (" (unauthenticated rate limit)" if e.code in (403, 429) else "")
                  + "; SHA not fabricated")
        return {**base, "status": "NOT_RUN", "http_status": e.code,
                "reason": reason}
    except Exception as e:  # noqa: BLE001
        return {**base, "status": "NOT_RUN",
                "reason": f"{type(e).__name__}: {e}"}

    metadata = {"default_branch": branch, "pushed_at": meta.get("pushed_at"),
                "size_kb": meta.get("size"), "language": meta.get("language"),
                "license": (meta.get("license") or {}).get("spdx_id"),
                "archived": meta.get("archived"), "private": meta.get("private")}
    sha = commit.get("sha")
    return {**base, "status": "PASS" if sha else "NOT_RUN",
            "reason": None if sha else "GitHub API returned no commit SHA",
            "commit_sha": sha, "metadata": metadata,
            "snapshot_sha256": snapshot_hash(sha, metadata) if sha else None}


def fetch_all(timeout: float = 15.0) -> dict:
    targets = {repo: fetch_target(repo, timeout=timeout)
               for repo in NEURALESE_REPOS}
    return {"owner": OWNER, "count": len(targets), "targets": targets,
            "pass": [r for r, t in targets.items() if t["status"] == "PASS"],
            "not_run": [r for r, t in targets.items() if t["status"] != "PASS"],
            "fetched_at": _now()}


def request_write(repo: str, operation: str,
                  explicit_permission: bool = False) -> dict:
    """Gate for any write to a neuralese repo. Refused by default.

    Even with explicit permission this module performs NO network write;
    it returns an authorisation record the caller must act on separately,
    so a write can never happen as a side effect of reading targets."""
    if repo not in NEURALESE_REPOS:
        raise KeyError(f"{repo!r} is not one of the 14 neuralese targets")
    if not explicit_permission:
        raise WriteRefused(
            f"write {operation!r} to {OWNER}/{repo} refused: targets are "
            "read-only; pass explicit_permission=True only with the owner's "
            "explicit approval")
    return {"status": "AUTHORISED_NOT_EXECUTED", "repo": repo,
            "operation": operation, "executed": False, "ts": _now(),
            "note": "authorisation recorded; no network write performed here"}
