# Federation Connector Metadata API/CLI (v3.45.0)

Read-only metadata for the 7 federation connectors defined in
`nirl_omega/federation.py`; these endpoints/commands make NO network calls.

## API (bearer auth)
- `GET /api/v1/federation/connectors` -> `{count: 7, connectors: [...], note}`
- `GET /api/v1/federation/connectors/{name}` -> one metadata record or 404

Fields per connector: `name`, `source`, `license`, `access_policy`,
`rate_limit`, `kind`, `url` (None when no keyless public API is available,
e.g. materials-project).

## CLI
`nirl-omega connectors [--name NAME]` -> JSON list or one record; unknown
name exits 1.

## Tests
`tests/test_connectors_api.py`: count/names, NOAA fields, materials-project
url None, single/404/401, CLI list/single/unknown.
