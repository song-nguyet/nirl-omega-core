# Changelog

## v2.0.0 — 2026-12-30
- Master Prompt upgrade: full spec repository structure (core/institutes/
  agents/adapters/backend/frontend/mobile/benchmarks/datasets/evidence/
  security/infrastructure/docs/examples/scripts/tests), LICENSE (MIT),
  CONTRIBUTING/SECURITY/CODE_OF_CONDUCT, Makefile, Dockerfile,
  docker-compose, .env.example, Cargo.toml (Rust planned, no cargo).
- Central systems: orchestrator, experiment planner, execution gateway,
  research registry, policy engine, independent review E0-E4,
  mathematical verification adapters.
- Multi-agent framework (10 roles), LLM provider adapters, extended
  data federation (PubMed/EuropePMC/Zenodo live PASS; OpenAlex 429,
  NASA timeout, ESA/Materials NOT_RUN), Neuralese read-only integration
  (14/14 live commit SHAs).
- SQLite database + migrations + backup/restore, FastAPI 12 endpoint
  groups with RBAC/rate-limit/audit log, static dashboard, benchmark
  framework with measured raw results, security controls + threat model.
- CI/CD: ci/security/benchmark/release workflows, least-privilege.
- Quality gates actually run: pytest, ruff, mypy, bandit, pip-audit
  (see docs/ACCEPTANCE-V2-OMEGA-CORE.md for exact results).


## v1.0.0 — 2026-12-30
- Extracted NIRL Omega core from song-nguyet/nirl-research-lab
  v4.0.0-omega (head 1fcb33dd0571) into a standalone installable package.
- Modules: universal research registry, data federation connectors
  (NOAA/CERN/UniProt/Crossref verified live; NASA/ESA/Materials Project
  NOT_RUN), 31 institutes, cosmic knowledge graph + hypothesis engine,
  simulation labs, universal compute adapters, governance gates,
  Omega evidence metadata, portal rendering, Ed25519-signed evidence ledger.
- CLI: `nirl-omega run|institutes|compute`.
- No dependency on the neuralese-audit parts of nirl-research-lab.
