# Anchored Ledger Verification (v3.18.0)

## Problem
`Ledger.verify()` detects edited/deleted/reordered records and bad signatures
inside the chain, but cannot detect tail truncation or a wholesale
attacker-signed replacement. Signed checkpoints at an anchor solve this —
now verification against an anchor is first-class.

## Python
`Ledger.verify_against_sink(sink, expected_public_key=None)`:
- `sink.fetch_latest()` -> None => invalid (`no checkpoint available at anchor`).
- Runs strict `verify(expected_public_key)` (content/signature/chain) AND
  `verify_against_checkpoint(cp, expected_public_key)` (truncation/replacement),
  merging errors (checkpoint errors prefixed `checkpoint:`), adding
  `checkpoint_records` and `checkpoint_valid`.

## CLI
`nirl-omega anchor-verify --ledger PATH (--file ANCHOR.jsonl | --url URL)
[--public-key HEX]`
- `--file` uses FileAnchorSink; `--url` uses HttpAnchorSink (HTTPS required;
  loopback HTTP for dev; bearer token from `NIRL_ANCHOR_TOKEN`).
- Exactly one of `--file`/`--url`; prints verification JSON to stdout, errors
  to stderr; exit 0 only if valid.

## API
`POST /api/v1/ledger/verify-checkpoint` (bearer auth) body:
`{"checkpoint": {...}, "public_key_hex": "..."}` (key optional pin).
Verifies the configured ledger against the supplied signed checkpoint.
No server-side URL fetch (avoids SSRF). Missing ledger -> 404; malformed hex
or checkpoint -> 422.

## Tests
`tests/test_anchor_verify.py`: file sink + CLI valid/wrong-key/truncation/
missing checkpoint/arg validation, local HTTP anchor CLI with token header and
tampered ledger, API valid/wrong-key/unauth/bad hex/bad signature/truncation/
missing ledger.
