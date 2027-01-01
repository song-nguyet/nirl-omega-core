# Claim Registry (v3.27.0)

`nirl_omega/claims.py::ClaimRegistry` tracks scientific claim verdicts with
provenance and evidence-gated transitions.

## Rules
- New claims are registered with `claim_id`, `statement`, `provenance`
  (required), optional `source_repo`, `commit_sha`, `proposer`; initial status
  is always `NOT_RUN`. Duplicate claim_id -> ValueError.
- Status vocabulary: `CONFIRMED`, `REJECTED`, `INCONCLUSIVE`, `NOT_RUN`.
- `set_status(claim_id, status, evidence_refs, reviewer, coi_declaration)`:
  - at least one non-empty evidence reference required
  - reviewer required; proposer cannot review own claim
  - non-empty COI declaration required
  - every change appended to claim `history` (from/to/evidence/reviewer/COI/
    timestamp); previous history preserved.
- `summary()` returns total + by_status; `to_state/from_state` for durability.

## API (bearer auth)
- `POST /api/v1/claims` (researcher) -> 201 claim
- `GET /api/v1/claims?limit=&offset=&status=&proposer=&source_repo=` ->
  paginated list + count + total + filters + summary (invalid status -> 422)
- `GET /api/v1/claims/{claim_id}` -> full claim (404 unknown)
- `POST /api/v1/claims/{claim_id}/status` (reviewer) body
  `{status, evidence_refs, reviewer, coi_declaration}` -> 200 updated claim
  (422 gate/validation failure, 403 wrong role).
Durable via runtime_state namespace `claim` when `fabric_db_path` is set.
Audit report runtime includes `claims` count and Markdown `Claims: N`.

## CLI (v3.36.0)
- `nirl-omega claims-add --db PATH --claim-id ID --statement S --provenance P
  [--source-repo R] [--commit-sha SHA] [--proposer NAME]`
- `nirl-omega claims-list --db PATH`
- `nirl-omega claims-show --db PATH --id ID`
- `nirl-omega claims-set-status --db PATH --id ID --status STATUS
  --evidence-ref REF [--evidence-ref REF ...] --reviewer NAME --coi TEXT`
  (same gates; persisted in namespace `claim`; exit 1 on gate/validation
  failure).

## Tests
`tests/test_claims_api.py`: transition gates (evidence/reviewer/COI/self-
review/status/duplicate), history append, API RBAC + durability across
restart, report claims count.
