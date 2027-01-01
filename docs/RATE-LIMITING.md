# Rate Limiting (v3.32.0)

Sliding-window in-memory rate limiter (single process; distributed limiting
NOT_RUN), `limit` default `RESOURCE_LIMITS["rate_limit_requests"]` (120 per
60s), configurable via `create_app(rate_limit=..., rate_window_seconds=...)`.

## Bucket identity
- Valid bearer token (checked against the token-role table or legacy single
  token): bucket key `token:<first 16 hex of sha256(token)>`. Different valid
  tokens on the same IP have independent buckets.
- Invalid/missing token or anonymous request: bucket key by client IP.
  Unique garbage tokens never create their own buckets, so invalid-token spam
  cannot bypass the IP limit; a valid token still has its own bucket.
- Health endpoint `/api/v1/health` bypasses rate limiting and auditing.

## Behaviour
- Exceeding the bucket returns HTTP 429 `{"error": "rate limit exceeded"}`
  with security headers + request ID, audited as `rate_limit` outcome
  `rejected`.
- Buckets are in-memory per app instance (reset on restart); distributed
  limiting is NOT_RUN.

## Tests
`tests/test_rate_limit_tokens.py`: separate buckets per valid token, invalid
tokens share IP bucket and cannot bypass via unique strings, valid token
unaffected by invalid-token IP exhaustion, legacy token bucket vs anonymous
IP bucket.
