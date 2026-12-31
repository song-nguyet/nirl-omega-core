# Interface Contract — NIRL Ω Core ↔ NIRL Research Lab (G0 baseline)

Version: contract v0.1 (G0). Status: baseline definition; enforcement tests
land with G1 (contracts) and G2 (evidence). Nothing here claims a running
integration beyond what is marked implemented.

**Implementation update (v3.4.0):** the versioned signed evidence bundle
surface is implemented in `nirl_omega/bundle.py` (schema_version 1.0,
JSONL envelope, evidence checksum, prev_hash chain, Ed25519 signature,
trusted-key pinning), with `bundle-export` / `bundle-verify` /
`bundle-import` CLI and `POST /api/v1/bundles/verify`. Idempotent import
into strict target ledgers preserves provenance metadata. See
`docs/G1-EVIDENCE-BUNDLE.md`. Cross-repo live execution between two
deployed hosts is still NOT_RUN; tests cover local export/verify/import.

## Roles
- **nirl-omega-core**: orchestration, agents, knowledge graph, policy,
  security, API, execution gateway, federation, institutes registry.
- **nirl-research-lab**: independent audit, claim intelligence, evidence
  engine, experiment runner, benchmarks, mathematical engine, reproduction.
- Neuralese target repos: read-only audit targets for both. No writes
  without explicit owner authorization per repo.

## Integration surface (only these)
1. **Versioned signed evidence export** (Lab → Core and Core → Lab):
   JSONL bundle, one record per line, each record carrying: schema_version,
   evidence_id, claim_id, experiment_id, target repo + pinned commit SHA +
   manifest SHA-256, dataset version + checksum, model name+version,
   code version, config hash, input/output checksums, status
   (PASS/FAIL/INCONCLUSIVE/NOT_RUN), evidence level E0–E4, limitations,
   uncertainty, timestamp, producer identity, Ed25519 signature over the
   canonical record, previous-record hash (hash chain).
2. **Read APIs**: Core `/api/v1/*` and Lab API, Bearer-token auth, RBAC
   roles viewer/researcher/reviewer/admin, rate limiting, audit log.
   Cross-repo calls use read endpoints only in G0–G2.
3. **Claim registry exchange**: Lab claim registry is authoritative for
   neuralese claim verdicts; Core mirrors it read-only with source commit
   SHA. Verdict changes only in Lab, with evidence record.

## Rules
- No arbitrary source-code copying between repos; shared code moves only
  via a versioned package or a documented port with provenance note.
- Schema changes are versioned (`schema_version` bump + migration note);
  consumers must reject unknown major versions, not guess.
- Unsigned evidence is rejected by strict consumers (see G0-3); unsigned
  test bundles must be marked `unsigned_test: true`.
- E4 requires an unaffiliated reproducer; neither repo can certify its own
  results as E4, and the two repos under one owner do not count as
  independent of each other for E4.
- Every imported record keeps original provenance; transformation history
  appended, never rewritten. Negative/inconclusive results are preserved.
- Secrets never cross the interface: tokens/keys stay in Secure Vault or
  local key files, never in exports, logs, or issues.

## Compatibility
- Contract v0.x: additive fields allowed; breaking changes bump minor and
  require a migration note in both repos' changelogs.
- Baseline commits at contract definition: core `95bc5e1cf8b5` (post G0-1),
  lab main at G0-2 merge (recorded in G0 evidence).
