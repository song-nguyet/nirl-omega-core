# Durable Runtime State (v3.5.0)

Before v3.5.0 only Knowledge Fabric and Scientific Memory persisted to
SQLite; workflows, World Model v0 instances and the Civilization Observatory
were lost on API restart. v3.5.0 adds versioned generic state persistence.

## DurableStore schema v2
`runtime_state(namespace, item_id, payload JSON, version, updated_at)` with
primary key `(namespace, item_id)` plus index on namespace. Every save bumps
`version`, updates `updated_at`, and appends a `runtime_state` history row.
Methods:
- `save_state(namespace, item_id, payload, expected_version=None)` —
  optimistic concurrency (`ConflictError` on stale expected_version).
- `get_state(namespace, item_id)` -> payload/version/updated_at or None.
- `all_state(namespace)` -> list ordered by item_id.

## Serialization
- `ResearchProject.to_dict()` / `from_dict()` — preserves project_id, title,
  proposer, step_index, hash-chained versions; rejects out-of-range steps and
  invalid history.
- `WorldModel.to_state()` / `from_state()` — preserves model_id, name, mean,
  var, hash-chained history; rejects state mismatch or invalid history.
- `CivilizationObservatory.to_state()` / `from_state()` — preserves indicators
  and per-year observations (year keys restored as int).

## API persistence
When `create_app(fabric_db_path=...)` (or `NIRL_FABRIC_DB_PATH`) is used:
- Startup loads persisted workflows (`workflow` namespace), world models
  (`world_model`), observatory (`observatory`/`main`).
- Every create/advance/predict/observe/indicator/observation mutation saves.
- Without `fabric_db_path`, state stays in-memory only (explicitly
  documented; test covers non-persistence).

Covered by `tests/test_durable_runtime.py`: state KV versioning/conflicts/
history, serialization roundtrips, API restart persistence incl. continuation
after restart, and in-memory behavior without db path.
