# evidence/checkpoints

Signed checkpoint interface; local hash chain is not tamper-proof without external anchoring.

`migration-2026-12-31.json`: signed migration checkpoint pinning the 21
pre-G0-3 unsigned legacy record hashes (see docs/g0/KEY-MANAGEMENT.md).
Strict ledger verification auto-discovers `migration-*.json` here.
