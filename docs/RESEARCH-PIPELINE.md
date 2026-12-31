# End-to-End Research Pipeline v1 (v3.8.0)

`nirl_omega/pipeline.py::run_research_pipeline(...)` connects the pieces in
one honest, deterministic flow.

## Flow
1. Create `ResearchProject(title, proposer)`; advance 16 steps through
   `falsification_testing`, stopping BEFORE `independent_verification`
   (index 16). Status: `AWAITING_INDEPENDENT_VERIFICATION`; `e4` and
   `independent_verification` are `NOT_RUN`. Human review is never
   auto-approved.
2. Knowledge Fabric: add nodes `question`, `hypothesis`, `experiment_result`
   and edges `addresses`, `tests` (no unbacked `causes` edge).
3. Scientific Memory: add an `unverified_hypothesis` record with the
   proposer as attribution; never auto-promoted.
4. Run a deterministic lab experiment from `nirl_omega.reproduce`
   (`experiment` name, `experiment_seed`) and append signed **E1** evidence
   to a strict Ed25519 `Ledger`.
5. If `db_path` is given: fabric/memory use SQLite and the workflow state is
   saved in `runtime_state` (visible via API after restart).
6. Optional `bundle_path`: export/verify a signed evidence bundle.
7. Always build the audit report; optional `report_path` writes Markdown.

## Returned summary
`project_id`, `title`, `proposer`, `steps_completed` (16), `step_index`,
`next_step` (`independent_verification`), `status`,
`independent_verification`/`e4` (`NOT_RUN`), `experiment` (name, seed,
status, result_sha256, record_hash), `ledger` (path, records, valid,
head_hash), `fabric` (nodes, edges), `memory` (record_id, category,
promoted=False), `bundle` (or None), `report` counts, `report_markdown`.

## CLI
`nirl-omega pipeline --title T --proposer P [--experiment NAME]
[--experiment-seed N] --ledger PATH --seed-file PATH [--db PATH]
[--bundle PATH] [--report REPORT.md]`
`--seed-file` is required (signing key never sent over API); failures print
JSON to stderr and exit 1.

## Limitations
Simulation/E1 only; independent verification, human review, E3/E4 are not
performed; no AGI/discovery claims.

## Tests
`tests/test_pipeline.py`: full flow with bundle/report and API visibility
after restart, optional outputs + invalid experiment error, CLI roundtrip
and missing seed-file exit code.
