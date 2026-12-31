# G1 Evidence Bundle (v1.0) — v3.4.0

Implements the evidence export surface defined in
`docs/g0/INTERFACE-CONTRACT.md` as a self-contained module
`nirl_omega/bundle.py`.

## Envelope record (one JSON object per JSONL line)
- `schema_version`: `"1.0"` (consumers reject unknown major versions; 1.x
  accepted only if signature/hash match)
- `bundle_id`, `sequence` (0..n-1), `producer`, `exported_at`
- `claim_id`, `experiment_id`, `status`, `evidence_level` (copied from evidence)
- `source_record_hash` (source ledger record_hash or sha256 of evidence)
- `evidence`: the full original evidence record
- `evidence_sha256`: sha256 over canonical JSON of `evidence`
- `prev_hash`: previous line's `bundle_record_hash` (genesis `0`*64)
- `bundle_record_hash`: sha256 over canonical envelope body excluding
  hash/signature/public_key/key_fingerprint
- `signature`: Ed25519 over `bundle_record_hash` bytes (hex)
- `public_key`, `key_fingerprint`

## Verification (`verify_bundle`)
Rejects: empty/non-list, missing fields, unsigned records, unknown major
schema, bad/missing bundle_id, non-contiguous sequence, prev_hash mismatch
(deleted/replaced/reordered), evidence_sha256 mismatch (tampered evidence),
bundle_record_hash mismatch, invalid signature, malformed key/signature,
signer outside pinned `expected_public_key` / `trusted_public_keys`.
Limitation (documented): truncating the tail of a consistently-signed
bundle is only detectable against an externally anchored checkpoint.

## Import (`import_bundle`)
- Verifies first; an invalid bundle imports nothing (fail closed).
- Idempotent: records with an already-imported `bundle_record_hash` are
  skipped.
- Strips source ledger envelope fields, appends to the target strict Ledger
  with `source_bundle_id`, `source_bundle_record_hash`, `source_bundle_sequence`,
  `source_ledger_record_hash`, `imported_at` metadata.
- Target ledger remains strict-verifiable under its own signing key.

## CLI
- `nirl-omega bundle-export --ledger PATH --seed PATH --out PATH [--producer NAME]`
- `nirl-omega bundle-verify --bundle PATH [--public-key HEX]`
- `nirl-omega bundle-import --bundle PATH --ledger PATH --seed PATH [--public-key HEX]`
Exit code 1 on any failure; failures print JSON to stderr.

## API
`POST /api/v1/bundles/verify` (bearer auth) body:
`{"records": [...], "public_key_hex": "..."}` (optional pin) -> verify result.
Server never receives signing seeds via this endpoint; export/import with
keys stays CLI/local.

## Tests
`tests/test_bundle.py`: roundtrip/chain, tamper/reorder/unsigned/bad schema/
wrong-key/mixed bundle_id rejection, idempotent import, input validation,
CLI roundtrip + tamper exit code, API verify auth/pin/tamper.
