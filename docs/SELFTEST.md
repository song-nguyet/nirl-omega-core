# Self-Test CLI (v3.40.0)

`nirl-omega selftest [--ledger PATH] [--db PATH] [--audit-log PATH]`

Runs quick deterministic checks and prints `{status, failed, checks}`:
- institutes valid (31)
- registries: layers 15, logical institutes 60 (17 tested/43 proposed),
  scales 12, foundations 10
- protocols: 60 hash-sealed records valid
- experiments registry: 13 deterministic labs
- engines: 30 registered + falsification smoke check
- deterministic_lab: photonic_interference run twice -> identical
  result_sha256 + PASS
- optional ledger: strict verify if file exists (absent -> NOT_RUN;
  invalid -> FAIL)
- optional runtime db: SQLite integrity_check (absent -> NOT_RUN)
- optional audit log: chain verification (absent -> NOT_RUN; tampered ->
  FAIL)

Status is PASS when no check FAILs (NOT_RUN allowed); exit 0/1 accordingly.
No network calls are made.

## API (v3.41.0)
`GET /api/v1/system/selftest` (bearer auth) runs the same self-test against
the app's configured ledger path, optional `fabric_db_path` and audit log
path; returns `{status, failed, checks}` with HTTP 200 (even when status is
FAIL — failures are data, not exceptions); absent optional artifacts report
NOT_RUN. Missing token -> 401.
