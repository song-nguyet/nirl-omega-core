# API Pagination (v3.29.0)

All list endpoints accept `limit` (default 100) and `offset` (default 0).

## Contract
- `limit` must be >= 1; values above `RESOURCE_LIMITS["max_page_size"]` (200)
  are capped to 200; response echoes applied `limit`.
- `offset` must be >= 0; invalid `limit`/`offset` -> HTTP 422.
- Responses include `count` (length of this page), `total` (total matching
  items), `limit`, `offset`, plus the original list key.
- Deterministic DB ordering: `ORDER BY created_at, id` (same second ties
  resolved by id; page ranges are stable, not insertion-ordered).

## Endpoints
- DB CRUD: `/api/v1/projects`, `/hypotheses`, `/experiments`, `/evidence`,
  `/reviews` (SQL LIMIT/OFFSET).
- In-memory/service: `/api/v1/review-cases`, `/api/v1/claims`,
  `/api/v1/campaigns`, `/api/v1/ingestion` (connector filter applied before
  pagination; verification covers the filtered set).

## Tests
`tests/test_api_pagination.py`: page slicing/disjointness/total on projects,
hypotheses, review cases, claims, ingestion; cap at max page size; 422 on
limit=0 / negative offset.
