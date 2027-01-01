# Integrated Research Report (v3.7.0, extended v3.21.0)

`nirl_omega/report.py` produces an audit-ready JSON + Markdown report from
real data: institutes, registries, strict ledger verification, reproducibility
reruns, durable runtime state and explicit limitations.

## `build_report(ledger_path=None, db_path=None, root=".")`
- `metadata`: repo, installed version, generated timestamp, scope note.
- `institutes`: `validate_institutes()` (31 institutes, capability counts).
- `registries`: layer/institute/scale/foundation/engine counts
  (60 logical institutes: 17 tested / 43 proposed; 30 engines tested).
- `ledger`: existence, `Ledger(...).verify()` strict result, record count,
  head hash, by status/level counters, and `reproducibility` audit:
  records whose `raw_result` has `experiment/seed/result_sha256` are rerun
  via `reproduce_record` -> REPRODUCED / NOT_REPRODUCED / NOT_RUN counts
  with per-record results.
- `protocols` (v3.21.0): `verify_protocols()` result (60 logical institutes,
  17 tested / 43 proposed, hash verification).
- `audit` (v3.21.0): `audit_log_path` chain verification (`present`,
  `verify.valid`, errors); tampered logs flagged, missing path/file labelled.
- `runtime` (when `db_path` given and file exists): fabric node/edge counts,
  memory record count, workflow count + valid hash-chain count, world model
  count + valid hash-chain count, kalman filter count + validity, observatory summary, ingestion entry count
  + verification, review-case count/valid count/level distribution,
  campaign count, claim registry count. Otherwise
  `{"present": false, ...}` (no fabricated state).
- `limitations`: E4 NOT_RUN, 43 proposed institutes, World Model v0 and
  Observatory v0 scope caveats, E1-only reproducibility, anchor caveat,
  hardware/credential NOT_RUN list.

## Rendering
- `render_markdown(report)` / `write_markdown(report, path)`: Markdown with
  Institutes / Registries / Ledger / Reproducibility / Runtime / Limitations
  sections, including the reproducibility verdict table.
- `report_json(report)`.

## CLI and API
- `nirl-omega report [--ledger PATH] [--db PATH] [--out REPORT.md]`:
  with `--out` writes Markdown and prints a JSON summary; otherwise prints
  full JSON report.
- `GET /api/v1/report` (bearer auth): report for configured `ledger_path`,
  optional `fabric_db_path`, and configured audit log path.

## Tests
`tests/test_report.py`: reproducibility audit with one REPRODUCED and one
NOT_REPRODUCED record, Markdown content, durable runtime counts, CLI output
file + JSON mode, API auth and payload.
