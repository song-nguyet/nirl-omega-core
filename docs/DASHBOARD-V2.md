# Dashboard v2 (v3.24.0)

`scripts/build_dashboard.py::build_dashboard(root=".", db_path=None,
audit_log_path=None, ledger_path=None)` renders
`frontend/dashboard/index.html` from the integrated audit report.

## Shown
- institutes (31), engines (30), layers (15), logical institutes 60
  (17 tested / 43 proposed), evidence records, strict ledger validity + head
- protocols validity + tested/proposed counts
- reproducibility audit counts (reproduced / not reproduced)
- audit log present + chain validity
- runtime counts when db_path provided: fabric nodes/edges, memory records,
  workflows, world models, kalman filters, observatory indicators, ingestion entries,
  review cases, campaigns; otherwise explicit "Runtime state not provided."
- limitations rendered as an HTML list (E4 NOT_RUN etc.)

## CLI
`nirl-omega dashboard [--root PATH] [--db PATH] [--audit-log PATH]
[--ledger PATH]` -> prints info JSON summary:
institutes, engines, evidence_records, ledger_valid, ledger_head, layers,
institutes_60, protocols_valid, audit_present, audit_valid, reproduced,
not_reproduced, runtime_present (+ fabric_nodes, workflows, world_models,
review_cases, ingestion_entries, campaigns when runtime present).

## Tests
`tests/test_dashboard_v2.py`: populated runtime/audit/campaign report render
with all sections, no-optional-paths render with honest "not provided" lines,
CLI options.
