# Expansion 3.2.0 — "Big Universe" pass (2026-12-31)

Foundation fixes + capability expansion on top of v3.1.0-g0-closure.
Honesty rules unchanged: implemented/tested/proposed/NOT_RUN stay separate.

## Foundation fixes
- `ledger.py`: `verify()` narrows `migration_checkpoint` safely and raises
  `LedgerError` for invalid values; mypy clean.
- `labs.py`: numpy 2.x compatibility (`trapezoid` with `trapz` fallback).
- `durable.py`: SQLite connections created at API startup work in sync
  worker threads (`check_same_thread=False`); single short transactions.
- Version normalized to `3.2.0` (`pyproject.toml`, `nirl_omega.__version__`).
- CI: `mypy nirl_omega` added to `ci.yml`; `security.yml` installs pinned
  dev extras (`pip-audit==2.10.1`, `bandit==1.9.4`) instead of unpinned tools.
- README clarifies root-level placeholder dirs (`agents/`, `adapters/`,
  `backend/`, `core/`, `institutes/`): implementation is in `nirl_omega/`.

## New engines (20 -> 26)
`nirl_omega/infinity/engines.py`:
`bootstrap_ci`, `multiple_testing` (BH FDR), `ols_regression`,
`graph_metrics` (degrees + components + isolated), `bayesian_update`
(Beta-Binomial), `changepoint` (single mean shift). All measured, seeded,
with provenance and unit tests.

## External anchoring
`nirl_omega/ledger.py::HttpAnchorSink`:
- `publish(checkpoint)` POSTs JSON to `base_url`;
- `fetch_latest()` GETs `base_url + "/latest"` (404 -> None);
- requires `https://`; plain `http://` allowed only for loopback;
- bearer token from arg or `NIRL_ANCHOR_TOKEN`, never logged or included in
  exceptions; representation hides token;
- network/HTTP/JSON errors fail closed with `LedgerError`.
A real external anchor service is still NOT_RUN until an operator provides
an endpoint; contract tests use a local HTTP server.

## API expansion (`nirl_omega/api.py`)
All endpoints require the bearer token (only `/api/v1/health` is public).
Writes require the matching RBAC role (`researcher` create_experiment,
`reviewer` review; admin inherits both).

| Method & path | Behaviour |
|---|---|
| GET `/api/v1/infinity/engines` | list 26 engines + metadata |
| POST `/api/v1/infinity/engines/run` | run an allowlisted engine by name (params <= 100 kB; type/value errors -> 422) |
| POST `/api/v1/infinity/workflow` | create 22-step `ResearchProject` |
| GET `/api/v1/infinity/workflow/{id}` | state + hash-chain validity |
| POST `/api/v1/infinity/workflow/{id}/advance` | advance one step (human_review needs note) |
| POST `/api/v1/infinity/governance/gate` | risk policy gate |
| POST `/api/v1/fabric/nodes` | add fabric node (provenance required) |
| POST `/api/v1/fabric/edges` | add edge (`causes` requires design in provenance) |
| GET `/api/v1/fabric/search?q=&k=` | hashing-vector search |
| GET `/api/v1/fabric/contradictions` | contradiction edges |
| POST `/api/v1/memory/records` | add memory record |
| GET `/api/v1/memory/records?term=` | list/search memory |
| POST `/api/v1/memory/records/{id}/promote` | promote (reviewer only; no self-promotion) |
| GET `/api/v1/ledger/verify` | strict verify of configured ledger (404 if absent; fail-closed 422 on error) |

Persistence: pass `fabric_db_path` to `create_app` (or `NIRL_FABRIC_DB_PATH`)
for durable SQLite fabric/memory; `ledger_path` / `NIRL_LEDGER_PATH` selects
the ledger to verify.

## CLI
- `nirl-omega verify [--ledger PATH]` -> JSON verify result, exit 1 if invalid.
- `nirl-omega engines` -> engine registry JSON.
- `nirl-omega anchor --ledger PATH --seed PATH --url URL` -> sign checkpoint and
  publish via `HttpAnchorSink` (token from `NIRL_ANCHOR_TOKEN` env); exit 1 on failure.

## Dashboard
`scripts/build_dashboard.py` now exposes `build_dashboard(root)` and renders
engines count, 15 layers, 60 logical institutes (17 tested / 43 proposed),
evidence count, strict ledger validity and head hash from real data.

## Verification
- `pytest -q` -> 106 passed, 1 skipped (local Python 3.14 + numpy 2.5.5 +
  fastapi 0.170.8 + sympy 1.14.0).
- `ruff check .` -> clean.
- `mypy nirl_omega` -> clean (30 files).
- Note: tests/test_api_db_bench.py originally failed locally only because
  fastapi/sympy were absent in the environment; after installing them the
  full suite passes.
