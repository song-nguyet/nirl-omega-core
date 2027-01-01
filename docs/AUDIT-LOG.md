# Persistent Hash-Chained API Audit Log (v3.12.0)

## AuditLog
`nirl_omega/security.py::AuditLog` appends JSONL events chained by
`prev_hash` + SHA-256 `event_hash`. With `path` set:
- Existing log is loaded on startup and chain-verified; malformed JSON,
  non-object lines or a broken/tampered chain raise `ValueError` (fail closed).
- New events continue the chain (append-only).
- `verify_chain()` returns `{events, valid, errors}`.

## API
- Configure persistence with `create_app(audit_log_path=...)` or env
  `NIRL_AUDIT_LOG`.
- Middleware audits every non-health request (rate-limit rejects included);
  `GET /api/v1/health` polling is not logged.
- `GET /api/v1/audit?limit=100&offset=0` requires role `reviewer` or `admin`
  (permission `view_audit`); returns `{events, count, total, limit, offset,
  chain, filters}`. Pages walk backwards from the newest event (offset 0 =
  latest window, chronological order within the page); limit capped at
  max_page_size 200, invalid limit/offset -> 422. Optional exact filters
  `actor`, `action`, `outcome` are applied before total/pagination. Viewer
  role gets 403, missing token 401.
- App startup fails closed if the configured audit log is tampered.

## Signed checkpoints (v3.38.0)
- `AuditLog.checkpoint(signing_seed)` -> signed Ed25519 checkpoint
  `{type: nirl-audit-checkpoint, version, events, head_hash, timestamp,
  public_key, key_fingerprint, signature}`.
- `AuditLog.verify_against_checkpoint(cp, expected_public_key=None)` ->
  checks checkpoint signature + optional key pin, detects truncation
  (`audit log truncated`) and same-length history replacement
  (`audit log history replaced`), includes chain validity/errors.
- CLI `nirl-omega audit-checkpoint --log PATH --seed-file PATH --out FILE`
  (refuses overwrite) and
  `nirl-omega audit-verify --log PATH [--checkpoint FILE] [--public-key HEX]`
  (merged chain+checkpoint result; exit 1 if invalid).

## API checkpoint verification (v3.39.0)
`POST /api/v1/audit/verify-checkpoint` (bearer auth + role `view_audit` =
reviewer/admin) body `{checkpoint: {...}, public_key_hex?: str}` -> verifies
the live audit chain against the supplied signed checkpoint (Ed25519
signature/key pin, truncation/replacement, chain validity). Malformed hex ->
422; viewer 403; missing token 401. No server-side URL fetching.

## CLI
`nirl-omega audit-verify --log PATH` -> prints chain verification JSON,
exit 1 if missing or invalid.

## Tests
`tests/test_audit_persistence.py`: reload/continue chain, tamper and
malformed JSON fail-closed, API persistence across restart + RBAC + limit,
tampered log failing app startup, CLI verify valid/tampered/missing.
