"""NIRL Omega HTTP API (FastAPI, OpenAPI auto-generated at /openapi.json).

Auth contract (explicit):
- Legacy single-token mode: Bearer token from env NIRL_API_TOKEN (or
  create_app(token=...)); role from X-NIRL-Role header (viewer|researcher|
  reviewer|admin, default viewer).
- Token-role mode (recommended): create_app(token_roles={token: role}) or env
  NIRL_API_TOKEN_HASHES JSON {sha256(token): role}; the server binds the role
  to the bearer token and ignores X-NIRL-Role completely (no header escalation).
- If NO token is configured, ONLY GET /api/v1/health is public; every other
  endpoint returns 401. There is no silent open mode.
- Writes require the matching permission (security.py).
- Rate limiting: simple in-memory sliding window per client IP
  (single-process only; distributed limiting is NOT_RUN).
- Data: institutes are the real registry (nirl_omega.institutes);
  projects/hypotheses/experiments/evidence/reviews are CRUD on SQLite
  (nirl_omega.database). With fabric_db_path set, knowledge fabric,
  scientific memory, workflows, world models and the observatory persist
  in SQLite across restarts; without it runtime state is in-memory only.
  agents/datasets/models have no runtime registry yet and honestly return
  empty + NOT_RUN instead of fabricated entries. Deterministic lab
  experiments live under /api/v1/labs/experiments/*. GET /api/v1/report
  returns the integrated audit report (JSON). GET /api/v1/audit returns the
  hash-chained audit log (reviewer/admin); audit_log_path / NIRL_AUDIT_LOG
  persists it across restarts.
- Errors are generic JSON; stack traces/internals are never leaked.
"""
from __future__ import annotations

import json
import os
import secrets
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import __version__
from .agents import get_role, list_roles
from .benchmarks import _BENCHMARKS, run_benchmarks
from .bundle import verify_bundle
from .campaign import get_campaign, list_campaigns
from .claims import STATUSES as CLAIM_STATUSES
from .claims import ClaimRegistry
from .database import Database, storage_adapters
from .federation import connector_metadata, list_connectors
from .infinity import (
    ENGINE_META,
    ENGINES,
    FOUNDATION_SYSTEMS,
    INSTITUTES_60,
    LAYERS,
    PROTOCOLS,
    SCALE_RECORDS,
    WORKFLOW_STEPS,
    CivilizationObservatory,
    KalmanFilter,
    KnowledgeFabric,
    ResearchProject,
    ScientificMemory,
    WorldModel,
    get_protocol,
    governance_gate,
    smooth_trajectory,
    validate_registries,
    verify_protocols,
)
from .ingestion import IngestionStore
from .institutes import INSTITUTES, get_institute, validate_institutes
from .ledger import LEVELS, STATUSES, Ledger
from .report import build_report
from .reproduce import EXPERIMENTS, reproduce, run_experiment
from .review import ReviewCase, ReviewManager
from .security import (
    RESOURCE_LIMITS,
    ROLES,
    SECURE_DEFAULTS,
    AuditLog,
    check_permission,
    hash_token,
)
from .selftest import run_selftest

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


class EngineRunIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    params: dict = Field(default_factory=dict)


class WorkflowIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    proposer: str = Field(min_length=1, max_length=200)


class WorkflowAdvanceIn(BaseModel):
    note: str = Field(default="", max_length=2000)


class FabricNodeIn(BaseModel):
    node_id: str = Field(min_length=1, max_length=128)
    kind: str = Field(min_length=1, max_length=100)
    text: str = Field(min_length=1, max_length=4000)
    provenance: str = Field(min_length=1, max_length=1000)


class FabricEdgeIn(BaseModel):
    src: str = Field(min_length=1, max_length=128)
    dst: str = Field(min_length=1, max_length=128)
    relation: str = Field(min_length=1, max_length=64)
    provenance: str = Field(min_length=1, max_length=1000)


class MemoryRecordIn(BaseModel):
    record_id: str = Field(min_length=1, max_length=128)
    category: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=4000)
    attribution: str = Field(min_length=1, max_length=200)


class MemoryPromoteIn(BaseModel):
    evidence_ref: str = Field(min_length=1, max_length=500)
    reviewer: str = Field(min_length=1, max_length=200)
    proposer: str = Field(min_length=1, max_length=200)


class GovernanceGateIn(BaseModel):
    domain_risk: str = Field(min_length=1, max_length=64)
    human_approved: bool = False


class WorldModelIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    states: list[dict] = Field(default_factory=list, max_length=100)


class WorldObserveIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    value: float
    observation_variance: float = Field(gt=0)
    provenance: str = Field(min_length=1, max_length=1000)


class WorldPredictIn(BaseModel):
    transition: dict[str, dict[str, float]]
    process_noise: dict[str, float] = Field(default_factory=dict)
    provenance: str = Field(min_length=1, max_length=1000)


class IndicatorIn(BaseModel):
    indicator_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(default="", max_length=64)
    provenance: str = Field(min_length=1, max_length=1000)


class ObservationIn(BaseModel):
    year: int = Field(ge=1, le=9999)
    value: float
    source: str = Field(min_length=1, max_length=1000)


class ClaimIn(BaseModel):
    claim_id: str = Field(min_length=1, max_length=128)
    statement: str = Field(min_length=1, max_length=2000)
    source_repo: str = Field(default="", max_length=200)
    commit_sha: str = Field(default="", max_length=128)
    provenance: str = Field(min_length=1, max_length=1000)
    proposer: str = Field(default="", max_length=200)


class ClaimStatusIn(BaseModel):
    status: str = Field(pattern=r"^(CONFIRMED|REJECTED|INCONCLUSIVE|NOT_RUN)$")
    evidence_refs: list[str] = Field(min_length=1, max_length=100)
    reviewer: str = Field(min_length=1, max_length=200)
    coi_declaration: str = Field(min_length=1, max_length=1000)


class ReviewCaseIn(BaseModel):
    claim_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=300)
    author: str = Field(min_length=1, max_length=200)
    author_affiliation: str = Field(default="", max_length=200)
    agents: list[str] = Field(default_factory=list, max_length=50)


class ReviewEvidenceIn(BaseModel):
    kind: str = Field(min_length=1, max_length=64)
    reference: str = Field(min_length=1, max_length=1000)
    submitted_by: str = Field(default="", max_length=200)


class ReviewApproveIn(BaseModel):
    level: str = Field(pattern=r"^E[0-4]$")
    reviewer: str = Field(min_length=1, max_length=200)
    reviewer_affiliation: str = Field(default="", max_length=200)
    affiliated: bool = False
    coi_declaration: str = Field(min_length=1, max_length=1000)


class LedgerCheckpointIn(BaseModel):
    checkpoint: dict
    public_key_hex: str | None = Field(default=None, max_length=128)


class AuditCheckpointIn(BaseModel):
    checkpoint: dict
    public_key_hex: str | None = Field(default=None, max_length=128)


class BundleVerifyIn(BaseModel):
    records: list[dict] = Field(min_length=1, max_length=1000)
    public_key_hex: str | None = Field(default=None, max_length=128)


class ExperimentRunIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    seed: int = Field(default=0, ge=0, le=2**32 - 1)


class ExperimentReproduceIn(ExperimentRunIn):
    expected_sha256: str = Field(min_length=64, max_length=64,
                                 pattern=r"^[0-9a-fA-F]{64}$")


class CompositeSeriesIn(BaseModel):
    weights: dict[str, float] | None = None
    years: list[int] | None = Field(default=None, max_length=500)


class KalmanIn(BaseModel):
    name: str = Field(default="kalman", min_length=1, max_length=200)
    states: list[str] = Field(min_length=1, max_length=50)
    mean: list[float]
    covariance: list[list[float]]
    provenance: str = Field(min_length=1, max_length=1000)


class KalmanPredictIn(BaseModel):
    F: list[list[float]]
    Q: list[list[float]] | None = None
    provenance: str = Field(min_length=1, max_length=1000)


class KalmanObserveIn(BaseModel):
    H: list[list[float]]
    z: list[float]
    R: list[list[float]]
    provenance: str = Field(min_length=1, max_length=1000)


class KalmanSmoothStep(BaseModel):
    F: list[list[float]]
    Q: list[list[float]]
    H: list[list[float]]
    z: list[float]
    R: list[list[float]]


class KalmanSmoothIn(BaseModel):
    mean: list[float]
    covariance: list[list[float]]
    steps: list[KalmanSmoothStep] = Field(min_length=1, max_length=500)


def _pagination(limit: int, offset: int) -> tuple[int, int]:
    if limit < 1:
        raise HTTPException(status_code=422, detail="limit must be >= 1")
    if offset < 0:
        raise HTTPException(status_code=422, detail="offset must be >= 0")
    return min(limit, RESOURCE_LIMITS["max_page_size"]), offset


def _json_safe(value):
    """Convert numpy scalars/arrays from engine results into JSON types."""
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, TypeError):
            pass
    if hasattr(value, "tolist"):
        return _json_safe(value.tolist())
    return str(value)


def _read_private_file(path_value: str, label: str) -> str:
    p = Path(path_value)
    if not p.is_file():
        raise ValueError(f"{label} not found or not a regular file: {path_value}")
    if os.name == "posix":
        mode = p.stat().st_mode
        if mode & 0o077:
            raise ValueError(
                f"{label} permissions are too open; expected 0600 "
                "(group/world access refused)")
    return p.read_text(encoding="utf-8")


def _read_token_file(path_value: str) -> str:
    text = _read_private_file(path_value, "token file").strip()
    if not text or any(ch.isspace() for ch in text):
        raise ValueError("token file must contain exactly one non-empty token")
    return text


def _resolve_configured_token(token: str | None) -> str | None:
    if token is not None:
        return token
    env_token = os.environ.get("NIRL_API_TOKEN")
    if env_token:
        return env_token
    token_file = os.environ.get("NIRL_API_TOKEN_FILE")
    if token_file:
        return _read_token_file(token_file)
    return None


def _build_token_table(token_roles: dict[str, str] | None) -> dict[str, str]:
    """Build {sha256(token): role}. Param wins over env NIRL_API_TOKEN_HASHES.
    Invalid configuration fails closed with ValueError."""
    table: dict[str, str] = {}
    env_hashes = os.environ.get("NIRL_API_TOKEN_HASHES")
    env_hashes_file = os.environ.get("NIRL_API_TOKEN_HASHES_FILE")
    if token_roles is not None:
        if not isinstance(token_roles, dict) or not token_roles:
            raise ValueError("token_roles must be a non-empty dict")
        for raw_token, role in token_roles.items():
            if not isinstance(raw_token, str) or not raw_token:
                raise ValueError("token_roles keys must be non-empty strings")
            if role not in ROLES:
                raise ValueError(f"unknown role {role!r} in token_roles")
            table[hash_token(raw_token)] = role
        return table
    if env_hashes or env_hashes_file:
        if env_hashes:
            raw_hashes = env_hashes
            source = "NIRL_API_TOKEN_HASHES"
        else:
            assert env_hashes_file is not None
            raw_hashes = _read_private_file(env_hashes_file,
                                            "token hashes file")
            source = "NIRL_API_TOKEN_HASHES_FILE"
        try:
            data = json.loads(raw_hashes)
        except ValueError as exc:
            raise ValueError(f"{source} is not valid JSON") from exc
        if not isinstance(data, dict) or not data:
            raise ValueError("NIRL_API_TOKEN_HASHES must be a non-empty object")
        for key, role in data.items():
            if not isinstance(key, str):
                raise TypeError("token hash keys must be strings")
            h = key.removeprefix("sha256:")
            if len(h) != 64 or any(c not in "0123456789abcdefABCDEF" for c in h):
                raise ValueError("token hash must be 64-char hex (or sha256:<hex>)")
            if role not in ROLES:
                raise ValueError(f"unknown role {role!r} in NIRL_API_TOKEN_HASHES")
            table[h.lower()] = role
    return table


def create_app(db_path: str = ":memory:", token: str | None = None,
               rate_limit: int | None = None,
               rate_window_seconds: int | None = None,
               fabric_db_path: str | None = None,
               ledger_path: str | None = None,
               audit_log_path: str | None = None,
               token_roles: dict[str, str] | None = None,
               max_request_bytes: int | None = None) -> FastAPI:
    limit_bytes = (RESOURCE_LIMITS["max_request_bytes"]
                   if max_request_bytes is None else max_request_bytes)
    if isinstance(limit_bytes, bool) or not isinstance(limit_bytes, int):
        raise TypeError("max_request_bytes must be an integer")
    if limit_bytes <= 0:
        raise ValueError("max_request_bytes must be > 0")
    configured_token = _resolve_configured_token(token)
    token_table = _build_token_table(token_roles)
    auth_mode = ("token_roles" if token_table else
                 "single_token" if configured_token else "none")
    limit = rate_limit or RESOURCE_LIMITS["rate_limit_requests"]
    window = rate_window_seconds or RESOURCE_LIMITS["rate_limit_window_seconds"]

    app = FastAPI(title="NIRL Omega Core API", version=__version__)
    db = Database(db_path)
    resolved_audit_path = (audit_log_path if audit_log_path is not None
                           else os.environ.get("NIRL_AUDIT_LOG"))
    audit = (AuditLog(path=Path(resolved_audit_path))
             if resolved_audit_path else AuditLog())
    hits: dict[str, deque] = defaultdict(deque)
    fabric = KnowledgeFabric(db_path=fabric_db_path) if fabric_db_path else KnowledgeFabric()
    memory = ScientificMemory(db_path=fabric_db_path) if fabric_db_path else ScientificMemory()
    state_store = fabric.store if fabric_db_path else None
    workflows: dict[str, ResearchProject] = {}
    world_models: dict[str, WorldModel] = {}
    kalman_filters: dict[str, KalmanFilter] = {}
    review_manager = ReviewManager()
    claims_registry = ClaimRegistry()
    observatory = CivilizationObservatory()
    ingest_store = (IngestionStore(db_path=fabric_db_path) if fabric_db_path
                    else IngestionStore())
    if state_store is not None:
        for row in state_store.all_state("workflow"):
            project = ResearchProject.from_dict(row["payload"])
            workflows[project.project_id] = project
        for row in state_store.all_state("world_model"):
            wm = WorldModel.from_state(row["payload"])
            world_models[wm.model_id] = wm
        for row in state_store.all_state("kalman"):
            kf = KalmanFilter.from_state(row["payload"])
            kalman_filters[kf.model_id] = kf
        obs_rows = state_store.all_state("observatory")
        if obs_rows:
            observatory = CivilizationObservatory.from_state(obs_rows[-1]["payload"])
        for row in state_store.all_state("review_case"):
            case = ReviewCase.from_dict(row["payload"])
            review_manager.cases[case.case_id] = case
        claim_rows = state_store.all_state("claim")
        if claim_rows:
            claims_registry = ClaimRegistry.from_state(claim_rows[-1]["payload"])

    def persist_state(namespace: str, item_id: str, payload: dict) -> None:
        if state_store is not None:
            state_store.save_state(namespace, item_id, payload)

    resolved_ledger = (Path(ledger_path) if ledger_path
                       else Path(os.environ.get("NIRL_LEDGER_PATH",
                                                "evidence/ledger/ledger.jsonl")))
    app.state.db = db
    app.state.audit = audit
    app.state.auth_configured = bool(configured_token or token_table)
    app.state.auth_mode = auth_mode
    app.state.fabric = fabric
    app.state.memory = memory
    app.state.workflows = workflows
    app.state.world_models = world_models
    app.state.kalman_filters = kalman_filters
    app.state.review_manager = review_manager
    app.state.claims_registry = claims_registry
    app.state.observatory = observatory
    app.state.ingestion = ingest_store
    app.state.ledger_path = resolved_ledger
    app.state.fabric_db_path = fabric_db_path
    app.state.audit_log_path = resolved_audit_path

    # -- middleware: limits, headers, request-id, rate limit + audit log ------
    def stamp_security_headers(response, request_id: str):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Request-ID"] = request_id
        return response

    @app.middleware("http")
    async def guard(request: Request, call_next):
        request_id = uuid.uuid4().hex[:16]
        path = request.url.path
        host = request.client.host if request.client else "unknown"
        is_health = path == f"{API_PREFIX}/health"
        if not is_health:
            rate_key = host
            auth_header = request.headers.get("authorization")
            if auth_header and auth_header.startswith("Bearer "):
                presented = auth_header[7:]
                if token_table:
                    presented_hash = hash_token(presented)
                    if any(secrets.compare_digest(presented_hash, th)
                           for th in token_table):
                        rate_key = f"token:{presented_hash[:16]}"
                elif configured_token and secrets.compare_digest(
                        auth_header, f"Bearer {configured_token}"):
                    rate_key = f"token:{hash_token(configured_token)[:16]}"
            declared = request.headers.get("content-length")
            if declared is not None:
                try:
                    size = int(declared)
                except ValueError:
                    size = None
                if size is None or size < 0:
                    audit.record(host, "invalid_content_length", path,
                                 "rejected", detail={"request_id": request_id})
                    resp = JSONResponse(status_code=400,
                                        content={"error": "invalid content-length"})
                    return stamp_security_headers(resp, request_id)
                if size > limit_bytes:
                    audit.record(host, "request_too_large", path, "rejected",
                                 detail={"request_id": request_id,
                                         "content_length": size,
                                         "limit_bytes": limit_bytes})
                    resp = JSONResponse(status_code=413,
                                        content={"error": "request body too large"})
                    return stamp_security_headers(resp, request_id)
            now = time.monotonic()
            bucket = hits[rate_key]
            while bucket and bucket[0] <= now - window:
                bucket.popleft()
            if len(bucket) >= limit:
                audit.record(host, "rate_limit", path, "rejected",
                             detail={"request_id": request_id})
                resp = JSONResponse(status_code=429,
                                    content={"error": "rate limit exceeded"})
                return stamp_security_headers(resp, request_id)
            bucket.append(now)
        response = await call_next(request)
        if not is_health:
            audit.record(host, f"{request.method} {path}", "",
                         "ok" if response.status_code < 400
                         else f"http_{response.status_code}",
                         detail={"request_id": request_id})
        return stamp_security_headers(response, request_id)

    @app.exception_handler(Exception)
    async def unhandled(_request: Request, _exc: Exception):
        return JSONResponse(status_code=500, content={"error": "internal error"})

    # -- auth dependencies ----------------------------------------------------
    def require_auth(request: Request,
                     authorization: str | None = Header(default=None)) -> str:
        if token_table:
            if not authorization or not authorization.startswith("Bearer "):
                raise HTTPException(status_code=401,
                                    detail="invalid or missing bearer token")
            presented_hash = hash_token(authorization[7:])
            matched_role = None
            for token_hash, role in token_table.items():
                if secrets.compare_digest(presented_hash, token_hash):
                    matched_role = role
            if matched_role is None:
                raise HTTPException(status_code=401,
                                    detail="invalid or missing bearer token")
            return matched_role
        if not configured_token:
            raise HTTPException(
                status_code=401,
                detail="no API token configured (set NIRL_API_TOKEN); "
                       "only /api/v1/health is public")
        expected = f"Bearer {configured_token}"
        if not authorization or not secrets.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="invalid or missing bearer token")
        return ""  # legacy single-token mode: role from X-NIRL-Role header

    def require_role(permission: str):
        def dependency(x_nirl_role: str = Header(default="viewer"),
                       auth_role: str = Depends(require_auth)) -> str:
            role = auth_role if token_table else x_nirl_role
            if not check_permission(role, permission):
                raise HTTPException(
                    status_code=403,
                    detail=f"role {role!r} lacks permission {permission!r}")
            return role
        return dependency

    auth = [Depends(require_auth)]

    # -- endpoints -------------------------------------------------------------
    @app.get(f"{API_PREFIX}/health")
    def health():
        return {"status": "ok", "version": __version__,
                "auth_configured": bool(configured_token or token_table),
                "auth_mode": auth_mode,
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
    def list_projects(limit: int = 100, offset: int = 0):
        lim, off = _pagination(limit, offset)
        rows = db.list_projects(limit=lim, offset=off)
        return {"projects": rows, "count": len(rows),
                "total": db.counts()["projects"], "limit": lim, "offset": off}

    @app.post(f"{API_PREFIX}/projects", status_code=201, dependencies=auth)
    def create_project(body: ProjectIn,
                       role: str = Depends(require_role("create_project"))):
        db.role = role
        return db.create_project(body.name, body.institute_id, body.description)

    @app.get(f"{API_PREFIX}/hypotheses", dependencies=auth)
    def list_hypotheses(limit: int = 100, offset: int = 0):
        lim, off = _pagination(limit, offset)
        rows = db.list_hypotheses(limit=lim, offset=off)
        return {"hypotheses": rows, "count": len(rows),
                "total": db.counts()["hypotheses"], "limit": lim, "offset": off}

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
    def list_experiments(limit: int = 100, offset: int = 0):
        lim, off = _pagination(limit, offset)
        rows = db.list_experiments(limit=lim, offset=off)
        return {"experiments": rows, "count": len(rows),
                "total": db.counts()["experiments"], "limit": lim, "offset": off}

    @app.post(f"{API_PREFIX}/experiments", status_code=201, dependencies=auth)
    def create_experiment(body: ExperimentIn,
                          role: str = Depends(require_role("create_experiment"))):
        db.role = role
        return db.create_experiment(body.name, body.hypothesis_id, body.random_seed)

    @app.get(f"{API_PREFIX}/evidence", dependencies=auth)
    def list_evidence(limit: int = 100, offset: int = 0):
        lim, off = _pagination(limit, offset)
        rows = db.list_evidence(limit=lim, offset=off)
        return {"evidence": rows, "count": len(rows),
                "total": db.counts()["evidence"], "limit": lim, "offset": off}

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
    def list_reviews(limit: int = 100, offset: int = 0):
        lim, off = _pagination(limit, offset)
        rows = db.list_reviews(limit=lim, offset=off)
        return {"reviews": rows, "count": len(rows),
                "total": db.counts()["reviews"], "limit": lim, "offset": off}

    @app.post(f"{API_PREFIX}/reviews", status_code=201, dependencies=auth)
    def create_review(body: ReviewIn,
                      role: str = Depends(require_role("review"))):
        db.role = role
        return db.add_review(body.hypothesis_id, body.reviewer, body.verdict,
                             body.affiliated)

    @app.get(f"{API_PREFIX}/agents", dependencies=auth)
    def list_agent_roles():
        roles = list_roles()
        return {"count": len(roles), "agents": roles,
                "status": "ROLES_DEFINED_RUNTIME_NOT_RUN",
                "note": ("10 permissioned role definitions; no agent runtime "
                         "executes in this core yet (NOT_RUN, not fabricated)")}

    @app.get(f"{API_PREFIX}/agents/{{role_id}}", dependencies=auth)
    def get_agent_role(role_id: str):
        try:
            return get_role(role_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="agent role not found")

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
        return {"registries": validate_registries(), "layers": LAYERS,
                "institutes_60": INSTITUTES_60, "scales": SCALE_RECORDS,
                "foundations": FOUNDATION_SYSTEMS, "engines": ENGINE_META,
                "note": "logical institutes, not real institutions; no AGI/discovery claims"}

    # -- Omega-Infinity expansion endpoints ------------------------------------
    @app.get(f"{API_PREFIX}/infinity/institutes", dependencies=auth)
    def list_logical_institutes():
        summary = [{"institute_id": p["institute_id"], "name": p["name"],
                    "division": p["division"], "status": p["status"],
                    "risk_domain": p["risk_domain"]} for p in PROTOCOLS]
        return {"count": len(PROTOCOLS), "validation": verify_protocols(),
                "institutes": summary,
                "note": ("logical institute protocol scaffolds; 17 tested / "
                         "43 proposed; not real institutions")}

    @app.get(f"{API_PREFIX}/infinity/institutes/{{institute_id}}",
             dependencies=auth)
    def one_logical_institute(institute_id: str):
        try:
            return get_protocol(institute_id)
        except KeyError:
            raise HTTPException(status_code=404,
                                detail="logical institute not found")

    @app.get(f"{API_PREFIX}/infinity/engines", dependencies=auth)
    def list_engines():
        return {"count": len(ENGINE_META), "engines": ENGINE_META}

    @app.post(f"{API_PREFIX}/infinity/engines/run", dependencies=auth)
    def run_engine(body: EngineRunIn,
                   role: str = Depends(require_role("create_experiment"))):
        engine = ENGINES.get(body.name)
        if engine is None:
            raise HTTPException(status_code=404, detail="unknown engine")
        params = body.params or {}
        if len(json.dumps(params, default=str)) > 100_000:
            raise HTTPException(status_code=413, detail="params too large")
        try:
            result = engine(**params)  # type: ignore[operator]  # registry mixes untyped callables
        except (TypeError, ValueError, KeyError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        return {"name": body.name, "result": _json_safe(result),
                "executed_by_role": role}

    @app.post(f"{API_PREFIX}/infinity/workflow", status_code=201, dependencies=auth)
    def create_workflow(body: WorkflowIn,
                        role: str = Depends(require_role("create_experiment"))):
        project = ResearchProject(body.title, body.proposer)
        workflows[project.project_id] = project
        persist_state("workflow", project.project_id, project.to_dict())
        return {"project_id": project.project_id, "title": project.title,
                "proposer": project.proposer, "step_index": project.step_index,
                "next_step": WORKFLOW_STEPS[project.step_index],
                "versions": len(project.versions),
                "history_valid": project.verify_history()}

    @app.get(f"{API_PREFIX}/infinity/workflow/{{project_id}}", dependencies=auth)
    def get_workflow(project_id: str):
        project = workflows.get(project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="workflow not found")
        nxt = (WORKFLOW_STEPS[project.step_index]
               if project.step_index < len(WORKFLOW_STEPS) else None)
        return {"project_id": project.project_id, "title": project.title,
                "proposer": project.proposer, "step_index": project.step_index,
                "next_step": nxt, "versions": len(project.versions),
                "history_valid": project.verify_history()}

    @app.post(f"{API_PREFIX}/infinity/workflow/{{project_id}}/advance",
              dependencies=auth)
    def advance_workflow(project_id: str, body: WorkflowAdvanceIn,
                         role: str = Depends(require_role("create_experiment"))):
        project = workflows.get(project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="workflow not found")
        try:
            step = project.advance(note=body.note)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        persist_state("workflow", project.project_id, project.to_dict())
        nxt = (WORKFLOW_STEPS[project.step_index]
               if project.step_index < len(WORKFLOW_STEPS) else None)
        return {"project_id": project.project_id, "step": step,
                "step_index": project.step_index, "next_step": nxt,
                "versions": len(project.versions),
                "history_valid": project.verify_history()}

    @app.post(f"{API_PREFIX}/infinity/governance/gate", dependencies=auth)
    def governance_endpoint(body: GovernanceGateIn,
                            role: str = Depends(require_role("create_experiment"))):
        return governance_gate(body.domain_risk, human_approved=body.human_approved)

    @app.get(f"{API_PREFIX}/fabric/search", dependencies=auth)
    def fabric_search(q: str, k: int = 5):
        if not q.strip():
            raise HTTPException(status_code=422, detail="query must not be empty")
        k = max(1, min(k, 50))
        return {"results": fabric.search(q, k=k)}

    @app.get(f"{API_PREFIX}/fabric/contradictions", dependencies=auth)
    def fabric_contradictions():
        return {"contradictions": fabric.contradictions()}

    @app.post(f"{API_PREFIX}/fabric/nodes", status_code=201, dependencies=auth)
    def fabric_add_node(body: FabricNodeIn,
                        role: str = Depends(require_role("create_experiment"))):
        try:
            return fabric.add_node(body.node_id, body.kind, body.text, body.provenance)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.post(f"{API_PREFIX}/fabric/edges", status_code=201, dependencies=auth)
    def fabric_add_edge(body: FabricEdgeIn,
                        role: str = Depends(require_role("create_experiment"))):
        try:
            fabric.add_edge(body.src, body.dst, body.relation, body.provenance)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        return {"status": "CREATED", "src": body.src, "dst": body.dst,
                "relation": body.relation}

    @app.get(f"{API_PREFIX}/memory/records", dependencies=auth)
    def memory_list(term: str | None = None):
        if term:
            ids = memory.search(term)
            records = [memory.records[rid] | {"record_id": rid} for rid in ids]
        else:
            records = [r | {"record_id": rid} for rid, r in memory.records.items()]
        return {"count": len(records), "records": records}

    @app.post(f"{API_PREFIX}/memory/records", status_code=201, dependencies=auth)
    def memory_add(body: MemoryRecordIn,
                   role: str = Depends(require_role("create_experiment"))):
        try:
            memory.add(body.record_id, body.category, body.text, body.attribution)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        return {"status": "RECORDED", "record_id": body.record_id,
                "category": body.category}

    @app.post(f"{API_PREFIX}/memory/records/{{record_id}}/promote",
              dependencies=auth)
    def memory_promote(record_id: str, body: MemoryPromoteIn,
                       role: str = Depends(require_role("review"))):
        if record_id not in memory.records:
            raise HTTPException(status_code=404, detail="memory record not found")
        try:
            return memory.promote_to_verified(record_id, body.evidence_ref,
                                              body.reviewer, body.proposer)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    # -- World Model v0 / Civilization Observatory v0 ---------------------------
    @app.post(f"{API_PREFIX}/infinity/world-model", status_code=201,
              dependencies=auth)
    def create_world_model(body: WorldModelIn,
                           role: str = Depends(require_role("create_experiment"))):
        try:
            wm = WorldModel(body.name)
            for st in body.states:
                wm.set_state(st["name"], st["mean"], st["variance"],
                             st.get("provenance", ""))
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        world_models[wm.model_id] = wm
        persist_state("world_model", wm.model_id, wm.to_state())
        return wm.snapshot()

    @app.get(f"{API_PREFIX}/infinity/world-model", dependencies=auth)
    def list_world_models(limit: int = 100, offset: int = 0):
        lim, off = _pagination(limit, offset)
        items = [world_models[k].snapshot() for k in sorted(world_models)]
        page = items[off:off + lim]
        return {"models": page, "count": len(page), "total": len(items),
                "limit": lim, "offset": off}

    @app.get(f"{API_PREFIX}/infinity/world-model/{{model_id}}", dependencies=auth)
    def get_world_model(model_id: str):
        wm = world_models.get(model_id)
        if wm is None:
            raise HTTPException(status_code=404, detail="world model not found")
        return wm.snapshot()

    @app.post(f"{API_PREFIX}/infinity/world-model/{{model_id}}/predict",
              dependencies=auth)
    def predict_world_model(model_id: str, body: WorldPredictIn,
                            role: str = Depends(require_role("create_experiment"))):
        wm = world_models.get(model_id)
        if wm is None:
            raise HTTPException(status_code=404, detail="world model not found")
        try:
            wm.predict(body.transition, body.process_noise, provenance=body.provenance)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        persist_state("world_model", wm.model_id, wm.to_state())
        return wm.snapshot()

    @app.post(f"{API_PREFIX}/infinity/world-model/{{model_id}}/observe",
              dependencies=auth)
    def observe_world_model(model_id: str, body: WorldObserveIn,
                            role: str = Depends(require_role("create_experiment"))):
        wm = world_models.get(model_id)
        if wm is None:
            raise HTTPException(status_code=404, detail="world model not found")
        try:
            wm.observe(body.name, body.value, body.observation_variance,
                       provenance=body.provenance)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        persist_state("world_model", wm.model_id, wm.to_state())
        return wm.snapshot()

    @app.post(f"{API_PREFIX}/infinity/kalman", status_code=201,
              dependencies=auth)
    def create_kalman(body: KalmanIn,
                      role: str = Depends(require_role("create_experiment"))):
        try:
            kf = KalmanFilter(body.states, body.mean, body.covariance,
                              provenance=body.provenance, name=body.name)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        kalman_filters[kf.model_id] = kf
        persist_state("kalman", kf.model_id, kf.to_state())
        return kf.snapshot()

    @app.get(f"{API_PREFIX}/infinity/kalman", dependencies=auth)
    def list_kalman(limit: int = 100, offset: int = 0):
        lim, off = _pagination(limit, offset)
        items = [kalman_filters[k].snapshot() for k in sorted(kalman_filters)]
        page = items[off:off + lim]
        return {"models": page, "count": len(page), "total": len(items),
                "limit": lim, "offset": off}

    @app.get(f"{API_PREFIX}/infinity/kalman/{{model_id}}", dependencies=auth)
    def get_kalman(model_id: str):
        kf = kalman_filters.get(model_id)
        if kf is None:
            raise HTTPException(status_code=404, detail="kalman filter not found")
        return kf.snapshot()

    @app.post(f"{API_PREFIX}/infinity/kalman/{{model_id}}/predict",
              dependencies=auth)
    def predict_kalman(model_id: str, body: KalmanPredictIn,
                       role: str = Depends(require_role("create_experiment"))):
        kf = kalman_filters.get(model_id)
        if kf is None:
            raise HTTPException(status_code=404, detail="kalman filter not found")
        try:
            snap = kf.predict(body.F, body.Q, provenance=body.provenance)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        persist_state("kalman", kf.model_id, kf.to_state())
        return snap

    @app.post(f"{API_PREFIX}/infinity/kalman/smooth", dependencies=auth)
    def smooth_kalman(body: KalmanSmoothIn,
                      role: str = Depends(require_role("create_experiment"))):
        try:
            return smooth_trajectory(
                body.mean, body.covariance,
                [s.model_dump() for s in body.steps])
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.post(f"{API_PREFIX}/infinity/kalman/{{model_id}}/observe",
              dependencies=auth)
    def observe_kalman(model_id: str, body: KalmanObserveIn,
                       role: str = Depends(require_role("create_experiment"))):
        kf = kalman_filters.get(model_id)
        if kf is None:
            raise HTTPException(status_code=404, detail="kalman filter not found")
        try:
            snap = kf.observe(body.H, body.z, body.R, provenance=body.provenance)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        persist_state("kalman", kf.model_id, kf.to_state())
        return snap

    @app.post(f"{API_PREFIX}/infinity/observatory/indicators",
              status_code=201, dependencies=auth)
    def add_observatory_indicator(body: IndicatorIn,
                                  role: str = Depends(require_role("create_experiment"))):
        try:
            result = observatory.add_indicator(body.indicator_id, body.name,
                                               body.unit, body.provenance)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        persist_state("observatory", "main", observatory.to_state())
        return result

    @app.get(f"{API_PREFIX}/infinity/observatory/indicators/{{indicator_id}}/analysis",
             dependencies=auth)
    def observatory_indicator_analysis(indicator_id: str):
        if indicator_id not in observatory.indicators:
            raise HTTPException(status_code=404, detail="indicator not found")
        return {"indicator": observatory.indicators[indicator_id],
                "series": observatory.series(indicator_id),
                "trend": observatory.trend(indicator_id),
                "mann_kendall": observatory.mann_kendall(indicator_id),
                "slope_ci": observatory.theil_sen_ci(indicator_id),
                "changepoint": observatory.changepoint(indicator_id)}

    @app.post(f"{API_PREFIX}/infinity/observatory/composite-series",
              dependencies=auth)
    def observatory_composite_series(body: CompositeSeriesIn):
        try:
            return observatory.composite_series(weights=body.weights,
                                                 years=body.years)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.post(f"{API_PREFIX}/infinity/observatory/indicators/{{indicator_id}}/observations",
              status_code=201, dependencies=auth)
    def add_observatory_observation(indicator_id: str, body: ObservationIn,
                                    role: str = Depends(require_role("create_experiment"))):
        try:
            result = observatory.record(indicator_id, body.year, body.value,
                                        body.source)
        except KeyError:
            raise HTTPException(status_code=404, detail="indicator not found")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        persist_state("observatory", "main", observatory.to_state())
        return result

    @app.get(f"{API_PREFIX}/infinity/observatory/indicators",
             dependencies=auth)
    def list_observatory_indicators(limit: int = 100, offset: int = 0):
        lim, off = _pagination(limit, offset)
        items = []
        for iid in sorted(observatory.indicators):
            meta = observatory.indicators[iid]
            series = observatory.series(iid)
            items.append({
                **meta, "observations": len(series),
                "first_year": series[0]["year"] if series else None,
                "last_year": series[-1]["year"] if series else None,
            })
        page = items[off:off + lim]
        return {"indicators": page, "count": len(page),
                "total": len(items), "limit": lim, "offset": off}

    @app.get(f"{API_PREFIX}/infinity/observatory/indicators/{{indicator_id}}",
             dependencies=auth)
    def get_observatory_indicator(indicator_id: str):
        if indicator_id not in observatory.indicators:
            raise HTTPException(status_code=404, detail="indicator not found")
        return {"indicator": observatory.indicators[indicator_id],
                "series": observatory.series(indicator_id),
                "trend": observatory.trend(indicator_id)}

    @app.get(f"{API_PREFIX}/infinity/observatory/composite", dependencies=auth)
    def observatory_composite(year: int):
        return observatory.composite(year)

    @app.get(f"{API_PREFIX}/infinity/observatory/summary", dependencies=auth)
    def observatory_summary():
        return observatory.summary()

    @app.get(f"{API_PREFIX}/labs/experiments", dependencies=auth)
    def list_lab_experiments():
        return {"count": len(EXPERIMENTS), "experiments": sorted(EXPERIMENTS),
                "note": ("deterministic simulation/test labs; local rerun is "
                         "E1, not independent E3/E4 replication")}

    @app.post(f"{API_PREFIX}/labs/experiments/run", dependencies=auth)
    def run_experiment_endpoint(body: ExperimentRunIn,
                                role: str = Depends(require_role("create_experiment"))):
        if body.name not in EXPERIMENTS:
            raise HTTPException(status_code=404, detail="unknown experiment")
        try:
            return run_experiment(body.name, body.seed)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.post(f"{API_PREFIX}/labs/experiments/reproduce", dependencies=auth)
    def reproduce_experiment_endpoint(
            body: ExperimentReproduceIn,
            role: str = Depends(require_role("create_experiment"))):
        if body.name not in EXPERIMENTS:
            raise HTTPException(status_code=404, detail="unknown experiment")
        try:
            return reproduce(body.name, body.seed, body.expected_sha256)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.post(f"{API_PREFIX}/bundles/verify", dependencies=auth)
    def bundles_verify(body: BundleVerifyIn):
        try:
            pk = bytes.fromhex(body.public_key_hex) if body.public_key_hex else None
        except ValueError as exc:
            raise HTTPException(status_code=422,
                                detail="public_key_hex is not valid hex") from exc
        return verify_bundle(body.records, expected_public_key=pk)

    @app.post(f"{API_PREFIX}/claims", status_code=201, dependencies=auth)
    def create_claim(body: ClaimIn,
                     role: str = Depends(require_role("create_hypothesis"))):
        try:
            claim = claims_registry.register(
                body.claim_id, body.statement, source_repo=body.source_repo,
                commit_sha=body.commit_sha, provenance=body.provenance,
                proposer=body.proposer)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        persist_state("claim", "main", claims_registry.to_state())
        return claim

    @app.get(f"{API_PREFIX}/claims", dependencies=auth)
    def list_claims(limit: int = 100, offset: int = 0,
                    status: str | None = None,
                    proposer: str | None = None,
                    source_repo: str | None = None):
        lim, off = _pagination(limit, offset)
        if status is not None and status not in CLAIM_STATUSES:
            raise HTTPException(status_code=422,
                                detail=f"status must be one of {CLAIM_STATUSES}")
        all_claims = claims_registry.list_claims()
        if status is not None:
            all_claims = [c for c in all_claims if c.get("status") == status]
        if proposer is not None:
            all_claims = [c for c in all_claims
                          if c.get("proposer") == proposer]
        if source_repo is not None:
            all_claims = [c for c in all_claims
                          if c.get("source_repo") == source_repo]
        page = all_claims[off:off + lim]
        return {"count": len(page), "total": len(all_claims),
                "limit": lim, "offset": off, "claims": page,
                "filters": {"status": status, "proposer": proposer,
                            "source_repo": source_repo},
                "summary": claims_registry.summary()}

    @app.get(f"{API_PREFIX}/claims/{{claim_id}}", dependencies=auth)
    def get_claim(claim_id: str):
        try:
            return claims_registry.get(claim_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="claim not found")

    @app.post(f"{API_PREFIX}/claims/{{claim_id}}/status", dependencies=auth)
    def set_claim_status(claim_id: str, body: ClaimStatusIn,
                         role: str = Depends(require_role("review"))):
        try:
            claim = claims_registry.set_status(
                claim_id, body.status, body.evidence_refs, body.reviewer,
                coi_declaration=body.coi_declaration)
        except KeyError:
            raise HTTPException(status_code=404, detail="claim not found")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        persist_state("claim", "main", claims_registry.to_state())
        return claim

    @app.get(f"{API_PREFIX}/federation/connectors", dependencies=auth)
    def list_federation_connectors():
        connectors = list_connectors()
        return {"count": len(connectors), "connectors": connectors,
                "note": ("metadata only; this endpoint makes no network "
                         "calls; use ingestion/knowledge endpoints for data")}

    @app.get(f"{API_PREFIX}/federation/connectors/{{name}}", dependencies=auth)
    def get_federation_connector(name: str):
        try:
            return connector_metadata(name)
        except KeyError:
            raise HTTPException(status_code=404, detail="connector not found")

    @app.get(f"{API_PREFIX}/campaigns", dependencies=auth)
    def list_campaigns_endpoint(limit: int = 100, offset: int = 0):
        lim, off = _pagination(limit, offset)
        dbp = app.state.fabric_db_path
        if not dbp:
            return {"count": 0, "total": 0, "limit": lim, "offset": off,
                    "campaigns": [],
                    "note": "no persistent runtime db configured"}
        items = list_campaigns(dbp)
        keys = ("campaign_id", "campaign_name", "experiments",
                "records_recorded", "passed", "failed", "reproducibility",
                "e4", "report_markdown", "persisted")
        compact = [{k: it.get(k) for k in keys} for it in items]
        page = compact[off:off + lim]
        return {"count": len(page), "total": len(compact), "limit": lim,
                "offset": off, "campaigns": page}

    @app.get(f"{API_PREFIX}/campaigns/{{campaign_id}}", dependencies=auth)
    def get_campaign_endpoint(campaign_id: str):
        try:
            return get_campaign(campaign_id, app.state.fabric_db_path)
        except KeyError:
            raise HTTPException(status_code=404, detail="campaign not found")

    @app.get(f"{API_PREFIX}/ingestion", dependencies=auth)
    def list_ingestion(connector: str | None = None, limit: int = 100,
                       offset: int = 0):
        lim, off = _pagination(limit, offset)
        entries = ingest_store.list_entries(connector=connector)
        page = entries[off:off + lim]
        return {"count": len(page), "total": len(entries), "limit": lim,
                "offset": off, "entries": page,
                "verification": ingest_store.verify_all(connector=connector)}

    @app.get(f"{API_PREFIX}/ingestion/{{ingest_id}}", dependencies=auth)
    def get_ingestion(ingest_id: str):
        try:
            entry = ingest_store.get_entry(ingest_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="ingest entry not found")
        return {**entry, "verification": ingest_store.verify_entry(entry)}

    @app.get(f"{API_PREFIX}/ingestion/{{ingest_id}}/replay", dependencies=auth)
    def replay_ingestion(ingest_id: str):
        try:
            entry = ingest_store.get_entry(ingest_id)
            return ingest_store.replay_offline(entry)
        except KeyError:
            raise HTTPException(status_code=404, detail="ingest entry not found")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    @app.get(f"{API_PREFIX}/audit", dependencies=auth)
    def list_audit_events(limit: int = 100, offset: int = 0,
                          actor: str | None = None,
                          action: str | None = None,
                          outcome: str | None = None,
                          role: str = Depends(require_role("view_audit"))):
        lim, off = _pagination(limit, offset)
        events = audit.events()
        if actor is not None:
            events = [e for e in events if e.get("actor") == actor]
        if action is not None:
            events = [e for e in events if e.get("action") == action]
        if outcome is not None:
            events = [e for e in events if e.get("outcome") == outcome]
        total = len(events)
        end = max(0, total - off)
        start = max(0, end - lim)
        page = events[start:end]
        return {"count": len(page), "total": total, "limit": lim,
                "offset": off, "events": page,
                "filters": {"actor": actor, "action": action,
                            "outcome": outcome},
                "chain": audit.verify_chain()}

    @app.post(f"{API_PREFIX}/review-cases", status_code=201, dependencies=auth)
    def create_review_case(body: ReviewCaseIn,
                           role: str = Depends(require_role("create_hypothesis"))):
        try:
            case = review_manager.create_case(
                body.claim_id, body.title, body.author,
                author_affiliation=body.author_affiliation, agents=body.agents)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        persist_state("review_case", case.case_id, case.to_dict())
        return case.to_dict()

    @app.get(f"{API_PREFIX}/review-cases", dependencies=auth)
    def list_review_cases(limit: int = 100, offset: int = 0,
                          author: str | None = None,
                          claim_id: str | None = None):
        lim, off = _pagination(limit, offset)
        cases = [review_manager.cases[k].to_dict()
                 for k in sorted(review_manager.cases)]
        if author is not None:
            cases = [c for c in cases if c.get("author") == author]
        if claim_id is not None:
            cases = [c for c in cases if c.get("claim_id") == claim_id]
        page = cases[off:off + lim]
        return {"count": len(page), "total": len(cases), "limit": lim,
                "offset": off, "filters": {"author": author,
                                           "claim_id": claim_id},
                "cases": page}

    @app.get(f"{API_PREFIX}/review-cases/{{case_id}}", dependencies=auth)
    def get_review_case(case_id: str):
        case = review_manager.cases.get(case_id)
        if case is None:
            raise HTTPException(status_code=404, detail="review case not found")
        return case.to_dict()

    @app.post(f"{API_PREFIX}/review-cases/{{case_id}}/evidence",
              dependencies=auth)
    def add_review_case_evidence(case_id: str, body: ReviewEvidenceIn,
                                 role: str = Depends(require_role("submit_evidence"))):
        try:
            record = review_manager.add_evidence(
                case_id, body.kind, body.reference,
                submitted_by=body.submitted_by)
        except KeyError:
            raise HTTPException(status_code=404, detail="review case not found")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        case = review_manager.cases[case_id]
        persist_state("review_case", case_id, case.to_dict())
        return {"case_id": case_id, "record": record}

    @app.post(f"{API_PREFIX}/review-cases/{{case_id}}/approve",
              dependencies=auth)
    def approve_review_case(case_id: str, body: ReviewApproveIn,
                            role: str = Depends(require_role("review"))):
        try:
            record = review_manager.approve(
                case_id, body.level, body.reviewer,
                reviewer_affiliation=body.reviewer_affiliation,
                affiliated=body.affiliated,
                coi_declaration=body.coi_declaration)
        except KeyError:
            raise HTTPException(status_code=404, detail="review case not found")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        case = review_manager.cases[case_id]
        persist_state("review_case", case_id, case.to_dict())
        return {"record": record, "case": case.to_dict()}

    @app.post(f"{API_PREFIX}/audit/verify-checkpoint", dependencies=auth)
    def audit_verify_checkpoint(body: AuditCheckpointIn,
                                role: str = Depends(require_role("view_audit"))):
        try:
            pk = bytes.fromhex(body.public_key_hex) if body.public_key_hex else None
        except ValueError as exc:
            raise HTTPException(status_code=422,
                                detail="public_key_hex is not valid hex") from exc
        return audit.verify_against_checkpoint(body.checkpoint,
                                               expected_public_key=pk)

    @app.get(f"{API_PREFIX}/report", dependencies=auth)
    def research_report():
        return build_report(ledger_path=resolved_ledger,
                            db_path=app.state.fabric_db_path,
                            audit_log_path=resolved_audit_path)

    @app.get(f"{API_PREFIX}/ledger/records", dependencies=auth)
    def ledger_records(limit: int = 50, offset: int = 0,
                       status: str | None = None,
                       evidence_level: str | None = None,
                       claim_id: str | None = None, full: bool = False):
        lim, off = _pagination(limit, offset)
        if status is not None and status not in STATUSES:
            raise HTTPException(status_code=422,
                                detail=f"status must be one of {sorted(STATUSES)}")
        if evidence_level is not None and evidence_level not in LEVELS:
            raise HTTPException(status_code=422,
                                detail=f"evidence_level must be one of {sorted(LEVELS)}")
        if not resolved_ledger.is_file():
            raise HTTPException(status_code=404, detail="ledger file not found")
        try:
            records = Ledger(resolved_ledger).records()
        except Exception as exc:
            raise HTTPException(status_code=422,
                                detail="ledger could not be read") from exc
        if status is not None:
            records = [r for r in records if r.get("status") == status]
        if evidence_level is not None:
            records = [r for r in records
                       if r.get("evidence_level") == evidence_level]
        if claim_id is not None:
            records = [r for r in records if r.get("claim_id") == claim_id]
        total = len(records)
        page = records[off:off + lim]
        if full:
            out = page
        else:
            fields = ("experiment_id", "claim_id", "status", "evidence_level",
                      "record_hash", "prev_hash", "timestamp",
                      "signing_mode", "reviewer")
            out = [{k: rec.get(k) for k in fields} for rec in page]
        return {"records": out, "count": len(out), "total": total,
                "limit": lim, "offset": off,
                "filters": {"status": status,
                            "evidence_level": evidence_level,
                            "claim_id": claim_id, "full": full}}

    @app.get(f"{API_PREFIX}/ledger/records/{{record_hash}}", dependencies=auth)
    def ledger_record_by_hash(record_hash: str):
        if (len(record_hash) != 64
                or any(c not in "0123456789abcdefABCDEF"
                       for c in record_hash)):
            raise HTTPException(status_code=422,
                                detail="record_hash must be 64-char hex")
        if not resolved_ledger.is_file():
            raise HTTPException(status_code=404, detail="ledger file not found")
        try:
            records = Ledger(resolved_ledger).records()
        except Exception as exc:
            raise HTTPException(status_code=422,
                                detail="ledger could not be read") from exc
        needle = record_hash.lower()
        for rec in records:
            if str(rec.get("record_hash", "")).lower() == needle:
                return rec
        raise HTTPException(status_code=404, detail="record not found")

    @app.post(f"{API_PREFIX}/ledger/verify-checkpoint", dependencies=auth)
    def ledger_verify_checkpoint(body: LedgerCheckpointIn):
        if not resolved_ledger.is_file():
            raise HTTPException(status_code=404, detail="ledger file not found")
        try:
            pk = bytes.fromhex(body.public_key_hex) if body.public_key_hex else None
        except ValueError as exc:
            raise HTTPException(status_code=422,
                                detail="public_key_hex is not valid hex") from exc
        try:
            return Ledger(resolved_ledger).verify_against_checkpoint(
                body.checkpoint, expected_public_key=pk)
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=422,
                                detail="checkpoint could not be verified") from exc

    @app.get(f"{API_PREFIX}/ledger/verify", dependencies=auth)
    def ledger_verify():
        if not resolved_ledger.is_file():
            raise HTTPException(status_code=404, detail="ledger file not found")
        try:
            return Ledger(resolved_ledger).verify()
        except Exception as exc:
            raise HTTPException(status_code=422, detail="ledger verification failed") from exc

    @app.get(f"{API_PREFIX}/system/selftest", dependencies=auth)
    def system_selftest():
        return run_selftest(ledger_path=resolved_ledger,
                            db_path=app.state.fabric_db_path,
                            audit_log_path=resolved_audit_path)

    @app.get(f"{API_PREFIX}/system/status", dependencies=auth)
    def system_status():
        return {"version": __version__,
                "auth_configured": bool(configured_token or token_table),
                "auth_mode": auth_mode,
                "database": db.integrity_check(),
                "storage_adapters": storage_adapters(),
                "institutes": validate_institutes(),
                "secure_defaults": SECURE_DEFAULTS,
                "resource_limits": RESOURCE_LIMITS,
                "audit_events": len(audit.events())}

    return app


# Module-level app: token(s) from env NIRL_API_TOKEN / NIRL_API_TOKEN_HASHES.
app = create_app(db_path=os.environ.get("NIRL_DB_PATH", ":memory:"),
                 fabric_db_path=os.environ.get("NIRL_FABRIC_DB_PATH"),
                 ledger_path=os.environ.get("NIRL_LEDGER_PATH"))
