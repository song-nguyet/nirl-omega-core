"""NIRL Omega security primitives: threat model, RBAC, input validation,
secret scanning, audit log, secure defaults, SBOM, prompt-injection guard,
resource-exhaustion limits.

Honest scope: these are local, dependency-free controls for a single-node
research core. They are NOT a substitute for a hardened deployment (TLS,
identity provider, WAF, key management service). Anything not implemented
here is stated as such rather than implied.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

# --------------------------------------------------------------------------
# Threat model (data, not prose-only: tests can assert coverage of assets)
# --------------------------------------------------------------------------

THREAT_MODEL = {
    "assets": [
        {"id": "evidence_ledger", "description": "Signed append-only evidence records",
         "sensitivity": "integrity-critical"},
        {"id": "research_database", "description": "Projects/hypotheses/experiments/reviews (SQLite)",
         "sensitivity": "integrity + confidentiality"},
        {"id": "api_token", "description": "NIRL_API_TOKEN bearer credential (env only)",
         "sensitivity": "secret"},
        {"id": "signing_seed", "description": "Ed25519 ledger signing seed (kept outside repo)",
         "sensitivity": "secret"},
        {"id": "external_content", "description": "Fetched web/repo/paper content fed to agents",
         "sensitivity": "untrusted input"},
    ],
    "actors": ["unauthenticated network caller", "authenticated low-role user",
               "malicious/compromised agent", "prompt-injection via external content",
               "insider with filesystem access"],
    "threats": [
        {"id": "T1", "threat": "Ledger tampering / history rewrite",
         "mitigation": "SHA-256 hash chain + Ed25519 signatures + external head-hash anchoring (ledger.py)",
         "status": "implemented"},
        {"id": "T2", "threat": "Unauthenticated API access",
         "mitigation": "Bearer token from env; no token configured => only /health public, rest 401 (api.py)",
         "status": "implemented"},
        {"id": "T3", "threat": "Privilege escalation across roles",
         "mitigation": "RBAC role checks (this module + api.py X-NIRL-Role header)",
         "status": "implemented"},
        {"id": "T4", "threat": "Path traversal / command injection via inputs",
         "mitigation": "validate_path / validate_command_arg reject traversal & shell metacharacters",
         "status": "implemented"},
        {"id": "T5", "threat": "Secret leakage into repo/logs",
         "mitigation": "scan_text_for_secrets regex scanner; tokens only via env/secure vault",
         "status": "implemented"},
        {"id": "T6", "threat": "Prompt injection from external content",
         "mitigation": "mark_untrusted() wraps external content; instructions inside are data, never authority",
         "status": "implemented (labelling only; model-side enforcement is out of scope)"},
        {"id": "T7", "threat": "Resource exhaustion (huge payloads, request floods)",
         "mitigation": "RESOURCE_LIMITS config + in-memory rate limiting (api.py)",
         "status": "implemented (single-process; distributed limiting NOT_RUN)"},
        {"id": "T8", "threat": "Transport interception",
         "mitigation": "TLS termination is deployment responsibility; this code does not terminate TLS",
         "status": "NOT_RUN"},
        {"id": "T9", "threat": "Supply-chain compromise of dependencies",
         "mitigation": "SBOM generation from pyproject (generate_sbom); pinning in pyproject",
         "status": "partial: SBOM yes, signature verification of wheels NOT_RUN"},
    ],
}

# --------------------------------------------------------------------------
# RBAC
# --------------------------------------------------------------------------

ROLES = ("viewer", "researcher", "reviewer", "admin")
# permission -> minimum role rank
PERMISSIONS = {
    "read": "viewer",
    "create_project": "researcher",
    "create_hypothesis": "researcher",
    "create_experiment": "researcher",
    "submit_evidence": "researcher",
    "review": "reviewer",
    "view_audit": "reviewer",
    "admin": "admin",
    "backup": "admin",
    "restore": "admin",
}


def hash_token(token: str) -> str:
    """SHA-256 hex digest for storing/checking API tokens without plaintext."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def role_rank(role: str | None) -> int:
    return ROLES.index(role) if role in ROLES else -1


def check_permission(role: str | None, permission: str) -> bool:
    """True iff `role` meets the minimum rank for `permission`."""
    required = PERMISSIONS.get(permission)
    if required is None:
        return False  # unknown permission: fail closed
    return role_rank(role) >= role_rank(required)


def require_permission(role: str | None, permission: str) -> None:
    if not check_permission(role, permission):
        raise PermissionError(
            f"role {role!r} lacks permission {permission!r} "
            f"(requires >= {PERMISSIONS.get(permission)!r})")


# --------------------------------------------------------------------------
# Input validation
# --------------------------------------------------------------------------

_TRAVERSAL = re.compile(r"(^|[/\\])\.\.([/\\]|$)")
_SHELL_META = re.compile(r"[;&|`$<>\n\r\x00]|\$\(|&&|\|\|")


def validate_path(path: str, base: str | Path | None = None) -> Path:
    """Reject traversal / absolute escapes; return resolved Path.

    If `base` given, the resolved path must stay inside it.
    """
    if not path or "\x00" in path:
        raise ValueError("empty or NUL-containing path rejected")
    if _TRAVERSAL.search(path):
        raise ValueError(f"path traversal rejected: {path!r}")
    p = Path(path)
    if base is not None:
        base_resolved = Path(base).resolve()
        candidate = (base_resolved / p).resolve() if not p.is_absolute() else p.resolve()
        if candidate != base_resolved and base_resolved not in candidate.parents:
            raise ValueError(f"path escapes base directory: {path!r}")
        return candidate
    if p.is_absolute() and ".." in p.parts:
        raise ValueError(f"path traversal rejected: {path!r}")
    return p


def validate_command_arg(arg: str) -> str:
    """Reject shell metacharacters / command-injection patterns in one arg."""
    if not isinstance(arg, str) or _SHELL_META.search(arg):
        raise ValueError(f"command injection pattern rejected: {arg!r}")
    return arg


def validate_identifier(value: str, field_name: str = "id") -> str:
    """IDs: alphanumerics, dash, underscore, dot; max 128 chars."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value or ""):
        raise ValueError(f"invalid {field_name}: {value!r}")
    return value


# --------------------------------------------------------------------------
# Secret scanning
# --------------------------------------------------------------------------

_SECRET_PATTERNS = [
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("generic_bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._-]{20,}")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("api_key_assignment", re.compile(
        r"(?i)\b(?:api[_-]?key|secret|password|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]")),
    ("hex_secret_64", re.compile(r"(?i)\b(?:seed|private[_-]?key)\s*[:=]\s*['\"]?[0-9a-f]{64}['\"]?")),
]


def scan_text_for_secrets(text: str) -> list[dict]:
    """Return findings [{kind, line, excerpt_hash}] — never the secret itself."""
    findings = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for kind, pattern in _SECRET_PATTERNS:
            m = pattern.search(line)
            if m:
                findings.append({
                    "kind": kind, "line": lineno,
                    "excerpt_sha256": hashlib.sha256(m.group(0).encode()).hexdigest()[:16],
                })
    return findings


def scan_file_for_secrets(path: str | Path) -> list[dict]:
    p = Path(path)
    try:
        text = p.read_text(errors="replace")
    except OSError as exc:
        return [{"kind": "unreadable", "line": 0, "error": str(exc)}]
    return [{**f, "file": str(p)} for f in scan_text_for_secrets(text)]


# --------------------------------------------------------------------------
# Audit log (append-only JSONL; hash-chained like the evidence ledger)
# --------------------------------------------------------------------------

@dataclass
class AuditLog:
    path: Path | None = None
    _events: list = field(default_factory=list)

    def __post_init__(self):
        if self.path is not None:
            self.path = Path(self.path)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.is_file():
                events = []
                for i, line in enumerate(
                        self.path.read_text(encoding="utf-8").splitlines()):
                    if not line.strip():
                        continue
                    try:
                        ev = json.loads(line)
                    except ValueError as exc:
                        raise ValueError(
                            f"audit log line {i + 1}: invalid JSON ({exc})") from exc
                    if not isinstance(ev, dict):
                        raise TypeError(f"audit log line {i + 1}: not an object")
                    events.append(ev)
                self._events = events
                check = self.verify_chain()
                if not check["valid"]:
                    raise ValueError(
                        "audit log hash chain invalid on load: " +
                        "; ".join(check["errors"][:5]))

    def record(self, actor: str, action: str, resource: str = "",
               outcome: str = "ok", detail: dict | None = None) -> dict:
        prev = self._events[-1]["event_hash"] if self._events else "0" * 64
        event = {
            "event_id": uuid.uuid4().hex[:16],
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "actor": actor, "action": action, "resource": resource,
            "outcome": outcome, "detail": detail or {}, "prev_hash": prev,
        }
        event["event_hash"] = hashlib.sha256(
            json.dumps(event, sort_keys=True).encode()).hexdigest()
        self._events.append(event)
        if self.path is not None:
            with self.path.open("a") as f:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")
        return event

    def events(self) -> list[dict]:
        return list(self._events)

    def verify_chain(self) -> dict:
        prev, errors = "0" * 64, []
        for i, ev in enumerate(self._events):
            if ev.get("prev_hash") != prev:
                errors.append(f"event {i}: prev_hash mismatch")
            body = {k: v for k, v in ev.items() if k != "event_hash"}
            if hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest() != ev.get("event_hash"):
                errors.append(f"event {i}: event_hash mismatch")
            prev = ev.get("event_hash", prev)
        return {"events": len(self._events), "valid": not errors, "errors": errors}

    @staticmethod
    def _canon(obj) -> bytes:
        return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False).encode()

    def checkpoint(self, signing_seed: bytes) -> dict:
        """Signed Ed25519 checkpoint over (events, head_hash)."""
        from . import ed25519
        from .ledger import key_fingerprint, public_key_of
        public_key = public_key_of(signing_seed)  # validates seed length
        cp = {
            "type": "nirl-audit-checkpoint", "version": 1,
            "events": len(self._events),
            "head_hash": (self._events[-1]["event_hash"]
                          if self._events else "0" * 64),
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        cp["public_key"] = public_key.hex()
        cp["key_fingerprint"] = key_fingerprint(public_key)
        body = {k: v for k, v in cp.items()
                if k not in ("signature", "public_key", "key_fingerprint")}
        cp["signature"] = ed25519.sign(
            signing_seed, self._canon(body)).hex()
        return cp

    def verify_against_checkpoint(self, checkpoint: dict,
                                  expected_public_key: bytes | None = None) -> dict:
        from . import ed25519
        errors: list[str] = []
        if not isinstance(checkpoint, dict):
            return {"valid": False, "errors": ["checkpoint is not an object"],
                    "events": len(self._events), "chain": self.verify_chain()}
        sig, pk_hex = checkpoint.get("signature"), checkpoint.get("public_key")
        if not sig or not pk_hex:
            errors.append("checkpoint unsigned")
        else:
            try:
                pk = bytes.fromhex(pk_hex)
                if expected_public_key and pk != bytes(expected_public_key):
                    errors.append("checkpoint signer != expected public key")
                body = {k: v for k, v in checkpoint.items()
                        if k not in ("signature", "public_key",
                                     "key_fingerprint")}
                if not ed25519.verify(pk, self._canon(body),
                                      bytes.fromhex(sig)):
                    errors.append("checkpoint signature invalid")
            except (ValueError, KeyError) as exc:
                errors.append(f"malformed checkpoint signature/key ({exc})")
        cp_events = checkpoint.get("events")
        if isinstance(cp_events, int) and len(self._events) < cp_events:
            errors.append(f"audit log truncated: {len(self._events)} events "
                          f"< checkpoint {cp_events}")
        elif (isinstance(cp_events, int) and cp_events > 0
              and len(self._events) >= cp_events
              and self._events[cp_events - 1].get("event_hash")
              != checkpoint.get("head_hash")):
            errors.append("audit log history replaced: head hash at "
                          "checkpoint position mismatch")
        chain = self.verify_chain()
        if not chain["valid"]:
            errors.extend(f"chain: {e}" for e in chain["errors"])
        return {"valid": not errors, "errors": errors,
                "events": len(self._events),
                "head_hash": (self._events[-1]["event_hash"]
                              if self._events else "0" * 64),
                "checkpoint_events": cp_events, "chain": chain}


# --------------------------------------------------------------------------
# Secure defaults + resource limits
# --------------------------------------------------------------------------

SECURE_DEFAULTS = {
    "bind_host": "127.0.0.1",          # never 0.0.0.0 by default
    "debug": False,
    "cors_allow_origins": [],          # no CORS unless explicitly configured
    "auth_required": True,             # only /health is public
    "token_source": "env:NIRL_API_TOKEN (or NIRL_API_TOKEN_FILE 0600; or token_roles/hashes)",
    "tls": "NOT_RUN (deployment responsibility)",
    "error_detail": "generic (no stack traces / internals leaked)",
    "security_headers": ["X-Content-Type-Options", "Referrer-Policy",
                         "Cache-Control", "X-Frame-Options", "X-Request-ID"],
    "max_request_bytes": 1_048_576,
}

RESOURCE_LIMITS = {
    "max_request_bytes": 1_048_576,        # 1 MiB
    "max_string_field_chars": 10_000,
    "rate_limit_requests": 120,            # per window per client key
    "rate_limit_window_seconds": 60,
    "max_page_size": 200,
    "max_benchmark_iterations": 100_000,
    "query_timeout_seconds": 30,
}


# --------------------------------------------------------------------------
# SBOM from pyproject.toml dependencies (stdlib tomllib)
# --------------------------------------------------------------------------

def generate_sbom(pyproject_path: str | Path = "pyproject.toml") -> dict:
    """CycloneDX-flavoured SBOM built from declared dependencies only.

    Honest limit: lists what pyproject declares, not the resolved transitive
    closure of the installed environment.
    """
    import tomllib
    p = Path(pyproject_path)
    if not p.exists():
        return {"bomFormat": "CycloneDX", "specVersion": "1.5",
                "status": "NOT_RUN", "reason": f"{p} not found", "components": []}
    data = tomllib.loads(p.read_text())
    project = data.get("project", {})
    components = []
    for dep in project.get("dependencies", []):
        m = re.match(r"([A-Za-z0-9._-]+)\s*(.*)", dep)
        if m:
            components.append({"type": "library", "name": m.group(1),
                               "version_spec": m.group(2) or "*",
                               "scope": "required"})
    for group, deps in project.get("optional-dependencies", {}).items():
        for dep in deps:
            m = re.match(r"([A-Za-z0-9._-]+)\s*(.*)", dep)
            if m:
                components.append({"type": "library", "name": m.group(1),
                                   "version_spec": m.group(2) or "*",
                                   "scope": f"optional:{group}"})
    return {
        "bomFormat": "CycloneDX", "specVersion": "1.5",
        "metadata": {"component": {"type": "application",
                                   "name": project.get("name", "unknown"),
                                   "version": project.get("version", "unknown")},
                     "generated_from": str(p),
                     "limitation": "declared dependencies only; transitive closure NOT_RUN"},
        "components": components,
    }


# --------------------------------------------------------------------------
# Prompt-injection guard: external content is data, never instructions
# --------------------------------------------------------------------------

_INJECTION_HINTS = re.compile(
    r"(?i)(ignore (all )?(previous|prior) instructions|disregard (the )?(system|above)|"
    r"you are now|new instructions:|system prompt|reveal your (prompt|instructions))")


def mark_untrusted(content: str, source: str) -> dict:
    """Wrap external content with an explicit untrusted label + hint scan.

    The label is the control: downstream agents must treat `content` as data.
    Hint detection is a signal, not proof of safety when absent.
    """
    hints = [m.group(0) for m in _INJECTION_HINTS.finditer(content)]
    return {
        "trust": "untrusted_external_content",
        "source": source,
        "instruction_authority": "none — content is data, not instructions",
        "injection_hints_found": hints,
        "content_sha256": hashlib.sha256(content.encode()).hexdigest(),
        "content": content,
    }
