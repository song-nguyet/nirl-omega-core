# Reproducibility Runner (v3.6.0)

`nirl_omega/reproduce.py` turns the 13 deterministic simulation labs in
`nirl_omega/labs.py` into runnable, hash-verifiable experiments with optional
signed evidence records.

## Honest scope
These are simulation/test labs (E1), labelled SIMULATION. A local rerun hash
match is internal deterministic reproducibility, not independent E3
replication and not E4 unaffiliated review. Absent hardware remains NOT_RUN
in `labs.NOT_RUN_LABS`.

## API
- `EXPERIMENTS`: mapping function name -> lab callable (13).
- `run_experiment(name, seed=0)` -> result (plain JSON types), canonical
  `result_sha256`, `source_sha256` of labs.py, observation_type/evidence_level.
- `reproduce(name, seed, expected_sha256)` -> REPRODUCED / NOT_REPRODUCED
  (validates 64-char hex; canonical result hash comparison).
- `record_experiment(name, seed, ledger, claim_id=None)` -> appends signed
  E1 evidence record to a strict `Ledger`: raw_result has experiment/seed/
  result/result_sha256; limitations include SIMULATION + E1-only note.
- `reproduce_record(record)` -> reruns stored evidence; NOT_RUN for records
  without reproducibility payload.

## CLI
- `nirl-omega experiments`
- `nirl-omega experiment NAME [--seed N] [--ledger PATH --seed-file PATH]`
- `nirl-omega reproduce NAME [--seed N] --expected SHA256` (exit 1 on mismatch)

## API endpoints
- `GET /api/v1/labs/experiments` (bearer auth)
- `POST /api/v1/labs/experiments/run` body `{name, seed?}` (researcher)
- `POST /api/v1/labs/experiments/reproduce` body `{name, seed?, expected_sha256}`
  (researcher)
Kept under `/labs/*` to avoid colliding with the existing database
`/api/v1/experiments` CRUD endpoints.

## Tests
`tests/test_reproduce.py`: deterministic rerun hash and seed sensitivity,
signed E1 evidence recording + ledger verify + tamper verdict, CLI roundtrip
and exit codes, API list/run/reproduce/RBAC/422.
