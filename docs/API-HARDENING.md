# API Hardening (v3.16.0)

## Response headers
Every response (health, auth errors, 413/429 rejections, normal responses)
carries:
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: no-referrer`
- `Cache-Control: no-store`
- `X-Frame-Options: DENY`
- `X-Request-ID: <16-hex>` (unique per request)

## Request IDs and audit
Every audit event records `detail.request_id`; non-health requests are
audited (health polling stays un-audited but still gets headers).

## Request body limit
- `RESOURCE_LIMITS["max_request_bytes"]` = 1 MiB default; override with
  `create_app(max_request_bytes=N)` (bool/non-int -> TypeError, <= 0 ->
  ValueError).
- Declared `Content-Length` above limit -> HTTP 413
  `{"error": "request body too large"}` and audit event
  `request_too_large` outcome `rejected` with `content_length` + `limit_bytes`.
- Malformed/negative `Content-Length` -> HTTP 400 and audited
  `invalid_content_length`.
- Honest limit: enforcement uses the declared Content-Length header; a
  chunked request without Content-Length is not measured by this middleware.
  A reverse proxy / server body limit should still be configured in
  deployment.

## Tests
`tests/test_api_hardening.py`: headers + unique request IDs + audit detail,
413 on oversized body + small body accepted + audited rejection, default
limit with declared huge Content-Length, invalid config, 429 headers.
