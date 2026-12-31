# Acceptance — NIRL Ω∞ v3.0.0 (spec §22)

| Criterion | Status | Evidence |
|---|---|---|
| Successful installation | PASS | `pip install -e ".[dev,api]"` lineage v2; package imports |
| Database initialization | PASS | SQLite + migrations (v2 tests) |
| Research project creation | PASS | `ResearchProject` 22-step workflow, immutable history test |
| Research task management | PASS | workflow advance + orchestrator (v2) |
| AI provider adapter interface | PASS | 8 adapters v2 + ModelRouter; cloud NOT_RUN without keys |
| Knowledge graph persistence | PARTIAL | fabric in-memory + KG v2; graph DB proposed |
| Hypothesis registration | PASS | hypothesis engine + API (v2) |
| Experiment planning | PASS | planner + power-analysis design engine |
| Evidence Ledger integration | PASS | hash chain + Ed25519 + constitution validator |
| Audit trail | PASS | API audit log + router audit + version history |
| Authentication and authorization | PASS | Bearer + RBAC (v2 tests) |
| API documentation | PASS | OpenAPI incl. `/api/v1/infinity/summary` |
| Unit and integration tests | PASS | full suite (see release notes) |
| Secure execution defaults | PASS | dry-run, shell refused, governance gates |
| Backup and recovery | PASS | SQLite backup/restore tests (v2) |
| Reproducible demonstration workflow | PASS | `scripts/bench_infinity.py` -> `evidence/infinity-benchmarks.json` |

Not achieved / NOT_RUN: E4 independent reproduction (needs unaffiliated
party), Lean/Z3 formal proof, GPU/HPC/cloud execution, Android physical
device, civilization intelligence layer (proposed; observatory v0 is
descriptive only), predictive world model (v0 is a minimal state tracker).
No AGI/ASI or discovery claims are made.
