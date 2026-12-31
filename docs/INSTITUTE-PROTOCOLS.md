# 60 Logical Institute Protocol Registry (v3.11.0)

`nirl_omega/infinity/protocols.py` gives every one of the 60 logical
institutes a deterministic, hash-sealed protocol scaffold. These are logical
research modules, **not real institutions** and not claims of capability.

## Record fields
- `institute_id`, `name`, `division`, `kind`, `status` (tested/proposed)
- `methodology` per division (physics/cosmology, mathematics, life sciences,
  AI/technology, earth/environment, society/interdisciplinary)
- `falsification_requirement` (general + protocol-specific rejection rule)
- `evidence_levels` E0-E4
- `risk_domain` (biological / physical / dual_use / human_subjects / cyber /
  standard) and `risk_policy` from the governance risk policies
- `acceptance_criteria` (falsifiable condition, baseline, signed ledger,
  limitations preserved, E4 unaffiliated reviewer)
- `execution`: `tested` for the 17 tested logical institutes; `NOT_RUN` +
  "proposed ... no runnable local lab" for the 43 proposed ones
- `protocol_hash`: sha256 over the canonical record (detects alteration)

## Verification
`verify_protocols(records=None)` -> `{valid, errors, count, tested, proposed,
divisions}`; recomputes every hash and checks falsification/status fields.

## CLI and API
- `nirl-omega institutes60 [--id INST-01]`
- `GET /api/v1/infinity/institutes` (summary + validation)
- `GET /api/v1/infinity/institutes/{institute_id}` (full protocol; 404 unknown)
All API routes require the bearer token.

## Tests
`tests/test_institute_protocols.py`: counts/status honesty, deterministic
hashes + tamper detection, risk-domain mapping, lookup errors, API and CLI.
