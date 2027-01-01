# Review-Case API (E0-E4 gates) — v3.20.0

Wires `nirl_omega.review.ReviewManager` (previously library-only) to the API
with server-side gates, RBAC and durable persistence.

## Levels (cumulative, sequential)
E0 claim + falsification -> E1 test/simulation + baseline -> E2 dataset +
analysis -> E3 independent replication -> E4 unaffiliated review.
Evidence kinds are validated against `KNOWN_EVIDENCE_KINDS`; approving a
level before its evidence exists or out of order returns 422.

## E4 protections
- author cannot approve own claim
- agent that worked on the claim cannot approve
- reviewer must not be declared affiliated
- reviewer affiliation must differ from the author's
- COI declaration mandatory for every approval

## Endpoints (bearer auth)
- `POST /api/v1/review-cases` (researcher) -> 201 case
- `GET /api/v1/review-cases?limit=&offset=&author=&claim_id=` -> paginated
  list + count + total + filters
- `GET /api/v1/review-cases/{case_id}` -> full case (evidence, approvals,
  current_level)
- `POST /api/v1/review-cases/{case_id}/evidence` (researcher; permission
  submit_evidence) body `{kind, reference, submitted_by?}`
- `POST /api/v1/review-cases/{case_id}/approve` (reviewer; permission review)
  body `{level, reviewer, reviewer_affiliation?, affiliated?, coi_declaration}`
Unknown case -> 404; validation/gate failures -> 422; wrong role -> 403.

## Durability
With `fabric_db_path`, every case mutation is saved in DurableStore
runtime_state namespace `review_case` and reloaded at app startup.

## CLI (v3.37.0)
- `nirl-omega review-case-add --db PATH --claim-id ID --title T --author A
  [--affiliation AF] [--agent NAME ...]`
- `nirl-omega review-cases-list --db PATH`
- `nirl-omega review-case-show --db PATH --id CASE`
- `nirl-omega review-case-evidence --db PATH --id CASE --kind KIND
  --reference REF [--submitted-by NAME]`
- `nirl-omega review-case-approve --db PATH --id CASE --level E0..E4
  --reviewer NAME [--affiliation AF] [--coi TEXT] [--affiliated]`
Same sequential/evidence/COI/E4 gates as the API; persisted in namespace
`review_case`; failures print JSON to stderr and exit 1.

## Tests
`tests/test_review_cases_api.py`: full E0->E4 lifecycle, sequential/evidence
rejections, E4 self/agent/affiliation/affiliated blocks, valid unaffiliated
approval, duplicate case, RBAC and restart durability.
