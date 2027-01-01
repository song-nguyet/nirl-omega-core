"""Evidence Ledger: append-only JSONL, SHA-256 hash chain + Ed25519 signatures.

G0-3 strict signed mode (default): appending REQUIRES a signing seed.
Unsigned records are possible only with the explicit ``allow_unsigned=True``
test flag, and every such record is marked ``signing_mode="unsigned-test"``
so it can never be mistaken for signed evidence. Verification in strict
mode (default) rejects unsigned, badly-signed, edited, deleted, replaced
or reordered records. Sole exception: pre-G0-3 legacy unsigned records
covered by a signed migration checkpoint (see create_migration_checkpoint)
that pins every covered record_hash; the checkpoint attests the records
are unchanged since the migration date, NOT that they were authentic when
originally written unsigned.

IMPORTANT: hash chaining alone does NOT prevent tampering if an attacker
can rewrite the entire ledger and recompute hashes. Defence in depth:
(1) every record Ed25519-signed with a key kept outside the repo,
(2) ``verify(expected_public_key=...)`` pins the signer identity,
(3) signed checkpoints/anchors (head hash + record count) exported to an
external anchor sink detect truncation / wholesale replacement even when
the replacement chain is internally consistent. A local hash chain is
tamper-evident, not tamper-proof.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import secrets
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Protocol

from . import ed25519

REQUIRED_FIELDS = ["experiment_id", "claim_id", "repository", "commit_sha", "source_hash",
    "environment", "hardware", "software_versions", "dataset_hash", "model_hash", "command",
    "random_seed", "timestamp", "raw_result", "log_hash", "evidence_level", "status",
    "reviewer", "limitations"]
STATUSES = {"PASS", "FAIL", "INCONCLUSIVE", "NOT_RUN", "NOT_TESTABLE_YET", "INVALID_RUN"}
LEVELS = {"E0", "E1", "E2", "E3", "E4"}
SEED_BYTES = 32


class LedgerError(ValueError):
    """Raised when strict-mode rules would be violated (fail closed)."""


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def environment_info():
    return {"platform": platform.platform(), "python": sys.version.split()[0],
            "machine": platform.machine(), "cpu_count": os.cpu_count()}


# ---------------------------------------------------------------- key mgmt
def generate_seed() -> bytes:
    """New random 32-byte Ed25519 signing seed. Store outside the repo."""
    return secrets.token_bytes(SEED_BYTES)


def public_key_of(seed: bytes) -> bytes:
    _validate_seed(seed)
    return ed25519.keypair_from_seed(seed)[1]


def key_fingerprint(public_key: bytes) -> str:
    return sha256_hex(public_key)[:16]


def _validate_seed(seed) -> None:
    if not isinstance(seed, (bytes, bytearray)) or len(seed) != SEED_BYTES:
        raise LedgerError(f"signing seed must be exactly {SEED_BYTES} bytes")


def save_seed_file(path, seed: bytes, overwrite: bool = False) -> Path:
    """Write seed hex to a 0600 file; refuses overwrite unless explicit."""
    _validate_seed(seed)
    p = Path(path)
    if p.exists() and not overwrite:
        raise LedgerError(f"seed file exists, refusing overwrite: {p}")
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, (bytes(seed).hex() + "\n").encode())
    finally:
        os.close(fd)
    os.chmod(p, 0o600)
    return p


def load_seed_file(path, require_private: bool = True) -> bytes:
    """Load seed hex; fail closed if the file is group/world-readable."""
    p = Path(path)
    if require_private and os.name == "posix":
        mode = stat.S_IMODE(p.stat().st_mode)
        if mode & 0o077:
            raise LedgerError(
                f"seed file {p} is group/world-accessible (mode {oct(mode)}); "
                "chmod 600 it or pass require_private=False explicitly")
    seed = bytes.fromhex(p.read_text().strip())
    _validate_seed(seed)
    return seed


# ------------------------------------------------------- external anchoring
class AnchorSink(Protocol):
    """External anchoring interface: publish a signed checkpoint somewhere
    the ledger writer cannot silently rewrite (other host, transparency
    log, signed git tag, ...). Implementations must not be the ledger file
    itself."""

    def publish(self, checkpoint: dict) -> dict: ...
    def fetch_latest(self) -> dict | None: ...


class FileAnchorSink:
    """Anchor sink writing checkpoints to a separate append-only JSONL file.

    Honest scope: a file on the same host only helps if it is copied /
    backed up externally; it is an interface implementation, not proof of
    external anchoring by itself.
    """

    def __init__(self, path):
        self.path = Path(path)

    def publish(self, checkpoint: dict) -> dict:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as fh:
            fh.write(json.dumps(checkpoint, ensure_ascii=False) + "\n")
        return checkpoint

    def fetch_latest(self) -> dict | None:
        if not self.path.exists():
            return None
        lines = [l for l in self.path.read_text().splitlines() if l.strip()]
        return json.loads(lines[-1]) if lines else None


class HttpAnchorSink:
    """Publish signed checkpoints to an external HTTPS anchor endpoint.

    Contract: POST ``base_url`` with the checkpoint JSON; GET
    ``base_url + "/latest"`` returns the newest checkpoint JSON. The
    bearer token (when given) is read from ``token`` or the
    ``NIRL_ANCHOR_TOKEN`` environment variable and is never logged or put
    into exception messages. Plain HTTP is refused except for loopback
    hosts (local development/tests) so checkpoints do not travel in clear.
    Network/HTTP failures fail closed with ``LedgerError``.
    """

    def __init__(self, base_url: str, token: str | None = None,
                 timeout: float = 10.0):
        parsed = urllib.parse.urlparse(base_url)
        loopback = parsed.hostname in ("127.0.0.1", "localhost", "::1")
        if parsed.scheme != "https" and not (parsed.scheme == "http" and loopback):
            raise LedgerError(
                "HttpAnchorSink requires https:// (plain http allowed only for loopback)")
        if not parsed.netloc:
            raise LedgerError("HttpAnchorSink requires an absolute URL")
        self.url = base_url.rstrip("/")
        self._token = token if token is not None else os.environ.get("NIRL_ANCHOR_TOKEN")
        self.timeout = timeout

    def __repr__(self) -> str:  # never expose token
        return f"HttpAnchorSink(url={self.url!r})"

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _request(self, req: urllib.request.Request) -> dict:
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # nosec B310 - scheme/host guard in __init__
                if resp.status < 200 or resp.status >= 300:
                    raise LedgerError(f"anchor endpoint returned HTTP {resp.status}")
                payload = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raise LedgerError(f"anchor endpoint returned HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise LedgerError(f"anchor endpoint unreachable: {exc.reason}") from exc
        try:
            data = json.loads(payload)
        except ValueError as exc:
            raise LedgerError("anchor endpoint returned invalid JSON") from exc
        if not isinstance(data, dict):
            raise LedgerError("anchor endpoint returned non-object JSON")
        return data

    def publish(self, checkpoint: dict) -> dict:
        body = json.dumps(checkpoint, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(self.url, data=body, headers=self._headers(),
                                     method="POST")
        return self._request(req)

    def fetch_latest(self) -> dict | None:
        req = urllib.request.Request(self.url + "/latest", headers=self._headers(),
                                     method="GET")
        try:
            return self._request(req)
        except LedgerError as exc:
            if "HTTP 404" in str(exc):
                return None
            raise


# ------------------------------------------------- legacy migration (G0 fix)
MIGRATION_CHECKPOINT_TYPE = "nirl-ledger-migration-checkpoint"


def create_migration_checkpoint(ledger_path, signing_seed: bytes,
                                provenance: str) -> dict:
    """Sign a checkpoint pinning every current record_hash of a ledger
    whose early records predate strict signing (unsigned legacy records).

    History is NOT rewritten: the original unsigned records stay as-is.
    The signature attests only that these exact record hashes existed at
    migration time; it cannot retroactively prove the unsigned records
    were authentic when first written. Records appended after migration
    must be strict-signed as usual.
    """
    _validate_seed(signing_seed)
    recs = Ledger(ledger_path).records()
    if not recs:
        raise LedgerError("migration checkpoint over an empty ledger is meaningless")
    pk = public_key_of(signing_seed)
    cp = {"type": MIGRATION_CHECKPOINT_TYPE, "version": 1,
          "ledger": Path(ledger_path).name,
          "records": len(recs),
          "head_hash": recs[-1]["record_hash"],
          "record_hashes": [r["record_hash"] for r in recs],
          "legacy_unsigned_records": sum(
              1 for r in recs if not r.get("signature")),
          "migrated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
          "provenance": provenance,
          "attests": "record hashes unchanged since migrated_at; does NOT "
                     "retroactively authenticate originally-unsigned records",
          "signing_mode": "strict-signed",
          "public_key": pk.hex(), "key_fingerprint": key_fingerprint(pk)}
    cp["signature"] = ed25519.sign(signing_seed, canonical(
        {k: v for k, v in cp.items()
         if k not in ("signature", "public_key", "key_fingerprint")})).hex()
    return cp


def _validate_migration_checkpoint(cp: dict, trusted: set) -> list:
    """Return error strings; empty means the checkpoint signature is valid
    and (when keys are pinned) the signer is trusted."""
    errors = []
    if cp.get("type") != MIGRATION_CHECKPOINT_TYPE:
        return [f"migration checkpoint: unexpected type {cp.get('type')!r}"]
    sig, pk_hex = cp.get("signature"), cp.get("public_key")
    if not sig or not pk_hex:
        return ["migration checkpoint unsigned, rejected in strict mode"]
    try:
        pk = bytes.fromhex(pk_hex)
        if trusted and pk not in trusted:
            errors.append("migration checkpoint signer != pinned public key "
                          f"(fingerprint {key_fingerprint(pk)})")
        body = {k: v for k, v in cp.items()
                if k not in ("signature", "public_key", "key_fingerprint")}
        if not ed25519.verify(pk, canonical(body), bytes.fromhex(sig)):
            errors.append("migration checkpoint signature invalid")
    except (ValueError, KeyError) as exc:
        errors.append(f"migration checkpoint malformed ({exc})")
    if cp.get("records") != len(cp.get("record_hashes") or []):
        errors.append("migration checkpoint records != len(record_hashes)")
    return errors


class Ledger:
    """Append-only evidence ledger.

    strict=True (default): append requires ``signing_seed``; verify rejects
    unsigned records. allow_unsigned=True is the explicit test-only escape
    hatch and is incompatible with strict=True.
    """

    def __init__(self, path, signing_seed: bytes | None = None,
                 strict: bool = True, allow_unsigned: bool = False):
        if strict and allow_unsigned:
            raise LedgerError("strict=True and allow_unsigned=True are incompatible; "
                              "unsigned mode is an explicit non-strict test mode")
        if signing_seed is not None:
            _validate_seed(signing_seed)
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.seed = bytes(signing_seed) if signing_seed else None
        self.strict = strict
        self.allow_unsigned = allow_unsigned
        self.public_key = ed25519.keypair_from_seed(self.seed)[1] if self.seed else None

    # ------------------------------------------------------------ reading
    def records(self):
        if not self.path.exists():
            return []
        return [json.loads(l) for l in self.path.read_text().splitlines() if l.strip()]

    def head_hash(self):
        recs = self.records()
        return recs[-1]["record_hash"] if recs else "0" * 64

    def __len__(self):
        return len(self.records())

    def __iter__(self):
        return iter(self.records())

    # ------------------------------------------------------------ writing
    def append(self, record: dict) -> dict:
        if self.seed is None and not self.allow_unsigned:
            raise LedgerError(
                "strict signed mode: signing_seed is required to append evidence; "
                "pass allow_unsigned=True only in explicit tests")
        rec = dict(record)
        rec.setdefault("experiment_id", uuid.uuid4().hex[:16])
        rec.setdefault("timestamp", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        rec.setdefault("environment", environment_info())
        rec.setdefault("hardware", platform.processor() or platform.machine())
        rec.setdefault("software_versions", {"python": sys.version.split()[0]})
        for f in REQUIRED_FIELDS:
            rec.setdefault(f, None)
        if rec["status"] not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        if rec["evidence_level"] not in LEVELS:
            raise ValueError(f"evidence_level must be one of {LEVELS}")
        if rec["status"] == "PASS" and not rec.get("raw_result"):
            raise ValueError("PASS requires an actually-run raw_result (spec rule)")
        rec["prev_hash"] = self.head_hash()
        rec["signing_mode"] = "strict-signed" if self.seed else "unsigned-test"
        body = {k: v for k, v in rec.items()
                if k not in ("record_hash", "signature", "public_key")}
        rec["record_hash"] = sha256_hex(canonical(body))
        if self.seed:
            rec["signature"] = ed25519.sign(
                self.seed, bytes.fromhex(rec["record_hash"])).hex()
            rec["public_key"] = self.public_key.hex() if self.public_key else None
            rec["key_fingerprint"] = key_fingerprint(self.public_key)  # type: ignore[arg-type]
        with self.path.open("a") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    def append_record(self, record: dict) -> dict:
        return self.append(record)

    # ------------------------------------------------------- verification
    def _discover_migration_checkpoint(self) -> dict | None:
        """Find evidence/checkpoints/migration-*.json beside the ledger
        (ledger at evidence/ledger/ledger.jsonl). Returns None if absent;
        a malformed file raises so strict verify fails closed."""
        cp_dir = self.path.parent.parent / "checkpoints"
        if not cp_dir.is_dir():
            return None
        for f in sorted(cp_dir.glob("migration-*.json")):
            return json.loads(f.read_text(encoding="utf-8"))
        return None

    def verify(self, expected_public_key: bytes | None = None,
               trusted_public_keys: list[bytes] | None = None,
               strict: bool | None = None,
               migration_checkpoint: dict | None | str = "auto") -> dict:
        """Verify chain + signatures. Detects edited, deleted, replaced and
        reordered records (prev_hash linkage), bad signatures, unexpected
        signer keys, and (strict) unsigned records. Truncation of the tail
        is detected by comparing against a signed checkpoint/anchor —
        see verify_against_checkpoint().

        migration_checkpoint: "auto" (default) discovers a signed
        migration-*.json checkpoint beside the ledger; a dict uses it
        directly; None disables legacy coverage. Covered legacy unsigned
        records must match the checkpoint's pinned record_hashes exactly;
        unsigned records beyond coverage, and unsigned-test records, are
        still rejected in strict mode."""
        strict = self.strict if strict is None else strict
        trusted = set()
        if expected_public_key:
            trusted.add(bytes(expected_public_key))
        for k in trusted_public_keys or []:
            trusted.add(bytes(k))
        recs = self.records()
        covered_hashes: list = []
        migration_errors: list = []
        if strict and migration_checkpoint is not None:
            cp: dict | None
            if migration_checkpoint == "auto":
                cp = self._discover_migration_checkpoint()
            elif isinstance(migration_checkpoint, dict):
                cp = migration_checkpoint
            else:
                raise LedgerError(
                    f"invalid migration_checkpoint: {migration_checkpoint!r} "
                    "(expected 'auto', a dict, or None)")
            if cp is not None:
                migration_errors = _validate_migration_checkpoint(cp, trusted)
                if not migration_errors:
                    covered_hashes = list(cp.get("record_hashes") or [])
        prev = "0" * 64
        errors = []
        for i, rec in enumerate(recs):
            if rec.get("prev_hash") != prev:
                errors.append(f"record {i}: prev_hash mismatch (chain broken: "
                              "record deleted, replaced or reordered)")
            body = {k: v for k, v in rec.items()
                    if k not in ("record_hash", "signature", "public_key",
                                  "key_fingerprint")}
            # Legacy records (pre-G0-3) have no signing_mode/key_fingerprint;
            # their hash body excluded only record_hash/signature/public_key.
            legacy_body = {k: v for k, v in rec.items()
                           if k not in ("record_hash", "signature", "public_key")}
            if sha256_hex(canonical(body)) != rec.get("record_hash") and \
                    sha256_hex(canonical(legacy_body)) != rec.get("record_hash"):
                errors.append(f"record {i}: record_hash mismatch (content altered)")
            sig, pk_hex = rec.get("signature"), rec.get("public_key")
            if strict and (not sig or not pk_hex):
                legacy_covered = (
                    i < len(covered_hashes)
                    and rec.get("record_hash") == covered_hashes[i]
                    and rec.get("signing_mode") != "unsigned-test")
                if not legacy_covered:
                    errors.append(f"record {i}: unsigned record rejected in strict mode")
            if rec.get("signing_mode") == "unsigned-test" and strict:
                errors.append(f"record {i}: unsigned-test record rejected in strict mode")
            if sig and pk_hex:
                try:
                    pk = bytes.fromhex(pk_hex)
                    if trusted and pk not in trusted:
                        errors.append(f"record {i}: unexpected public key "
                                      f"(fingerprint {key_fingerprint(pk)})")
                    if not ed25519.verify(pk, bytes.fromhex(rec["record_hash"]),
                                          bytes.fromhex(sig)):
                        errors.append(f"record {i}: signature invalid")
                except (ValueError, KeyError) as exc:
                    errors.append(f"record {i}: malformed signature/key ({exc})")
            elif sig or pk_hex:
                errors.append(f"record {i}: signature/public_key incomplete")
            prev = rec.get("record_hash", prev)
        errors = migration_errors + errors
        return {"records": len(recs), "valid": not errors, "errors": errors,
                "head_hash": prev, "strict": strict,
                "legacy_covered_records": min(len(covered_hashes), len(recs))}

    # ------------------------------------------------- checkpoint / anchor
    def checkpoint(self) -> dict:
        """Signed checkpoint over (head_hash, record_count). Publish it to
        an external AnchorSink; later truncation/replacement of the ledger
        is detectable against it."""
        if self.seed is None and not self.allow_unsigned:
            raise LedgerError("strict signed mode: signing_seed required for checkpoint")
        recs = self.records()
        cp = {"type": "nirl-ledger-checkpoint", "version": 1,
              "head_hash": recs[-1]["record_hash"] if recs else "0" * 64,
              "records": len(recs),
              "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "signing_mode": "strict-signed" if self.seed else "unsigned-test"}
        if self.seed:
            cp["public_key"] = self.public_key.hex()  # type: ignore[union-attr]
            cp["key_fingerprint"] = key_fingerprint(self.public_key)  # type: ignore[arg-type]
            cp["signature"] = ed25519.sign(
                self.seed, canonical({k: v for k, v in cp.items()
                                      if k not in ("signature", "public_key",
                                                   "key_fingerprint")})).hex()
        return cp

    def publish_anchor(self, sink: AnchorSink) -> dict:
        return sink.publish(self.checkpoint())

    def verify_against_sink(self, sink: AnchorSink,
                            expected_public_key: bytes | None = None) -> dict:
        """Fetch the latest checkpoint from an anchor sink and verify this
        ledger against it (detects tail truncation / wholesale replacement)."""
        cp = sink.fetch_latest()
        if cp is None:
            return {"valid": False,
                    "errors": ["no checkpoint available at anchor"],
                    "records": len(self.records()),
                    "head_hash": self.head_hash(),
                    "checkpoint_records": 0}
        base = self.verify(expected_public_key=expected_public_key)
        ck = self.verify_against_checkpoint(
            cp, expected_public_key=expected_public_key)
        errors = list(base["errors"])
        for err in ck["errors"]:
            tagged = f"checkpoint: {err}"
            if tagged not in errors:
                errors.append(tagged)
        base["errors"] = errors
        base["valid"] = not errors
        base["checkpoint_records"] = ck.get("checkpoint_records")
        base["checkpoint_valid"] = ck["valid"]
        return base

    def verify_against_checkpoint(self, checkpoint: dict,
                                  expected_public_key: bytes | None = None) -> dict:
        errors = []
        sig, pk_hex = checkpoint.get("signature"), checkpoint.get("public_key")
        if self.strict and (not sig or not pk_hex):
            errors.append("checkpoint unsigned, rejected in strict mode")
        if sig and pk_hex:
            pk = bytes.fromhex(pk_hex)
            if expected_public_key and pk != bytes(expected_public_key):
                errors.append("checkpoint signer != expected public key")
            body = {k: v for k, v in checkpoint.items()
                    if k not in ("signature", "public_key", "key_fingerprint")}
            if not ed25519.verify(pk, canonical(body), bytes.fromhex(sig)):
                errors.append("checkpoint signature invalid")
        recs = self.records()
        head = recs[-1]["record_hash"] if recs else "0" * 64
        if len(recs) < checkpoint.get("records", 0):
            errors.append(f"ledger truncated: {len(recs)} records < "
                          f"checkpoint {checkpoint.get('records')}")
        elif checkpoint.get("records") and \
                recs[checkpoint["records"] - 1]["record_hash"] != checkpoint["head_hash"]:
            errors.append("ledger history replaced: record at checkpoint "
                          "position does not match checkpoint head_hash")
        return {"valid": not errors, "errors": errors, "records": len(recs),
                "head_hash": head, "checkpoint_records": checkpoint.get("records")}
