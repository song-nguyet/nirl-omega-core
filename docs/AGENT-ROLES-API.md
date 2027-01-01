# Agent Role Registry API (v3.31.0)

The 10 permissioned roles defined in `nirl_omega/agents.py` were previously
library-only; v3.31.0 exposes their definitions (not a runtime).

## Endpoints
- `GET /api/v1/agents` (bearer auth) -> `{count: 10, agents: [...],
  status: "ROLES_DEFINED_RUNTIME_NOT_RUN", note}`.
- `GET /api/v1/agents/{role_id}` -> one role definition or 404.

Each role includes: `role_id`, `title`, sorted `permissions`, sorted
`tool_allowlist`, `budget` (max_tokens, max_cost_usd, max_tasks), `timeout_s`,
`retry` (max_attempts, backoff_s, retryable), `requires_human_gate`.

## Honest status
No agent runtime exists in this core yet; the endpoint explicitly returns
`ROLES_DEFINED_RUNTIME_NOT_RUN` rather than claiming live agents. Permissions
and human gates are definitions used by tests/library code.

## CLI
`nirl-omega agents [--id ROLE_ID]` -> JSON registry or one role; exit 1 for
unknown role.

## Tests
`tests/test_agents_api.py`: 10 roles, independent reviewer permissions/tools/
budget, experiment designer human gate + retry, deterministic sorting, single
role, 404, auth, CLI output.
