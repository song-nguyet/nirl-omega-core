# NIRL Ω∞ — Omega Infinity (v3.0.0)

Universal intelligence & scientific civilization platform layer on top of
NIRL Ω Core v2.0.0. **No AGI/ASI, discovery, or capability claims without
independent evidence.** Implemented / tested / verified / proposed are kept
separate everywhere.

## Inspected first (spec §20)
- nirl-omega-core v2.0.0: 81 Python files, 4,810 LOC in `nirl_omega/`,
  65 tests passing baseline; orchestrator, KG, hypothesis engine, agents,
  adapters, evidence ledger, API, benchmarks already present and reused.
- nirl-research-lab: preserved unchanged (read-only target, audit history).
- Duplication avoided: Infinity reuses ledger/agents/federation; new code is
  registries, 30 engines (6 added in v3.2.0, 4 in v3.17.0), workflow,
  fabric, memory, network, governance.

## Architecture map (15 layers, spec §3)
Reality Interface → Data Intelligence → Ontology → Knowledge Graph Ω →
Causal Intelligence → Hypothesis Discovery → Mathematical Intelligence →
Simulation Universe → Experiment Intelligence → Multi-Agent Intelligence →
Evidence Ledger Ω → Independent Verification Network → Scientific Memory →
Civilization Intelligence (proposed) → Governance & Safety Center.
Each layer record (`nirl_omega.infinity.registries.LAYERS`) carries
responsibilities, module boundary, public interface, schema, tests,
security requirements, docs, version, acceptance criteria, status.

## Dependency graph
`infinity.registries` (no deps) · `infinity.engines` (numpy, sympy) ·
`infinity.systems` (numpy) · `api` → `infinity` (read-only summary) ·
existing core modules unchanged. No cycles.

## Threat model (summary)
Untrusted data/prompts are data, never instructions. Execution defaults:
dry-run, no arbitrary shell, shell metacharacters refused, credential
isolation, network disabled, quotas, human approval for sensitive/high-impact
work. Agents cannot approve own high-impact findings. Risk policies for
biological/chemical/physical/cyber/dual-use/human-subject work block by
default (`governance_gate`). Hash chain alone is not tamper-proof against
full-ledger rewrite; signed checkpoints + external anchoring interface exist.

## 60 institutes / 12 scales / 10 foundations
60 logical institutes in 6 divisions (17 tested, 43 proposed — honest
capability), 12 research scales (cross-scale links are hypotheses, not
proof), 10 foundation systems (all have code + tests; World Model v0 is a
small diagonal-Gaussian state tracker and Civilization Observatory v0 is a
descriptive indicator store — neither is a predictive civilization model;
full civilization intelligence layer L14 remains proposed).

## 30 engines
All implemented and unit-tested with measured synthetic results:
discovery, pattern, causal (refuses without randomized design),
contradiction, falsification, math proof (SymPy; Lean/Z3 NOT_RUN),
simulation (labelled), experiment design (power analysis), UQ,
meta-research, cross-domain (no causation claim), compression,
memory evolution, model selection (AIC), agent negotiation,
resource optimization, reproduction, anomaly, open discovery
(hypotheses only), self-audit, bootstrap CI, multiple testing
(Benjamini-Hochberg), OLS regression, graph metrics, Bayesian update
(Beta-Binomial), changepoint, Spearman rank correlation, FFT spectrum,
PCA variance, Markov stationary distribution. Raw timings:
`evidence/infinity-benchmarks.json` via `scripts/bench_infinity.py`.

## v3.2.0 expansion
- API: engines list/run, workflow create/get/advance, fabric
  nodes/edges/search/contradictions, memory add/list/promote, governance
  gate, ledger verify (all bearer-auth; writes require researcher/reviewer).
- External anchor sink: `HttpAnchorSink` in `ledger.py` (HTTPS required;
  loopback HTTP only for dev; token never logged; fail-closed).
- CLI: `verify` and `engines`. See `docs/EXPANSION-3.2.md`.

## Repository ecosystem decision (spec §15)
22 repos listed; decision: **modular monorepo** in nirl-omega-core plus
existing nirl-research-lab. No empty repos created. Extraction criteria:
stable public API + independent tests + separate release cadence.

## Roadmap Ω1–Ω∞ (spec §19)
Ω1 core foundation: done in v2. Ω2 multi-agent: implemented/tested.
Ω3 universal knowledge: fabric implemented. Ω4 discovery intelligence:
engines implemented/tested. Ω5 scientific computing: simulation/experiment
cloud secure defaults implemented; GPU/HPC NOT_RUN. Ω6 independent science:
network implemented; E4 not achieved (needs unaffiliated party).
Ω7 federation: connectors from v2/v3.1 lineage, partial. Ω8 civilization
intelligence: proposed. Ω∞ continuous evolution: proposed, human-governed.

## Technical debt register
- Ed25519 pure-Python ledger throughput (~2.35 records/s in v2 bench).
- Fabric vector search is hashing embeddings (no learned embeddings yet).
- Lean/Z3, Rust, Docker execution, GPU/cloud/HPC, Android physical device:
  NOT_RUN on this VM.
- PostgreSQL/object/graph/vector stores: adapter interfaces only.
- External checkpoint anchoring: interface, no independent anchor yet.
