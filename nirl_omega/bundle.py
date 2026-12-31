"""Versioned signed evidence bundle (Core <-> Research Lab interface, v1).

JSONL, one envelope record per line. Every line carries schema_version,
bundle_id, sequence, producer, evidence metadata, a sha256 of the evidence
payload, prev_hash chain (`0`*64 genesis), bundle_record_hash over the
canonical envelope body, and an Ed25519 signature by the exporter key.
Consumers reject unknown major schema versions, unsigned/malformed records,
hash/signature mismatches, reordering/deletion inside the chain, and
signers outside the pinned trusted key set. As with the ledger, truncating
the tail is only detectable against an externally anchored checkpoint.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from . import ed25519
from .ledger import canonical, key_fingerprint, public_key_of, sha256_hex

BUNDLE_SCHEMA_VERSION = "1.0"
BUNDLE_SUPPORTED_MAJOR = "1"
GENESIS = "0" * 64
_ENVELOPE = ("bundle_record_hash", "signature", "public_key", "key_fingerprint")
_REQUIRED = ("schema_version", "bundle_id", "sequence", "producer",
             "evidence", "evidence_sha256", "prev_hash",
             "bundle_record_hash", "signature", "public_key")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _bundle_hash_body(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if k not in _ENVELOPE}


def export_bundle(records: list[dict], signing_seed: bytes,
                  producer: str = "nirl-omega-core") -> list[dict]:
    """Wrap evidence records into a signed, hash-chained bundle."""
    if not isinstance(records, list) or not records:
        raise ValueError("bundle requires a non-empty list of evidence records")
    if not producer or not isinstance(producer, str):
        raise ValueError("producer required")
    public_key = public_key_of(signing_seed)  # validates seed length
    bundle_id = f"bdl-{uuid.uuid4().hex[:16]}"
    exported_at = _now()
    out: list[dict] = []
    prev = GENESIS
    for i, evidence in enumerate(records):
        if not isinstance(evidence, dict):
            raise TypeError(f"record {i} must be an evidence dict")
        ev = dict(evidence)
        ev_sha = sha256_hex(canonical(ev))
        source_hash = ev.get("record_hash")
        if not isinstance(source_hash, str) or not source_hash:
            source_hash = ev_sha
        rec = {
            "schema_version": BUNDLE_SCHEMA_VERSION,
            "bundle_id": bundle_id,
            "sequence": i,
            "producer": producer,
            "exported_at": exported_at,
            "claim_id": ev.get("claim_id"),
            "experiment_id": ev.get("experiment_id"),
            "status": ev.get("status"),
            "evidence_level": ev.get("evidence_level"),
            "source_record_hash": source_hash,
            "evidence": ev,
            "evidence_sha256": ev_sha,
            "prev_hash": prev,
        }
        rec_hash = sha256_hex(canonical(_bundle_hash_body(rec)))
        rec["bundle_record_hash"] = rec_hash
        rec["signature"] = ed25519.sign(
            signing_seed, bytes.fromhex(rec_hash)).hex()
        rec["public_key"] = public_key.hex()
        rec["key_fingerprint"] = key_fingerprint(public_key)
        out.append(rec)
        prev = rec_hash
    return out


def verify_bundle(records: list[dict],
                  expected_public_key: bytes | None = None,
                  trusted_public_keys: list[bytes] | None = None) -> dict:
    """Verify envelope schema, hash chain, evidence checksums and signatures."""
    trusted = set()
    if expected_public_key:
        trusted.add(bytes(expected_public_key))
    for k in trusted_public_keys or []:
        trusted.add(bytes(k))
    errors: list[str] = []
    if not isinstance(records, list) or not records:
        return {"valid": False, "errors": ["empty bundle"], "records": 0,
                "head_hash": GENESIS, "bundle_id": None, "schema_version": None,
                "key_fingerprints": []}
    bundle_id = None
    schema_version = None
    fingerprints: list[str] = []
    prev = GENESIS
    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            errors.append(f"record {i}: not an object")
            continue
        missing = [k for k in _REQUIRED if k not in rec]
        if missing:
            if "signature" in missing:
                errors.append(f"record {i}: unsigned record rejected in strict bundle mode")
            else:
                errors.append(f"record {i}: missing required fields {missing}")
        sv = rec.get("schema_version")
        if not isinstance(sv, str) or not sv:
            errors.append(f"record {i}: missing/invalid schema_version")
        else:
            major = sv.split(".")[0]
            if major != BUNDLE_SUPPORTED_MAJOR:
                errors.append(
                    f"record {i}: unsupported schema_version {sv!r} "
                    f"(major {BUNDLE_SUPPORTED_MAJOR} supported)")
            if schema_version is None:
                schema_version = sv
        if bundle_id is None:
            bundle_id = rec.get("bundle_id")
        elif rec.get("bundle_id") != bundle_id:
            errors.append(f"record {i}: bundle_id mismatch")
        if not isinstance(bundle_id, str) or not bundle_id:
            errors.append(f"record {i}: missing/invalid bundle_id")
        seq = rec.get("sequence")
        if isinstance(seq, bool) or not isinstance(seq, int) or seq != i:
            errors.append(f"record {i}: sequence mismatch")
        if not rec.get("producer"):
            errors.append(f"record {i}: missing producer")
        if rec.get("prev_hash") != prev:
            errors.append(f"record {i}: prev_hash mismatch (chain broken: "
                          "record deleted, replaced or reordered)")
        ev = rec.get("evidence")
        if not isinstance(ev, dict):
            errors.append(f"record {i}: evidence must be an object")
        else:
            ev_sha = sha256_hex(canonical(ev))
            if rec.get("evidence_sha256") != ev_sha:
                errors.append(f"record {i}: evidence_sha256 mismatch (evidence altered)")
            src = rec.get("source_record_hash")
            if isinstance(ev.get("record_hash"), str) and ev["record_hash"] != src:
                errors.append(f"record {i}: source_record_hash mismatch")
        recomputed = sha256_hex(canonical(_bundle_hash_body(rec)))
        if rec.get("bundle_record_hash") != recomputed:
            errors.append(f"record {i}: bundle_record_hash mismatch (content altered)")
        sig, pk_hex = rec.get("signature"), rec.get("public_key")
        if not sig or not pk_hex:
            if "signature" not in missing:
                errors.append(f"record {i}: unsigned record rejected in strict bundle mode")
        else:
            try:
                pk = bytes.fromhex(pk_hex)
                if trusted and pk not in trusted:
                    errors.append(f"record {i}: unexpected public key "
                                  f"(fingerprint {key_fingerprint(pk)})")
                fp = key_fingerprint(pk)
                if fp not in fingerprints:
                    fingerprints.append(fp)
                if not ed25519.verify(pk, bytes.fromhex(rec["bundle_record_hash"]),
                                      bytes.fromhex(sig)):
                    errors.append(f"record {i}: signature invalid")
            except (ValueError, KeyError) as exc:
                errors.append(f"record {i}: malformed signature/key ({exc})")
        prev = rec.get("bundle_record_hash", prev)
    head = records[-1].get("bundle_record_hash", GENESIS) \
        if isinstance(records[-1], dict) else GENESIS
    return {"valid": not errors, "errors": errors, "records": len(records),
            "head_hash": head, "bundle_id": bundle_id,
            "schema_version": schema_version, "key_fingerprints": fingerprints}


def write_bundle(path: str | Path, records: list[dict]) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return p


def read_bundle(path: str | Path) -> list[dict]:
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"bundle file not found: {p}")
    out: list[dict] = []
    for i, line in enumerate(p.read_text(encoding="utf-8").splitlines()):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError as exc:
            raise ValueError(f"bundle line {i + 1}: invalid JSON ({exc})") from exc
        if not isinstance(obj, dict):
            raise TypeError(f"bundle line {i + 1}: not a JSON object")
        out.append(obj)
    return out


def import_bundle(records: list[dict], ledger,
                  expected_public_key: bytes | None = None,
                  trusted_public_keys: list[bytes] | None = None) -> dict:
    """Verify a bundle then append its evidence to a strict target ledger.

    Import is idempotent: records whose bundle_record_hash was already
    imported are skipped. Invalid bundles import nothing (fail closed).
    Source ledger envelope fields are stripped; the original record hash is
    preserved as ``source_ledger_record_hash`` together with bundle metadata.
    """
    verified = verify_bundle(records, expected_public_key=expected_public_key,
                             trusted_public_keys=trusted_public_keys)
    if not verified["valid"]:
        return {"valid": False, "imported": 0, "skipped": 0,
                "errors": verified["errors"], "ledger_head": ledger.head_hash()}
    seen = {r.get("source_bundle_record_hash")
            for r in ledger.records()
            if r.get("source_bundle_record_hash")}
    imported = 0
    skipped = 0
    strip = ("record_hash", "signature", "public_key", "key_fingerprint",
             "prev_hash", "signing_mode")
    for rec in records:
        bhash = rec["bundle_record_hash"]
        if bhash in seen:
            skipped += 1
            continue
        new_rec = {k: v for k, v in rec["evidence"].items() if k not in strip}
        new_rec["source_bundle_id"] = rec["bundle_id"]
        new_rec["source_bundle_record_hash"] = bhash
        new_rec["source_bundle_sequence"] = rec["sequence"]
        new_rec["source_ledger_record_hash"] = rec.get("source_record_hash")
        new_rec["imported_at"] = _now()
        ledger.append(new_rec)
        seen.add(bhash)
        imported += 1
    return {"valid": True, "imported": imported, "skipped": skipped,
            "errors": [], "ledger_head": ledger.head_hash(),
            "bundle_id": verified["bundle_id"], "records": len(records)}
