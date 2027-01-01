# Server-Side Token-Role Auth (v3.13.0)

## Why
Legacy mode takes the RBAC role from the `X-NIRL-Role` request header, which
lets any holder of the shared bearer token claim `admin`. Token-role mode
binds roles to tokens on the server and ignores the header entirely.

## Configure
- `create_app(token_roles={"<raw-token>": "researcher", ...})` (raw tokens
  hashed in memory with SHA-256), or
- env `NIRL_API_TOKEN_HASHES` = JSON object mapping token hashes to roles:
  `{"<64-hex-sha256>": "researcher", "sha256:<64-hex>": "reviewer"}`.
- v3.47.0: if `NIRL_API_TOKEN_HASHES` is unset, `NIRL_API_TOKEN_HASHES_FILE`
  points to a regular 0600 file containing the same JSON (POSIX group/world
  bits, missing file, invalid JSON, bad hash/role all fail closed with
  ValueError). Explicit `token_roles` arg still takes precedence.
- Valid roles: viewer, researcher, reviewer, admin. Empty dict, unknown role,
  invalid JSON or non-hex hash raise `ValueError` at startup (fail closed).
- `security.hash_token(token)` returns the SHA-256 hex digest.
- Param `token_roles` takes precedence over the env table.

## Token file (v3.43.0)
Legacy single-token resolution order: `create_app(token=...)` arg ->
`NIRL_API_TOKEN` env -> `NIRL_API_TOKEN_FILE` env. The file must be a
regular file, mode 0600 on POSIX (group/world bits refused), containing a
single non-empty token without whitespace; missing/empty/loose/invalid files
raise `ValueError` at startup (fail closed). Prefer this over shell history
or committed env files.

## Behaviour
- Bearer token is hashed and matched in constant time against the table;
  unknown/missing token -> 401.
- The resolved role is the ONLY role checked; `X-NIRL-Role` is ignored, so a
  researcher token cannot read `/api/v1/audit` even with `X-NIRL-Role: admin`.
- `/api/v1/health` and `/api/v1/system/status` report `auth_mode`
  (`token_roles`, `single_token` or `none`).
- Legacy single-token mode still works (existing deployments) for
  compatibility; migrate to token-role mode where possible.

## Tests
`tests/test_token_roles.py`: role binding, header escalation blocked, RBAC
read/write, missing/unknown tokens, env hashed table + `sha256:` prefix,
invalid config fail-closed, legacy mode unchanged.
