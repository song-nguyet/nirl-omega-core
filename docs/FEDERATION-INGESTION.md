# Federation Ingestion Cache + Offline Replay (v3.15.0)

`nirl_omega/ingestion.py::IngestionStore` stores federation connector fetch
records with a hash-sealed envelope and supports verified offline replay.

## Integrity model
- `record_sha256` = sha256 over canonical JSON of the fetched record.
- `entry_sha256` = sha256 over canonical envelope excluding itself
  (ingest_id, connector, ingested_at, record, record_sha256).
- `verify_entry(entry)` recomputes both and reports errors;
  `verify_all(connector=None)` checks all stored entries.
- `replay_offline(entry)` verifies first and FAILS CLOSED (ValueError) on
  tampered entries; returns the original record labelled
  `replayed_offline: true`, `integrity_verified: true` with note
  "NOT a fresh network fetch".

## Persistence
With `db_path` the store uses DurableStore `runtime_state` namespace
`ingestion`; without it the store is in-memory only. Entries returned to
callers are deep copies; external mutation cannot alter stored data.

## CLI
- `nirl-omega ingest --connector NAME [--db PATH]` (real federation fetch)
  or `--input record.json` (import an existing fetched record offline)
- `nirl-omega ingest-list [--db PATH] [--connector NAME]`
- `nirl-omega ingest-verify [--db PATH]` (exit 1 if any invalid)
- `nirl-omega ingest-replay --id INGEST_ID [--db PATH]`

## API (bearer auth)
- `GET /api/v1/ingestion?connector=`
- `GET /api/v1/ingestion/{ingest_id}` (entry + verification)
- `GET /api/v1/ingestion/{ingest_id}/replay` (verified offline replay)

## Tests
`tests/test_ingestion.py`: hash seal + tamper/meta tamper detection, replay
labels, durable persistence/filtering, CLI commands, API endpoints + auth/404.
