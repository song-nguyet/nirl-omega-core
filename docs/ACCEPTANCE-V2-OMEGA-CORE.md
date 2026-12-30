# Acceptance — NIRL Ω Core v2.0.0 (spec §19)

Measured 2026-12-30 on the build VM (Python 3.12.3, 4 CPU). Every item:
status, test command, actual result, limitations.

| # | Criterion | Status | Command | Actual result |
|---|---|---|---|---|
| 1 | Fresh installation | PASS | venv + `pip install -e ".[api]"` + `nirl-omega institutes` | installed; 31 institutes valid |
| 2 | Core services start | PASS | uvicorn + GET /api/v1/health | 200, version 2.0.0 |
| 3 | Database migrations | PASS | pytest tests/test_api_db_bench.py | schema_version 2, integrity ok |
| 4 | Project lifecycle | PASS | pytest (API/DB CRUD) | create/list/get project works |
| 5 | Hypothesis lifecycle | PASS | pytest | create/list with falsification required |
| 6 | Experiment plans validate | PASS | pytest tests/test_core_systems.py | missing baseline/falsification invalid |
| 7 | Dry-run execution | PASS | pytest (gateway dry-run marker test) | no execution in dry-run |
| 8 | Evidence ledger verifies | PASS | pytest + dashboard render | 21 records, verify valid |
| 9 | Tampering detected | PASS | pytest tamper tests | modified record rejected |
| 10 | API documentation | PASS | GET /openapi.json | 14 paths |
| 11 | Security checks execute | PASS | bandit -r nirl_omega -ll; pip-audit (project deps) | bandit medium/high 0 (14 low); no known vulnerabilities in pinned deps |
| 12 | CI pipeline passes | NOT_RUN | GitHub Actions on push | workflows committed; first run after push, not claimed |
| 13 | Backup/restore tested | PASS | pytest backup/restore | restore + integrity check ok |
| 14 | Documentation matches behavior | PARTIAL | manual review vs modules | planned items labelled planned/NOT_RUN |

Quality gates actually run: pytest 65 passed; ruff clean; mypy clean
(25 files); bandit medium/high 0; pip-audit on pinned project
dependencies: no known vulnerabilities (the shared dev venv contains
unrelated vulnerable packages - not project dependencies).

Benchmarks measured (raw: evidence/benchmarks-v2.json, seed 20261230):
orchestrator classifier 2,037,469 tasks/s;
knowledge graph 975,021 ops/s;
hypothesis validation 307,227/s;
scheduling 2,122,663 jobs/s;
agent coordination (stub, labelled) 6,775,687 msg/s;
ledger append 2.35 records/s,
verify 2.37 records/s
(pure-Python Ed25519 is the bottleneck - honest number);
database 34,749 inserts/s;
reproducibility rerun identical; failure recovery recovered=True.

Federation live: PubMed/EuropePMC/Zenodo/Crossref/CERN/NOAA PASS;
OpenAlex NOT_RUN (HTTP 429), NASA NOT_RUN (timeout), ESA/Materials
Project NOT_RUN (no keyless API/credential). Neuralese: 14/14 live
commit SHAs recorded read-only.

Limitations: Rust not built (no cargo); native Android APK not built;
Docker not executed (no daemon); PostgreSQL/object/graph/vector adapters
planned; GPU/cloud/HPC/quantum backends NOT_RUN; LLM cloud adapters
NOT_RUN without keys; process isolation is not a complete sandbox;
local hash chain is not tamper-proof without external anchoring; no E4.
