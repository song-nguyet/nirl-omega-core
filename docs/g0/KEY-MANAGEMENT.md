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
service is NOT_RUN (owner decision).
