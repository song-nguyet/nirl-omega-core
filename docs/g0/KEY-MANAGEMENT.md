# Evidence Ledger key management & external anchoring (G0-3)

## Rules
- Strict signed mode is the default: `Ledger(path)` can read/verify, but
  `append()` without `signing_seed` raises `LedgerError` (fail closed).
- Unsigned records exist only via explicit `Ledger(path, strict=False,
  allow_unsigned=True)` (tests) and are marked `signing_mode="unsigned-test"`;
  strict verification rejects them.
- The signing seed (32 bytes) lives OUTSIDE the repo, in a `0600` file
  (`save_seed_file` / `load_seed_file`; loading a group/world-readable seed
  file fails closed). Never commit a seed, never paste it in chat/issues.
- Pin the signer when verifying: `verify(expected_public_key=...)` or
  `trusted_public_keys=[...]` during rotation. An internally-consistent
  attacker chain with a different key is rejected only when pinned.

## CLI (v3.25.0)
- `nirl-omega keygen --out PATH` — creates a new 0600 seed file (refuses
  overwrite), prints public key + fingerprint; never prints the seed value.
- `nirl-omega key-info --seed-file PATH [--ledger PATH]` — prints public
  key/fingerprint (unsafe permissions/missing file fail closed); with
  `--ledger` also lists ledger records, matching-key count and signer
  fingerprints/public keys with record counts.

## Rotation
1. Generate new seed (`generate_seed()`), store `0600` outside repo.
2. Publish new public key + fingerprint (`key_fingerprint`) in repo docs.
3. Verify old+new with `trusted_public_keys=[old, new]` during transition.
4. Retire old seed to offline backup; never delete evidence signed with it.

## External anchoring
`Ledger.checkpoint()` returns a signed (head_hash, record_count) checkpoint.
Publish it via an `AnchorSink` to somewhere the ledger writer cannot
silently rewrite (separate host, signed git tag, transparency log).
`FileAnchorSink` is the reference implementation; a same-host file is NOT
external anchoring until copied/backed up externally (stated honestly).
`verify_against_checkpoint()` detects tail truncation and wholesale
history replacement against the anchored checkpoint.
Status: interface + file sink implemented/tested; a real external anchor
service is NOT_RUN (owner decision). v3.18.0 adds `anchor-verify` CLI and
`POST /api/v1/ledger/verify-checkpoint` (see `docs/ANCHOR-VERIFY.md`).

## Legacy migration checkpoint (2026-12-31)
The 21 records in `evidence/ledger/ledger.jsonl` were appended on
2026-12-30, before G0-3 strict signing existed, so they are unsigned and
strict verification rejected all of them (31/12 review finding).
`evidence/checkpoints/migration-2026-12-31.json` is a signed migration
checkpoint pinning all 21 record hashes. History was NOT rewritten.
Honest scope: the checkpoint attests the records are unchanged since
2026-12-31; it does not retroactively prove the originally-unsigned
records were authentic when written. Signing key fingerprint:
`1ed52c02605e1914` (public key inside the checkpoint file; seed stored
outside the repo, 0600). Strict `Ledger(...).verify()` auto-discovers
`evidence/checkpoints/migration-*.json`; pin with
`verify(expected_public_key=...)` for signer identity. Unsigned records
beyond checkpoint coverage, and `unsigned-test` records, are still
rejected in strict mode. External anchoring of this checkpoint remains
NOT_RUN.
