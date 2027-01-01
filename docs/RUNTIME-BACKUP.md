# Runtime SQLite Backup/Restore CLI (v3.26.0)

The DurableStore SQLite runtime database (fabric, memory, workflows, world
models, kalman, observatory, ingestion, review cases, campaigns) can be
inspected and backed up from the CLI.

## Commands
- `nirl-omega runtime-info --db PATH` — prints `integrity` (PRAGMA
  integrity_check + schema_version 2), counts of fabric nodes/edges, memory
  records, and `states` = per-namespace runtime_state counts.
- `nirl-omega runtime-backup --db PATH --out FILE` — runs SQLite backup API,
  returns `{backup, sha256, bytes, integrity}`; refuses to overwrite an
  existing output file.
- `nirl-omega runtime-restore --backup FILE --db PATH` — verifies backup
  integrity (fails closed on corrupt/non-SQLite file), restores to a NEW
  path (refuses overwrite), returns restored `{db, integrity, schema_version}`.

All commands print JSON to stdout, errors as JSON to stderr, exit code 1 on
failure (missing files, corrupt backup, overwrite refusal).

## JSON export/import (v3.28.0)
- `nirl-omega runtime-export --db PATH --out FILE` — writes a JSON payload
  with nodes, edges, memory, and ALL runtime_state rows (workflows, world
  models, kalman, observatory, ingestion, review_case, claim, campaign)
  plus a SHA-256 checksum covering all four lists. Refuses to overwrite.
- `nirl-omega runtime-import --input FILE --db NEW_PATH` — refuses existing
  destination; verifies checksum (legacy nodes/edges/memory-only checksums
  accepted) and imports nodes/edges/memory + runtime_state; on failure removes
  a newly-created destination file.

## Honest scope
Single-node SQLite backup via the SQLite backup API; no off-host replication
or automated scheduling (NOT_RUN). Audit logs and evidence ledgers are
separate hash-chained files with their own backup/anchor guidance.

## Tests
`tests/test_runtime_cli.py`: info counts/integrity, backup refuses overwrite/
missing db, restore roundtrip preserves nodes/memory/states + schema v2,
refuses overwrite, corrupt/missing backup fail closed.
