# Ledger Records API (v3.35.0)

`GET /api/v1/ledger/records` — read-only, paginated view of the configured
evidence ledger JSONL (bearer auth).

## Query params
- `limit` default 50, `offset` default 0 (pagination contract: limit >= 1,
  offset >= 0, limit capped at max_page_size 200; invalid -> 422).
- `status`: PASS / FAIL / INCONCLUSIVE / NOT_RUN / NOT_TESTABLE_YET /
  INVALID_RUN (invalid -> 422).
- `evidence_level`: E0..E4 (invalid -> 422).
- `claim_id`: exact match filter.
- `full`: false (default) returns summary fields only
  (experiment_id, claim_id, status, evidence_level, record_hash, prev_hash,
  timestamp, signing_mode, reviewer); true returns full records including
  raw_result.

## Single record
`GET /api/v1/ledger/records/{record_hash}` returns the full record for a
64-char hex hash; malformed hash -> 422, not found / missing ledger -> 404.

## Response
`{records, count, total, limit, offset, filters}`. Missing ledger file ->
404; unreadable ledger -> 422 generic error.

## Tests
`tests/test_ledger_records_api.py`: list/summary, pagination, status/level/
claim filters, full detail, invalid params, auth, missing ledger.
