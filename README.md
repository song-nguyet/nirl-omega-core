# NIRL Ω Core

Cosmic-scale universal research infrastructure: a production-oriented,
modular platform for evidence-driven research across quantum physics,
mathematics, chemistry, biology, AI/AGI, Neuralese, robotics, computing,
Earth/planetary science, astrophysics and cosmology. These are research
domains with protocols and governance — not claims of capability in every
field. Evidence before conclusions; simulations are labelled simulation;
absent hardware/credentials/tools are NOT_RUN, never fabricated; E4
requires an unaffiliated party.

Extracted from song-nguyet/nirl-research-lab v4.0.0-omega, upgraded to
v2.0.0 per the Master Prompt (structure, central systems, multi-agent,
adapters, API, benchmarks, security, CI/CD). License: MIT (see LICENSE).

## Install

```sh
pip install -e ".[api]"      # runtime + API
pip install -e ".[dev,api]"  # + tests/lint/typecheck/security tools
```

## Use

```sh
nirl-omega institutes   # validate the 31 institutes
nirl-omega compute      # compute adapter honesty report
nirl-omega run          # federation + simulation labs -> signed evidence
nirl-omega bench        # benchmark framework, JSON raw results
nirl-omega dashboard    # render frontend/dashboard/index.html
nirl-omega neuralese    # read-only Neuralese target commit SHAs
uvicorn nirl_omega.api:app --host 127.0.0.1 --port 8000
pytest -q && ruff check . && mypy nirl_omega && bandit -r nirl_omega -ll
```

## Implemented systems

- Orchestrator, experiment planner, execution gateway (dry-run default,
  no arbitrary shell, credential isolation, timeout/cancel; process
  isolation is not a complete sandbox), research registry, policy
  engine, independent review E0-E4.
- Cosmic knowledge graph + hypothesis engine (provenance, competing
  theories, `causes` edges need a research design), mathematical
  verification (SymPy symbolic / numerical / counterexample; Lean/Z3
  adapters NOT_RUN when absent).
- Multi-agent framework: 10 roles, permissions, tool allowlists,
  budgets, human approval gates, COI; agents cannot self-approve.
- LLM adapters (OpenAI/Anthropic/Gemini/DeepSeek/OpenAI-compatible/
  Ollama/vLLM/custom), env-only keys, cost/usage tracking; NOT_RUN
  without credentials.
- Data federation: NOAA/CERN/UniProt/Crossref/PubMed/EuropePMC/Zenodo
  verified live; NASA/ESA/Materials Project/OpenAlex NOT_RUN with
  recorded reasons (timeout/credential/rate-limit).
- Neuralese integration: 14 read-only targets with live commit SHAs.
- SQLite database with migrations, backup/restore, integrity checks;
  FastAPI with RBAC, rate limiting, audit logging; expanded endpoints for
  engines, workflow, knowledge fabric, scientific memory, governance gates
  and ledger verification; static dashboard from real data.
- Benchmark framework with measured raw results in
  `evidence/benchmarks-v2.json`; Ed25519-signed append-only evidence
  ledger (local hash chain is not tamper-proof without anchoring).
- External anchoring via `HttpAnchorSink` (HTTPS, bearer token, fail-closed;
  configured endpoint NOT_RUN until an operator provides one); CLI
  `nirl-omega verify`, `nirl-omega engines`, `nirl-omega anchor`,
  `bundle-export`, `bundle-verify`, `bundle-import`; signed versioned
  evidence bundle (`nirl_omega.bundle`) + `POST /api/v1/bundles/verify`.

## Planned / NOT_RUN (honest)

Rust components (no cargo on build VM), native Android APK (Termux/API
client documented), PostgreSQL/object/graph/vector storage adapters,
Docker execution verification (no daemon on build VM), GPU/cloud/HPC/
quantum backends, external E4 reproduction.

See `docs/ACCEPTANCE-V2-OMEGA-CORE.md` for per-item acceptance with
test commands and actual results, and `docs/IMPLEMENTATION-REPORT.md`.

## NIRL Ω∞ (v3.0.0+, current v3.50.0)
15 layers, 60 logical institutes, 30 tested intelligence engines, 12 scales,
22-step workflow, Evidence Constitution, Knowledge Fabric, Scientific Memory,
Independent Science Network, governance risk gates, World Model v0
(diagonal-Gaussian state tracker, not a predictive simulator) and
Civilization Observatory v0 (descriptive longitudinal indicators). See
`docs/OMEGA-INFINITY.md`, `docs/ACCEPTANCE-OMEGA-INFINITY.md`,
`docs/EXPANSION-3.2.md` (engines/API/anchor/CLI),
`docs/WORLD-MODEL-OBSERVATORY.md`, `docs/G1-EVIDENCE-BUNDLE.md`
(versioned signed evidence bundle export/verify/import for Core<->Lab) and
`docs/DURABLE-RUNTIME.md` (workflow/world-model/observatory persistence) and
`docs/REPRODUCIBILITY-RUNNER.md` (deterministic lab rerun + signed E1 evidence)
`docs/RESEARCH-REPORT.md` (integrated audit report + reproducibility audit)
`docs/RESEARCH-PIPELINE.md` (end-to-end workflow/lab/ledger/fabric/memory
pipeline), `docs/KALMAN-FILTER.md` (World Model v1 full-covariance Kalman
filter), `docs/OBSERVATORY-ANALYTICS.md` (long-horizon observatory stats) and
`docs/INSTITUTE-PROTOCOLS.md` (60 logical institute protocol registry) and
`docs/AUDIT-LOG.md` (persistent hash-chained API audit log) and
`docs/TOKEN-ROLES.md` (server-side token-role auth) and
`docs/RESEARCH-CAMPAIGN.md` (batch lab campaign runner) and
`docs/FEDERATION-INGESTION.md` (federation ingestion cache + offline replay)
`docs/API-HARDENING.md` (security headers, request IDs, body limits) and
`docs/ENGINES-30.md` (30 measured engines) and
`docs/ANCHOR-VERIFY.md` (anchored ledger verification) and
`docs/REVIEW-CASES-API.md` (E0-E4 review-case API) and
`docs/DASHBOARD-V2.md` (report-driven static dashboard) and
`docs/RUNTIME-BACKUP.md` (runtime SQLite info/backup/restore CLI) and
`docs/CLAIM-REGISTRY.md` (evidence-gated claim status registry) and
`docs/API-PAGINATION.md` (limit/offset pagination with max page size) and
`docs/AGENT-ROLES-API.md` (10 agent role definitions via API/CLI) and
`docs/RATE-LIMITING.md` (per-token rate-limit buckets) and
`docs/LEDGER-RECORDS-API.md` (paginated read-only ledger records API) and
`docs/SELFTEST.md` (quick deterministic selftest CLI) and
`docs/FEDERATION-CONNECTORS.md` (connector metadata API/CLI).
No AGI/ASI/discovery claims; implemented/tested/verified/proposed separated.
Note: top-level `agents/`, `adapters/`, `backend/`, `core/`, `institutes/`
are mount-point placeholders (README + `__init__.py`); implementation lives
in `nirl_omega/`.
