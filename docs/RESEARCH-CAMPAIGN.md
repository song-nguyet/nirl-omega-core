# Batch Research Campaign Runner (v3.14.0)

`nirl_omega/campaign.py::run_campaign(...)` runs multiple deterministic labs
and seeds as one auditable campaign.

## Spec validation (before any evidence is written)
JSON/Python list of `{"name": "<lab>", "seeds": [<non-negative int>, ...]}`:
- non-empty list, each item an object
- lab must exist in `nirl_omega.reproduce.EXPERIMENTS`
- non-empty seeds, ints (bool rejected) >= 0
- at most 100 runs
Invalid spec raises `TypeError`/`ValueError` and does NOT create/append the
ledger file.

## Flow
1. Record signed E1 evidence per (lab, seed) in strict `Ledger`.
2. Verify the ledger with the campaign key (`expected_public_key`).
3. Optionally export + verify a signed bundle (`producer=nirl-omega-campaign`).
4. Build the audit report (reruns every record for reproducibility):
   `reproducibility = {reproduced, not_reproduced, not_run}`.
5. Optionally write the Markdown report.

## Returned summary
`campaign_id`, `campaign_name`, `experiments`, `records_recorded`, `passed`,
`failed`, `results` (name, seed, status, result_sha256, record_hash),
`ledger` (path/records/valid/head_hash), `reproducibility`, `bundle`,
`report`, `report_markdown`, `e4: "NOT_RUN"`.

## CLI
`nirl-omega campaign --spec spec.json --ledger PATH --seed-file PATH
[--bundle PATH] [--report REPORT.md] [--db PATH] [--name NAME]`
Exit 1 with JSON error on stderr for missing seed-file, bad JSON or invalid
spec.

## Persistence and API (v3.23.0)
- With `db_path`, the full campaign summary is saved in DurableStore
  runtime_state namespace `campaign`; summary["persisted"] is True.
- `list_campaigns(db_path)` / `get_campaign(campaign_id, db_path)` helpers.
- `GET /api/v1/campaigns` (compact list + count; empty with note when no
  runtime db configured) and `GET /api/v1/campaigns/{campaign_id}` (full
  summary, 404 unknown), bearer auth.
- Audit report runtime includes `campaigns` count and Markdown `Campaigns: N`.

## Honest scope
Simulation/E1 batch runs; deterministic local reruns only, not independent
E3/E4 verification.

## Tests
`tests/test_campaign.py`: batch with 2 labs / 3 seeds + bundle/report,
optional outputs + invalid specs (no partial ledger), CLI roundtrip and
error exit codes.
