# NIRL Ω∞ — Risk Register (G0, 2026-12-30)

Status per risk: OPEN / MITIGATED / ACCEPTED. Nothing here is marked
mitigated without evidence.

## P0 — Security & evidence integrity

### R-01 Evidence Ledger allows signing_seed=None — MITIGATED (G0-3, 2026-12-30)
Unsigned records can be produced outside an explicit test mode.
Impact: evidence that looks signed-chain-valid but has no signer.
Mitigation: G0-3 strict signed mode, fail closed, unsigned only via explicit
test flag and marked unsigned; tamper tests (missing key, bad signature,
edited/deleted/replaced record); key management + external anchoring
procedure. Owner: Core. Gate: before any E3/E4 claim.

### R-02 Execution Gateway is not a complete sandbox — MITIGATED-PARTIAL (G0-5, 2026-12-30)
Filesystem access depends on OS user; `network_allowed=False` is provenance
metadata, not enforced isolation. Impact: untrusted workload escape, data
exfiltration, resource exhaustion.
Mitigation: G0-5 fail-closed capability checks (container/VM boundary,
filesystem confinement, network isolation, resource limits, privilege
separation); dry-run default stays; refuse dangerous tasks without real
isolation. Note: this VM has no Docker daemon, so container isolation
cannot be verified here — NOT_RUN until a Docker-capable host is used.

### R-03 Solo-owner self-review is not independent review — OPEN
One account owns both repos and merges its own PRs. Branch protection with
required reviews cannot be satisfied by the author alone.
Impact: governance theatre if recorded as "reviewed".
Mitigation: record self-review honestly; E3/E4 require an unaffiliated
reviewer; invite external reviewer before G6/G11.

## P1 — Correctness, durability, governance

### R-04 Knowledge Fabric / Scientific Memory partly in-memory — MITIGATED (G0-4, 2026-12-30)
Restart loses state; no durable versioning/backup/history.
Mitigation: G0-4 persistent SQLite + migrations, versioning, provenance,
backup/restore tests, conflict rules.

### R-05 CI dependency drift (unpinned manual installs) — PARTIALLY MITIGATED
Research Lab workflows installed unpinned numpy/scipy and omitted pinned
SQLAlchemy/Alembic/jsonschema; numpy 2.x removed `np.trapz` and broke a
test. Fixed in G0-2 PR for the missing pins + trapz compat. Remaining:
manual lists still duplicate pyproject; prefer `pip install -e ".[test]"`
in a follow-up so pins cannot drift again.

### R-06 Branch protection / governance — see G0-6
Unprotected main allowed direct commits (history shows contents-API pushes
to main before G0). Mitigation: protection + required checks + PR flow;
admin-bypass policy recorded explicitly.

### R-07 Docs/version drift between v2 and v3, generated artifacts — OPEN
Cache/generated files and version strings may disagree across repos.
Mitigation: version normalization + artifact cleanup in G1 contracts phase;
not done in G0.

### R-08 Proposed/synthetic modules marketed as proven — OPEN (standing)
17/60 institutes tested, 43 proposed; World Model and Civilization
Observatory proposed; many engines synthetic; metadata PASS ≠ verified
science; integration manifest verified_results = NOT_RUN.
Mitigation: implemented/tested/verified/proposed labels enforced in docs
and API responses; never promote without evidence.

### R-09 Device validation gaps — OPEN
PC end-to-end, Android physical device, PC↔Android, GPU/cloud, Docker
runtime, Lean/Z3, E4: all NOT_RUN. Mitigation: test plan in
G0-AUDIT-BASELINE.md §G; run on real hardware before G8–G10 gates.

### R-10 Credential scope — OPEN
The `custom.github` PAT is broad (admin on both central repos). Impact:
compromise = full repo control. Mitigation: owner to create a narrower
classic token (repo+workflow) and delete the over-scoped one; value only
in Secure Vault, never in chat/files. (Pre-existing user task, re-recorded
here; not done by the agent.)

## G0 closure update (2026-12-30)
- R-01 MITIGATED: strict signed mode default, unsigned only explicit test
  flag marked unsigned-test, tamper tests (missing key, bad signature,
  edited/deleted/replaced/reordered, truncation vs signed checkpoint),
  key management + AnchorSink interface (KEY-MANAGEMENT.md). Real external
  anchor service NOT_RUN.
- R-02 MITIGATED-PARTIAL: fail-closed default (untrusted workloads REFUSED
  without bubblewrap sandbox; sandbox probed: uid nobody, netns removed,
  ro system binds, writable cwd/tmp only). Container/VM boundary NOT_RUN
  (no Docker daemon); bubblewrap shares host kernel - not a VM.
- R-04 MITIGATED: DurableStore SQLite (migrations, WAL, integrity_check,
  optimistic-concurrency conflicts, history, backup/restore, export/import
  checksum); KnowledgeFabric/ScientificMemory persist with db_path.
- R-03/R-09 remain OPEN: independent reviewer/E4 NOT_RUN; Android physical
  device + real PC NOT_RUN (VM PC-proxy validation PASS, APK built).
