"""NIRL Omega HTTP API (FastAPI, OpenAPI auto-generated at /openapi.json).

Auth contract (explicit):
- Bearer token comes from env NIRL_API_TOKEN (or create_app(token=...)).
- If NO token is configured, ONLY GET /api/v1/health is public; every other
  endpoint returns 401. There is no silent open mode.
- RBAC: role from X-NIRL-Role header (viewer|researcher|reviewer|admin,
  default viewer); writes require the matching permission (security.py).
- Rate limiting: simple in-memory sliding window per client IP
  (single-process only; distributed limiting is NOT_RUN).
- Data: institutes are the real registry (nirl_omega.institutes);
  projects/hypotheses/experiments/evidence/reviews are CRUD on SQLite
  (nirl_omega.database). agents/datasets/models have no runtime registry
  yet and honestly return empty + NOT_RUN instead of fabricated entries.
- Errors are generic JSON; stack traces/internals are never leaked.
"""
from __future__ import annotations

import os
import secrets
import time
from collections import defaultdict, deque

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import __version__
from .benchmarks import _BENCHMARKS, run_benchmarks
from .database import Database, storage_adapters
from .institutes import INSTITUTES, get_institute, validate_institutes
from .security import RESOURCE_LIMITS, SECURE_DEFAULTS, AuditLog, check_permission

API_PREFIX = "/api/v1"


class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    institute_id: str | None = Field(default=None, max_length=100)
    description: str = Field(default="", max_length=2000)


class HypothesisIn(BaseModel):
    statement: str = Field(min_length=1, max_length=2000)
    falsification_condition: str = Field(min_length=1, max_length=2000)
    project_id: str | None = None
    proposer: str = Field(default="", max_length=200)


class ExperimentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    hypothesis_id: str | None = None
    random_seed: int | None = None


class EvidenceIn(BaseModel):
    evidence_level: str = Field(pattern=r"^E[0-4]$")
    status: str = Field(pattern=r"^(PASS|FAIL|INCONCLUSIVE|NOT_RUN|NOT_TESTABLE_YET|INVALID_RUN)$")
    experiment_id: str | None = None
    raw_result: dict | None = None
    record_hash: str | None = Field(default=None, max_length=128)


class ReviewIn(BaseModel):
    hypothesis_id: str = Field(min_length=1, max_length=128)
    reviewer: str = Field(min_length=1, max_length=200)
    verdict: str = Field(min_length=1, max_length=200)
    affiliated: bool = False


class BenchmarkRunIn(BaseModel):
    names: list[str] | None = None


def create_app(db_path: str = ":memory:", token: str | None = None,
               rate_limit: int | None = None,
               rate_window_seconds: int | None = None) -> FastAPI:
    configured_token = token if token is not None else os.environ.get("NIRL_API_TOKEN")
    limit = rate_limit or RESOURCE_LIMITS["rate_limit_requests"]
    window = rate_window_seconds or RESOURCE_LIMITS["rate_limit_window_seconds"]

    app = FastAPI(title="NIRL Omega Core API", version=__version__)
    db = Database(db_path)
    audit = AuditLog()
    hits: dict[str, deque] = defaultdict(deque)
    app.state.db = db
    app.state.audit = audit
    app.state.auth_configured = bool(configured_token)

    # -- middleware: rate limiting + audit logging ---------------------------
    @app.middleware("http")
    async def guard(request: Request, call_next):
        if request.url.path != f"{API_PREFIX}/health":
            client = request.client.host if request.client else "unknown"
            now = time.monotonic()
            bucket = hits[client]
            while bucket and bucket[0] <= now - window:
                bucket.popleft()
            if len(bucket) >= limit:
                audit.record(client, "rate_limit", request.url.path, "rejected")
                return JSONResponse(status_code=429,
                                    content={"error": "rate limit exceeded"})
            bucket.append(now)
        response = await call_next(request)
        audit.record(request.client.host if request.client else "unknown",
                     f"{request.method} {request.url.path}", "",
                     "ok" if response.status_code < 400 else f"http_{response.status_code}")
        return response

    @app.exception_handler(Exception)
    async def unhandled(_request: Request, _exc: Exception):
        return JSONResponse(status_code=500, content={"error": "internal error"})

    # -- auth dependencies ----------------------------------------------------
    def require_auth(authorization: str | None = Header(default=None)) -> None:
        if not configured_token:
            raise HTTPException(
                status_code=401,
                detail="no API token configured (set NIRL_API_TOKEN); "
                       "only /api/v1/health is public")
        expected = f"Bearer {configured_token}"
        if not authorization or not secrets.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="invalid or missing bearer token")

    def require_role(permission: str):
        def dependency(x_nirl_role: str = Header(default="viewer")) -> str:
            if not check_permission(x_nirl_role, permission):
                raise HTTPException(
                    status_code=403,
                    detail=f"role {x_nirl_role!r} lacks permission {permission!r}")
            return x_nirl_role
        return dependency

    auth = [Depends(require_auth)]

    # -- endpoints -------------------------------------------------------------
    @app.get(f"{API_PREFIX}/health")
    def health():
        return {"status": "ok", "version": __version__,
                "auth_configured": bool(configured_token),
                "public_endpoints": [f"{API_PREFIX}/health"]}

    @app.get(f"{API_PREFIX}/institutes", dependencies=auth)
    def list_institutes():
        return {"count": len(INSTITUTES), "institutes": INSTITUTES,
                "validation": validate_institutes()}

    @app.get(f"{API_PREFIX}/institutes/{{institute_id}}", dependencies=auth)
    def one_institute(institute_id: str):
        try:
            return get_institute(institute_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="institute not found")

    @app.get(f"{API_PREFIX}/projects", dependencies=auth)
    def list_projects():
        return {"projects": db.list_projects()}

    @app.post(f"{API_PREFIX}/projects", status_code=201, dependencies=auth)
    def create_project(body: ProjectIn,
                       role: str = Depends(require_role("create_project"))):
        db.role = role
        return db.create_project(body.name, body.institute_id, body.description)

    @app.get(f"{API_PREFIX}/hypotheses", dependencies=auth)
    def list_hypotheses():
        return {"hypotheses": db.list_hypotheses()}

    @app.post(f"{API_PREFIX}/hypotheses", status_code=201, dependencies=auth)
    def create_hypothesis(body: HypothesisIn,
                          role: str = Depends(require_role("create_hypothesis"))):
        db.role = role
        try:
            return db.create_hypothesis(body.statement, body.falsification_condition,
                                        body.project_id, body.proposer)
        except Exception as exc:  # noqa: BLE001 - deliberate boundary, failure recorded not hidden
            raise HTTPException(status_code=422, detail=str(exc))

    @app.get(f"{API_PREFIX}/experiments", dependencies=auth)
    def list_experiments():
        return {"experiments": db.list_experiments()}

    @app.post(f"{API_PREFIX}/experiments", status_code=201, dependencies=auth)
    def create_experiment(body: ExperimentIn,
                          role: str = Depends(require_role("create_experiment"))):
        db.role = role
        return db.create_experiment(body.name, body.hypothesis_id, body.random_seed)

    @app.get(f"{API_PREFIX}/evidence", dependencies=auth)
    def list_evidence():
        return {"evidence": db.list_evidence()}

    @app.post(f"{API_PREFIX}/evidence", status_code=201, dependencies=auth)
    def submit_evidence(body: EvidenceIn,
                        role: str = Depends(require_role("submit_evidence"))):
        db.role = role
        try:
            return db.add_evidence(body.evidence_level, body.status,
                                   body.experiment_id, body.raw_result,
                                   body.record_hash)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.get(f"{API_PREFIX}/reviews", dependencies=auth)
    def list_reviews():
        return {"reviews": db.list_reviews()}

    @app.post(f"{API_PREFIX}/reviews", status_code=201, dependencies=auth)
    def create_review(body: ReviewIn,
                      role: str = Depends(require_role("review"))):
        db.role = role
        return db.add_review(body.hypothesis_id, body.reviewer, body.verdict,
                             body.affiliated)

    @app.get(f"{API_PREFIX}/agents", dependencies=auth)
    def list_agents():
        return {"agents": [], "status": "NOT_RUN",
                "reason": "no agent runtime registry in this core yet; "
                          "empty list is honest, not fabricated"}

    @app.get(f"{API_PREFIX}/datasets", dependencies=auth)
    def list_datasets():
        return {"datasets": [], "status": "NOT_RUN",
                "reason": "dataset federation lives outside this API surface"}

    @app.get(f"{API_PREFIX}/models", dependencies=auth)
    def list_models():
        return {"models": [], "status": "NOT_RUN",
                "reason": "no model registry in this core yet"}

    @app.get(f"{API_PREFIX}/benchmarks", dependencies=auth)
    def list_benchmarks():
        return {"benchmarks": sorted(_BENCHMARKS),
                "note": "POST /api/v1/benchmarks/run to measure on this machine"}

    @app.post(f"{API_PREFIX}/benchmarks/run", dependencies=auth)
    def run_benchmark_endpoint(body: BenchmarkRunIn,
                               role: str = Depends(require_role("create_experiment"))):
        try:
            return run_benchmarks(body.names)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.get(f"{API_PREFIX}/infinity/summary", dependencies=auth)
    def infinity_summary():
        from .infinity import (ENGINE_META, FOUNDATION_SYSTEMS, INSTITUTES_60, LAYERS,
                               SCALE_RECORDS, validate_registries)
        return {"registries": validate_registries(), "layers": LAYERS,
                "institutes_60": INSTITUTES_60, "scales": SCALE_RECORDS,
                "foundations": FOUNDATION_SYSTEMS, "engines": ENGINE_META,
                "note": "logical institutes, not real institutions; no AGI/discovery claims"}

    @app.get(f"{API_PREFIX}/system/status", dependencies=auth)
    def system_status():
        return {"version": __version__,
                "auth_configured": bool(configured_token),
                "database": db.integrity_check(),
                "storage_adapters": storage_adapters(),
                "institutes": validate_institutes(),
                "secure_defaults": SECURE_DEFAULTS,
                "resource_limits": RESOURCE_LIMITS,
                "audit_events": len(audit.events())}

    return app


# Module-level app: token (if any) from env NIRL_API_TOKEN at import time.
app = create_app(db_path=os.environ.get("NIRL_DB_PATH", ":memory:"))
