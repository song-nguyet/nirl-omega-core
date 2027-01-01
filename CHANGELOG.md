# Changelog

## v3.50.0 — 2026-01-01 (Claims + review-cases list filters)
- `GET /api/v1/claims` adds exact filters `status` (validated against claim
  status vocabulary -> 422 invalid), `proposer`, `source_repo`, applied
  before total/pagination; response adds `filters`.
- `GET /api/v1/review-cases` adds exact filters `author`, `claim_id` applied
  before total/pagination; response adds `filters`.
- Tests: +2 (225 passed, 1 skipped full suite). Docs:
  CLAIM-REGISTRY / REVIEW-CASES-API updated.

## v3.49.0 — 2026-01-01 (Audit log filters)
- `GET /api/v1/audit` adds exact filters `actor`, `action`, `outcome` applied
  before total/pagination; response adds `filters` object.
- Tests: +1 (223 passed, 1 skipped full suite). Docs:
  `docs/AUDIT-LOG.md` updated.

## v3.48.0 — 2026-01-01 (Observatory indicators list API)
- API: `GET /api/v1/infinity/observatory/indicators?limit=&offset=` (bearer
  auth) returns paginated indicator summaries sorted by indicator_id with
  observation counts and first/last year; count/total/limit/offset contract,
  invalid params 422.
- Tests: +1 (222 passed, 1 skipped full suite). Docs:
  `docs/OBSERVATORY-ANALYTICS.md` updated.

## v3.47.0 — 2026-01-01 (Hashed token table from 0600 file)
- `create_app` token-role hashes can come from env `NIRL_API_TOKEN_HASHES`
  (JSON) or, when that is unset, `NIRL_API_TOKEN_HASHES_FILE` (regular 0600
  file containing the same JSON; loose permissions/missing/invalid JSON fail
  closed with ValueError). Explicit `token_roles` arg still wins.
- Tests: +3 (221 passed, 1 skipped full suite). Docs:
  `docs/TOKEN-ROLES.md` updated.

## v3.46.0 — 2026-01-01 (List APIs for World Model v0 and Kalman filters)
- API: `GET /api/v1/infinity/world-model` and `GET /api/v1/infinity/kalman`
  (bearer auth) return paginated snapshots sorted by model_id with
  count/total/limit/offset contract; works after restart with durable runtime
  db.
- Tests: +1 (218 passed, 1 skipped full suite). Docs:
  WORLD-MODEL-OBSERVATORY / KALMAN-FILTER updated.

## v3.45.0 — 2026-01-01 (Federation connector metadata API/CLI)
- `federation.connector_metadata/list_connectors` expose the 7 connector
  definitions (source, license, access policy, rate limit, kind, url) with no
  network calls.
- API: `GET /api/v1/federation/connectors`,
  `GET /api/v1/federation/connectors/{name}` (bearer auth; 404 unknown).
- CLI: `nirl-omega connectors [--name NAME]`.
- Tests: +1 (217 passed, 1 skipped full suite). Docs:
  `docs/FEDERATION-CONNECTORS.md`.

## v3.44.0 — 2026-01-01 (Audit pagination + single ledger record by hash)
- `GET /api/v1/audit` adds `offset` and returns `{events, count, total,
  limit, offset, chain}`; pages walk backwards from newest in chronological
  order within each page; same pagination contract (limit capped 200, 422 on
  invalid).
- `GET /api/v1/ledger/records/{record_hash}` returns the full record by
  64-hex hash (422 malformed hash, 404 not found / missing ledger).
- Tests: +2 (216 passed, 1 skipped full suite). Docs:
  AUDIT-LOG / LEDGER-RECORDS-API updated.

## v3.43.0 — 2026-01-01 (API token from 0600 file)
- `create_app` resolves the legacy single token in order: explicit `token=`
  arg -> env `NIRL_API_TOKEN` -> env `NIRL_API_TOKEN_FILE` (regular file,
  POSIX 0600 required, single non-whitespace token; fails closed with
  ValueError on missing/empty/loose-permission/directory/invalid content).
- Tests: +3 (214 passed, 1 skipped full suite). Docs:
  `docs/TOKEN-ROLES.md` updated.

## v3.42.0 — 2026-01-01 (Report/dashboard include Kalman filter runtime state)
- Report runtime now counts persisted `kalman` filters + validates each via
  `KalmanFilter.from_state` (`kalman_filters`, `kalman_filters_valid`),
  adds Markdown `Kalman filters: N (valid: M)`.
- Dashboard v2 runtime line/info includes `Kalman filters` count.
- Tests: updated dashboard v2 + report v2 (211 passed, 1 skipped full suite).

## v3.41.0 — 2026-01-01 (Selftest API endpoint)
- API `GET /api/v1/system/selftest` (bearer auth) runs `run_selftest` against
  the configured ledger path, optional runtime db and audit log path;
  returns {status, failed, checks} with HTTP 200 (status FAIL included, no
  exception leak); optional artifacts absent -> NOT_RUN.
- Tests: +1 (211 passed, 1 skipped full suite). Docs:
  `docs/SELFTEST.md` updated.

## v3.40.0 — 2026-01-01 (nirl-omega selftest CLI)
- New `nirl_omega/selftest.py::run_selftest(ledger_path, db_path,
  audit_log_path)`: quick deterministic checks for institutes (31),
  registries (15/60/12/10, 17 tested/43 proposed), protocols (60 hash-sealed),
  experiments (13), engines (30 + falsification), deterministic lab rerun hash
  equality; optional ledger strict verify / runtime SQLite integrity / audit
  chain verify (absent -> NOT_RUN; tampered -> FAIL).
- CLI `nirl-omega selftest [--ledger PATH] [--db PATH] [--audit-log PATH]`
  prints JSON, exit 1 if any check FAIL.
- Tests: +2 (210 passed, 1 skipped full suite). Docs:
  `docs/SELFTEST.md`.

## v3.39.0 — 2026-01-01 (Audit checkpoint verification API)
- API `POST /api/v1/audit/verify-checkpoint` (role `view_audit`, reviewer/
  admin) body `{checkpoint, public_key_hex?}` verifies the live audit chain
  against a client-supplied signed checkpoint (signature/key pin, truncation,
  replacement, chain validity); bad hex -> 422; viewer 403; unauth 401.
- Tests: +1 (208 passed, 1 skipped full suite). Docs:
  `docs/AUDIT-LOG.md` updated.

## v3.38.0 — 2026-01-01 (Signed audit-log checkpoints: Ed25519 truncation/replacement detection)
- `AuditLog.checkpoint(signing_seed)` signs (events, head_hash, timestamp)
  with Ed25519; `verify_against_checkpoint(cp, expected_public_key)`
  verifies checkpoint signature/key pin, detects truncation and wholesale
  history replacement, and includes chain validity.
- CLI: `audit-checkpoint --log PATH --seed-file PATH --out FILE` (signed
  checkpoint JSON, refuses overwrite); `audit-verify --log PATH
  [--checkpoint FILE] [--public-key HEX]` verifies chain (+ checkpoint if
  given), exit 1 on any failure.
- Tests: +2 (207 passed, 1 skipped full suite). Docs:
  `docs/AUDIT-LOG.md` updated.

## v3.37.0 — 2026-01-01 (Review-case CLI)
- CLI: `review-case-add --db PATH --claim-id --title --author
  [--affiliation] [--agent ...]`, `review-cases-list --db`, `review-case-show
  --db --id`, `review-case-evidence --db --id --kind --reference
  [--submitted-by]`, `review-case-approve --db --id --level --reviewer
  [--affiliation --coi --affiliated]`. Enforces the same ReviewManager E0-E4
  gates and persists cases in DurableStore namespace `review_case`.
- Tests: +1 (205 passed, 1 skipped full suite). Docs:
  `docs/REVIEW-CASES-API.md` updated.

## v3.36.0 — 2026-01-01 (Claim registry CLI)
- CLI: `claims-add --db PATH --claim-id --statement --provenance
  [--source-repo --commit-sha --proposer]`, `claims-list --db`, `claims-show
  --db --id`, `claims-set-status --db --id --status --evidence-ref ... 
  --reviewer --coi` (appendable evidence refs). Uses ClaimRegistry gates
  (evidence/reviewer/COI/no self-review) and persists in DurableStore
  runtime_state namespace `claim`.
- Tests: +1 (204 passed, 1 skipped full suite). Docs:
  `docs/CLAIM-REGISTRY.md` updated.

## v3.35.0 — 2026-01-01 (Read-only ledger records API)
- `GET /api/v1/ledger/records` (bearer auth): paginated read-only view of
  the configured ledger with filters `status`, `evidence_level`, `claim_id`,
  `full` (default summary excludes raw_result), limit/offset per pagination
  contract (default limit 50, max 200), responses include total/count/limit/
  offset/filters. Invalid filter values/limit/offset -> 422; missing ledger
  404.
- Tests: +1 (203 passed, 1 skipped full suite). Docs:
  `docs/LEDGER-RECORDS-API.md`.

## v3.34.0 — 2026-01-01 (Unscented Kalman Filter library)
- New `nirl_omega/infinity/ukf.py::UnscentedKalmanFilter`: nonlinear
  predict(f, Q) / observe(h, z, R) via deterministic sigma points
  (unscented transform, no Jacobians), configurable alpha/beta/kappa,
  full covariance with PSD checks, hash-chained history, snapshot copies,
  to_state/from_state. Python API (callables Python-only); honest scope note.
- Tests: +3 (202 passed, 1 skipped full suite). Docs:
  `docs/KALMAN-FILTER.md` extended.

## v3.33.0 — 2026-01-01 (Extended Kalman Filter library, full covariance)
- New `nirl_omega/infinity/ekf.py::ExtendedKalmanFilter`: nonlinear
  predict(f, F_jacobian, Q) / observe(h, H_jacobian, z, R) with first-order
  linearization, full covariance + Joseph form, validation, hash-chained
  history, snapshot copies, to_state/from_state. Python API (callables are
  not exposed over JSON API); honest scope note.
- Tests: +3 (199 passed, 1 skipped full suite). Docs:
  `docs/KALMAN-FILTER.md` extended.

## v3.32.0 — 2026-01-01 (Rate-limit buckets per valid bearer token)
- API middleware now keys the sliding-window rate limiter by the SHA-256
  prefix of a VALID bearer token (`token:<16hex>`), so valid tokens get
  independent buckets on the same IP; invalid tokens and anonymous requests
  fall back to the IP bucket (unique garbage tokens cannot create buckets).
- Tests: +3 (196 passed, 1 skipped full suite). Docs:
  `docs/RATE-LIMITING.md`.

## v3.31.0 — 2026-01-01 (Agent role definitions exposed via API/CLI)
- `nirl_omega/agents.py`: `role_summary/list_roles/get_role` serialize the 10
  existing RoleSpec definitions (permissions, tool allowlist, budgets,
  timeout, retry policy, human gate).
- API `/api/v1/agents` now returns the 10 role definitions with honest
  `status: ROLES_DEFINED_RUNTIME_NOT_RUN` (previously an empty NOT_RUN list);
  `GET /api/v1/agents/{role_id}` returns one role or 404.
- CLI `nirl-omega agents [--id ROLE]`.
- Tests: +2 (193 passed, 1 skipped full suite). Docs:
  `docs/AGENT-ROLES-API.md`.

## v3.30.0 — 2026-01-01 (Pipeline registers NOT_RUN claim + dashboard claims)
- Pipeline v3 registers a claim in ClaimRegistry for the recorded E1
  evidence (`CLAIM-<project_id>`, provenance links project + ledger record +
  E1 simulation), status always NOT_RUN with empty history (reviewer must
  set status; no self-certification). Summary adds `claim`
  {claim_id,status,history_len,provenance,note}; persisted in `claim`
  namespace when db_path set and visible via GET /api/v1/claims/{id}.
- Dashboard v2 runtime line/info adds Claims count from report.
- Tests: updated pipeline + dashboard v2 assertions (191 passed, 1 skipped).
  Docs: RESEARCH-PIPELINE / DASHBOARD-V2 updated.

## v3.29.0 — 2026-01-01 (API pagination: limit/offset with max_page_size)
- Database `_list` + list_* support offset; API list endpoints accept
  `limit` (default 100, capped at RESOURCE_LIMITS max_page_size=200) and
  `offset` (>=0), returning page + `count` (page length), `total`, `limit`,
  `offset`; invalid params -> 422.
- Applied to DB lists (/projects, /hypotheses, /experiments, /evidence,
  /reviews), in-memory/service lists (/review-cases, /claims, /campaigns,
  /ingestion with connector filter preserved).
- Tests: +2 (191 passed, 1 skipped full suite). Docs:
  `docs/API-PAGINATION.md`.

## v3.28.0 — 2026-01-01 (Runtime JSON export/import with runtime_state + CLI)
- DurableStore `export_json` now includes all `runtime_state` rows
  (namespace, item_id, payload, version, updated_at) in the checksummed
  export; `import_json` verifies checksum (accepts legacy nodes/edges/memory
  checksums for old exports) and restores runtime_state entries via
  save_state.
- CLI: `runtime-export --db PATH --out FILE` (refuses overwrite; prints
  checksum/counts) and `runtime-import --input FILE --db NEW_PATH` (refuses
  existing destination; validates checksum before import and removes a
  newly-created destination file on failure).
- Tests: +2 (189 passed, 1 skipped full suite). Docs:
  `docs/RUNTIME-BACKUP.md` updated.

## v3.27.0 — 2026-01-01 (Claim registry with evidence-gated transitions + API)
- New `nirl_omega/claims.py`: `ClaimRegistry` with claim status vocabulary
  CONFIRMED/REJECTED/INCONCLUSIVE/NOT_RUN; new claims start NOT_RUN; status
  changes require >=1 evidence reference, independent reviewer (proposer
  cannot self-review), and COI declaration; full history append-only.
- API: `POST/GET /api/v1/claims`, `GET /api/v1/claims/{id}`,
  `POST /api/v1/claims/{id}/status` (reviewer only); durable via
  runtime_state namespace `claim`; report runtime adds claims count +
  Markdown `Claims: N`.
- Tests: +2 (187 passed, 1 skipped full suite). Docs:
  `docs/CLAIM-REGISTRY.md`.

## v3.26.0 — 2026-01-01 (Runtime SQLite info/backup/restore CLI)
- CLI: `runtime-info --db PATH` (integrity, schema_version, nodes/edges/
  memory counts, runtime_state namespace counts), `runtime-backup --db PATH
  --out FILE` (integrity-checked SQLite backup with sha256/bytes; refuses
  overwrite), `runtime-restore --backup FILE --db PATH` (verifies backup
  integrity, refuses to overwrite destination, returns restored integrity).
  All fail closed with exit 1 + JSON error on missing/corrupt files.
- Tests: +2 (185 passed, 1 skipped full suite). Docs:
  `docs/RUNTIME-BACKUP.md`.

## v3.25.0 — 2026-01-01 (Ed25519 key management CLI)
- CLI `keygen --out PATH`: generates seed, writes 0600 file (refuses
  overwrite), prints public key + key fingerprint only (seed value never
  printed).
- CLI `key-info --seed-file PATH [--ledger PATH]`: loads seed fail-closed
  (permission check), prints public key/fingerprint; with `--ledger` reports
  record count, how many records match this key fingerprint, and all signer
  fingerprints/public keys with record counts.
- Tests: +2 (183 passed, 1 skipped full suite). Docs:
  `docs/g0/KEY-MANAGEMENT.md` updated.

## v3.24.0 — 2026-01-01 (Dashboard v2 from integrated report)
- `scripts/build_dashboard.py` now builds the static dashboard from
  `build_report(...)`: protocols validity, reproducibility counts, audit
  presence/validity, runtime/ingestion/review/campaign counts, limitations
  list, plus previous institutes/engines/ledger sections. Signature
  `build_dashboard(root, db_path=None, audit_log_path=None, ledger_path=None)`.
- CLI `nirl-omega dashboard [--root PATH] [--db PATH] [--audit-log PATH]
  [--ledger PATH]` passes options to the renderer and prints info JSON.
- Tests: +3 (181 passed, 1 skipped full suite). Docs:
  `docs/DASHBOARD-V2.md`.

## v3.23.0 — 2026-01-01 (Durable campaign history + campaigns API + report)
- `run_campaign(..., db_path=...)` persists its full summary in DurableStore
  runtime_state namespace `campaign` and sets `persisted: true` (false when
  no db_path). New `list_campaigns(db_path)` and `get_campaign(id, db_path)`.
- API: `GET /api/v1/campaigns` (compact list + count; honest empty note when
  no runtime db configured) and `GET /api/v1/campaigns/{campaign_id}` (full
  summary; 404 unknown), bearer auth.
- Report runtime adds `campaigns` count and Markdown `Campaigns: N` line.
- Tests: +2 (178 passed, 1 skipped full suite). Docs:
  `docs/RESEARCH-CAMPAIGN.md` / `docs/RESEARCH-REPORT.md` updated.

## v3.22.0 — 2026-01-01 (Pipeline v2: attaches E0/E1 review case, no self-approval)
- `run_research_pipeline` now creates a `ReviewManager` case for the recorded
  E1 evidence and attaches proposer-submitted evidence: claim_statement,
  falsification_condition, simulation_record (ledger record + result hash),
  baseline_record. Case stays at current_level None (approved False,
  missing_for_e1 []) so an independent reviewer must approve; no self-approval.
- Summary adds `review_case` {case_id, current_level, evidence_kinds,
  missing_for_e1, approved, note}; case persisted in `review_case` namespace
  when db_path is used and visible via `GET /api/v1/review-cases/{id}`.
- Tests: updated pipeline assertions (176 passed, 1 skipped full suite).
- Docs: `docs/RESEARCH-PIPELINE.md` updated.

## v3.21.0 — 2026-01-01 (Report v2: protocols, audit, ingestion, review cases)
- `build_report(..., audit_log_path=None)` now includes: `protocols`
  (verify_protocols 60/17/43), `audit` chain verification (present/valid,
  tampered audit flagged fail-closed; missing path/file labelled), and in
  runtime: `ingestion` entry count/verification + `review_cases` count,
  valid serialization count and level distribution.
- Markdown report adds `## Protocols` and `## Audit Log` sections and
  ingestion/review lines in `## Runtime`.
- API `GET /api/v1/report` passes configured audit log path.
- Tests: +2 (176 passed, 1 skipped full suite). Docs:
  `docs/RESEARCH-REPORT.md` updated.

## v3.20.0 — 2026-01-01 (Review-case API wiring ReviewManager E0-E4 gates)
- `ReviewCase.from_dict` serialization; API now exposes the full independent
  review engine (previously only a simple DB reviews endpoint):
  `POST/GET /api/v1/review-cases`, `GET /review-cases/{id}`,
  `POST /review-cases/{id}/evidence`, `POST /review-cases/{id}/approve`.
- Gates enforced server-side: evidence kinds validated, levels sequential
  E0->E4, missing evidence rejected, COI declaration mandatory, E4 rejects
  author/agent self-approval, declared affiliates and same-affiliation
  reviewers. RBAC: create/evidence researcher, approve reviewer.
- Durable: cases persisted in runtime_state namespace `review_case` when
  `fabric_db_path` set and reloaded on restart.
- Tests: +2 (174 passed, 1 skipped full suite). Docs:
  `docs/REVIEW-CASES-API.md`.

## v3.19.0 — 2026-01-01 (RTS Kalman smoother)
- `nirl_omega/infinity/kalman.py::smooth_trajectory(mean, covariance, steps)`
  implements the Rauch-Tung-Striebel linear-Gaussian smoother: forward
  filter (predict F/Q, observe H/z/R, Joseph form) then backward RTS pass
  producing smoothed means/covariances/uncertainties for all t=0..T, with
  filtered trajectory alongside. Validates all shapes/symmetry/PD/PSD.
- API: `POST /api/v1/infinity/kalman/smooth` (researcher role; stateless;
  max 500 steps).
- Tests: +4 (172 passed, 1 skipped full suite). Docs:
  `docs/KALMAN-FILTER.md` extended.

## v3.18.0 — 2026-01-01 (Anchored ledger verification: CLI, API, sink helper)
- `Ledger.verify_against_sink(sink, expected_public_key)` fetches latest
  checkpoint and combines strict ledger verification (edited records/bad
  signatures) with checkpoint verification (tail truncation / wholesale
  replacement), returning merged errors + `checkpoint_valid`.
- CLI: `nirl-omega anchor-verify --ledger PATH (--file ANCHOR.jsonl |
  --url HTTPS_ANCHOR) [--public-key HEX]` (token via NIRL_ANCHOR_TOKEN; exit 1
  on invalid/missing checkpoint).
- API: `POST /api/v1/ledger/verify-checkpoint` body
  `{checkpoint, public_key_hex?}` (bearer auth; validates ledger against a
  client-supplied signed checkpoint without server-side URL fetching/SSRF).
- Tests: +3 (168 passed, 1 skipped full suite). Docs:
  `docs/ANCHOR-VERIFY.md`.

## v3.17.0 — 2026-01-01 (4 more measured engines: 26 -> 30)
- New engines in `nirl_omega/infinity/engines.py`:
  `spearman_correlation` (average-rank ties), `fft_spectrum` (detrended
  one-sided FFT, dominant non-DC frequency + power), `pca_variance` (SVD
  explained variance ratios + cumulative), `markov_stationary` (row-stochastic
  validation + power iteration, NOT_RUN if periodic/non-convergent).
- Engine count now 30; API/engine registry/report/dashboard reflect it.
- Tests: +4 (165 passed, 1 skipped full suite); updated count assertions.
  Docs: `docs/ENGINES-30.md`, OMEGA-INFINITY/README updated.

## v3.16.0 — 2026-01-01 (API hardening: security headers, request IDs, body limit)
- API middleware now stamps security headers on every response
  (`X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
  `Cache-Control: no-store`, `X-Frame-Options: DENY`, unique `X-Request-ID`)
  including 413/429 error responses.
- Enforces `max_request_bytes` (default RESOURCE_LIMITS 1 MiB; override via
  `create_app(max_request_bytes=...)`, invalid config fails closed): declared
  Content-Length over limit -> 413 `request_too_large` audited with request_id;
  malformed/negative Content-Length -> 400 audited.
- Audit event detail now carries `request_id`; health remains un-audited but
  still gets headers.
- Tests: +4 (161 passed, 1 skipped full suite). Docs:
  `docs/API-HARDENING.md`.

## v3.15.0 — 2026-12-31 (Federation ingestion cache with offline replay)
- New `nirl_omega/ingestion.py`: `IngestionStore` caches fetched connector
  records with `record_sha256` + `entry_sha256` (hash-sealed envelope),
  `store_record`, `ingest(connector)` (real federation fetch), `get_entry`,
  `list_entries(connector)`, `verify_entry`, `verify_all`,
  `replay_offline(entry)` (verifies integrity and labels replay as NOT a
  fresh network fetch); durable via DurableStore namespace `ingestion`.
- CLI: `ingest --connector|--input JSON [--db]`, `ingest-list`, `ingest-verify`,
  `ingest-replay --id`.
- API: `GET /api/v1/ingestion`, `GET /api/v1/ingestion/{id}`,
  `GET /api/v1/ingestion/{id}/replay` (bearer auth).
- Tests: +4 (157 passed, 1 skipped full suite). Docs:
  `docs/FEDERATION-INGESTION.md`.

## v3.14.0 — 2026-12-31 (Batch research campaign runner)
- New `nirl_omega/campaign.py`: `run_campaign(spec, ledger_path,
  signing_seed, campaign_name, bundle_path, report_path, db_path)` validates
  `[{"name": lab, "seeds": [..]}]` BEFORE writing anything (unknown lab,
  empty/negative/bool seeds, non-list, >100 runs rejected; no partial ledger
  on invalid spec), records signed E1 evidence for every (lab, seed), reruns
  reproducibility audit, optionally exports/verifies signed bundle and writes
  Markdown report; reports `e4: NOT_RUN`.
- CLI: `nirl-omega campaign --spec spec.json --ledger PATH --seed-file PATH
  [--bundle PATH] [--report REPORT.md] [--db PATH] [--name NAME]`.
- Tests: +3 (153 passed, 1 skipped full suite). Docs:
  `docs/RESEARCH-CAMPAIGN.md`.

## v3.13.0 — 2026-12-31 (Server-side token-role auth + hashed token table)
- Security fix/hardening: new token-role auth mode binds each bearer token to
  a server-side role and COMPLETELY ignores the client-supplied X-NIRL-Role
  header (prevents privilege escalation via header spoofing). Configure with
  `create_app(token_roles={raw_token: role})` or env
  `NIRL_API_TOKEN_HASHES` JSON `{sha256_hex|sha256:<hex>: role}`; invalid
  config fails closed at startup. `security.hash_token` helper added.
- Legacy single-token mode (env NIRL_API_TOKEN + X-NIRL-Role header) remains
  for compatibility; `/health` and `/system/status` now report `auth_mode`.
- Tests: +4 (150 passed, 1 skipped full suite). Docs: `docs/TOKEN-ROLES.md`.

## v3.12.0 — 2026-12-31 (Persistent hash-chained API audit log)
- `AuditLog` reloads existing JSONL on startup, validates/continues the
  SHA-256 hash chain, and fails closed on malformed JSON or a tampered chain.
- API: `create_app(audit_log_path=...)` / `NIRL_AUDIT_LOG` persists API audit
  events across restarts; health endpoint polling is not audited.
- New RBAC permission `view_audit` (reviewer/admin) and endpoint
  `GET /api/v1/audit?limit=100` returning events + chain validity.
- CLI: `nirl-omega audit-verify --log PATH` (exit 1 on missing/invalid).
- Tests: +3 (146 passed, 1 skipped full suite). Docs:
  `docs/AUDIT-LOG.md`.

## v3.11.0 — 2026-12-31 (60 logical institute protocol registry)
- New `nirl_omega/infinity/protocols.py`: deterministic, hash-sealed protocol
  scaffold for all 60 logical institutes (division methodology, falsification
  requirement, evidence levels, risk domain/policy, acceptance criteria,
  execution label). 17 tested / 43 proposed; proposed protocols are explicitly
  NOT_RUN (no runnable local lab). `verify_protocols` detects altered records.
- CLI: `institutes60 [--id INST-01]`.
- API: `GET /api/v1/infinity/institutes` and
  `GET /api/v1/infinity/institutes/{institute_id}` (bearer auth).
- Tests: +3 (143 passed, 1 skipped full suite). Docs:
  `docs/INSTITUTE-PROTOCOLS.md`.

## v3.10.0 — 2026-12-31 (Observatory v1 long-horizon analytics)
- `CivilizationObservatory` adds: `mann_kendall` (tie-corrected normal-approx
  trend test: S/tau/z/p/trend, NOT_RUN <3 points), `theil_sen_ci`
  (seeded bootstrap CI), `changepoint` (single mean shift, NOT_RUN <4),
  `composite_series` (weighted multi-year descriptive series).
- API: `GET /api/v1/infinity/observatory/indicators/{id}/analysis`,
  `POST /api/v1/infinity/observatory/composite-series`.
- Tests: +3 (140 passed, 1 skipped full suite). Docs:
  `docs/OBSERVATORY-ANALYTICS.md`.

## v3.9.0 — 2026-12-31 (World Model v1: full-covariance Kalman filter)
- New `nirl_omega/infinity/kalman.py`: `KalmanFilter` with full covariance
  matrix, linear predict (F/Q), measurement update (H/R/z) using the Joseph
  form for stability, PSD/PD/symmetry/shape validation, hash-chained
  provenance history, snapshot copies, `to_state/from_state`.
- API: `POST /api/v1/infinity/kalman`, `GET .../kalman/{id}`,
  `POST .../kalman/{id}/predict`, `POST .../kalman/{id}/observe`
  (researcher writes; durable across restart via runtime_state namespace
  `kalman`).
- Tests: +4 (137 passed, 1 skipped full suite). Docs:
  `docs/KALMAN-FILTER.md`.

## v3.8.0 — 2026-12-31 (End-to-end research pipeline v1)
- New `nirl_omega/pipeline.py`: `run_research_pipeline(...)` runs an honest
  end-to-end flow: 22-step workflow advanced through 16 steps and stopped
  BEFORE independent_verification/human_review/publication (status
  AWAITING_INDEPENDENT_VERIFICATION, E4 NOT_RUN), deterministic lab
  experiment -> signed E1 evidence in strict ledger, knowledge fabric
  nodes/edges, scientific memory unverified_hypothesis (never auto-promoted),
  durable workflow/fabric/memory when db_path given, optional signed bundle
  and Markdown/JSON audit report.
- CLI: `nirl-omega pipeline --title ... --proposer ... [--experiment ...]
  [--experiment-seed N] --ledger PATH --seed-file PATH [--db PATH]
  [--bundle PATH] [--report REPORT.md]` (seed-file required, exit 1 on error).
- Tests: +3 (133 passed, 1 skipped full suite). Docs:
  `docs/RESEARCH-PIPELINE.md`.

## v3.7.0 — 2026-12-31 (Integrated research report + reproducibility audit)
- New `nirl_omega/report.py`: `build_report(ledger_path, db_path, root)`
  collects institute validation, registry honesty counts (15 layers, 60
  logical institutes 17 tested/43 proposed, 26 engines), strict ledger
  verification with status/level counts, reproducibility rerun audit of every
  ledger record carrying experiment/seed/result_sha256, durable runtime
  snapshot (fabric nodes/edges, memory, workflow/world-model validity,
  observatory summary) and explicit limitations (E4 NOT_RUN, etc.).
- `render_markdown(report)` / `write_markdown`, deterministic JSON output.
- CLI: `nirl-omega report [--ledger PATH] [--db PATH] [--out REPORT.md]`.
- API: `GET /api/v1/report` (bearer auth; uses configured ledger path and
  optional fabric db path).
- Tests: +3 (130 passed, 1 skipped full suite). Docs:
  `docs/RESEARCH-REPORT.md`.

## v3.6.0 — 2026-12-31 (Reproducibility runner + signed E1 lab evidence)
- New `nirl_omega/reproduce.py`: registry of 13 deterministic simulation labs,
  `run_experiment(name, seed)` with canonical sha256 result hash +
  source hash, `reproduce(name, seed, expected_sha256)` verdict,
  `record_experiment` appends signed E1 evidence to strict Ledger (raw_result
  carries experiment/seed/result_sha256; labelled SIMULATION; local rerun is
  E1, not independent E3/E4), `reproduce_record` reruns stored evidence.
- CLI: `experiments`, `experiment NAME [--seed] [--ledger --seed-file]`,
  `reproduce NAME --seed N --expected SHA256` (exit 1 if NOT_REPRODUCED).
- API: `GET /api/v1/labs/experiments`, `POST /api/v1/labs/experiments/run`,
  `POST /api/v1/labs/experiments/reproduce` (separate namespace from the
  existing DB `/api/v1/experiments` CRUD; writes require researcher role).
- Tests: +4 (127 passed, 1 skipped full suite). Docs:
  `docs/REPRODUCIBILITY-RUNNER.md`.

## v3.5.0 — 2026-12-31 (Durable runtime state: workflows, world models, observatory)
- DurableStore schema v2 adds `runtime_state` (namespace/item_id JSON payload,
  version, updated_at) with optimistic concurrency + history rows; new
  `save_state` / `get_state` / `all_state` methods.
- Serialization roundtrips: `ResearchProject.to_dict/from_dict` (validates
  step range + hash chain), `WorldModel.to_state/from_state` (validates
  state consistency + hash chain), `CivilizationObservatory.to_state/from_state`.
- API with `fabric_db_path` now reloads workflows, world models and the
  observatory on startup and persists every mutation, so state survives
  process restart alongside fabric/memory; without a db path state remains
  explicitly in-memory.
- Tests: +4 (123 passed, 1 skipped full suite). Docs:
  `docs/DURABLE-RUNTIME.md`.

## v3.4.0 — 2026-12-31 (Signed evidence bundle — Core <-> Lab interface v1)
- New `nirl_omega/bundle.py`: versioned JSONL evidence bundle with
  schema_version 1.0, bundle_id, sequence, producer, evidence checksum,
  prev_hash chain, canonical bundle_record_hash, Ed25519 signature and
  key fingerprint per line. Unknown major schema versions, unsigned,
  malformed, tampered, reordered, mixed-bundle records and untrusted
  signers are rejected. Tail truncation still requires external anchoring.
- `export_bundle`, `verify_bundle` (expected/trusted key pinning),
  `write_bundle`/`read_bundle`, `import_bundle` (fail-closed, idempotent
  skip by source_bundle_record_hash, strips source envelope fields and
  preserves source_ledger_record_hash + bundle metadata).
- CLI: `bundle-export`, `bundle-verify`, `bundle-import` (exit 1 on failure).
- API: `POST /api/v1/bundles/verify` (bearer auth; optional public_key_hex pin).
- Tests: +6 (119 passed, 1 skipped full suite). Docs:
  `docs/G1-EVIDENCE-BUNDLE.md`; INTERFACE-CONTRACT v0.1 enforcement update.

## v3.3.0 — 2026-12-31 (World Model v0 + Civilization Observatory v0)
- World Model v0 (`nirl_omega/infinity/world_model.py`): diagonal-Gaussian
  belief tracker (prior, linear transition with process noise, Gaussian
  observation update), hash-chained provenance history, snapshot copies.
  Honest scope: small state estimator, NOT a predictive world simulator.
- Civilization Observatory v0 (`nirl_omega/infinity/observatory.py`):
  provenance-required indicator registry, immutable per-year observations,
  Theil-Sen descriptive trend, min-max composite (NOT_RUN when no data),
  weighted components. Descriptive only, no synthetic observations.
- API: world-model create/get/predict/observe and observatory
  indicators/observations/get/composite/summary endpoints (RBAC writes).
- Registers both foundations as `tested` in `FOUNDATIONS`
  (`world_model`, `civilization_observatory`); layer L14 civilization
  intelligence remains proposed.
- Tests: +5 (113 passed, 1 skipped full suite). Docs:
  `docs/WORLD-MODEL-OBSERVATORY.md`.

## v3.2.0 — 2026-12-31 (Big Universe expansion)
- 6 new measured engines (20 -> 26): bootstrap CI, Benjamini-Hochberg
  multiple testing, OLS regression, graph metrics, Beta-Binomial Bayesian
  update, mean-shift changepoint.
- External anchoring: `HttpAnchorSink` (HTTPS required, loopback HTTP only
  for dev; bearer token from arg/env never logged; fail-closed errors) and
  checkpoint publish/fetch tests against a local HTTP server.
- API expansion: `/api/v1/infinity/engines[/run]`, workflow lifecycle
  endpoints, `/api/v1/fabric/*`, `/api/v1/memory/records[/promote]`,
  `/api/v1/infinity/governance/gate`, `/api/v1/ledger/verify`; RBAC on all
  writes, durable SQLite fabric/memory wiring via `fabric_db_path`.
- CLI: `nirl-omega verify [--ledger PATH]` (exit 1 on invalid),
  `nirl-omega engines`, and `nirl-omega anchor` (publish signed checkpoint
  via HttpAnchorSink; token from `NIRL_ANCHOR_TOKEN`).
- Dashboard renderer (`scripts/build_dashboard.py`) exposes
  `build_dashboard(root)` and shows engines/layers/logical institutes/
  strict ledger validity from real data.
- Fixes: mypy errors in `ledger.py`, numpy 2.x `trapz` -> `trapezoid`
  compat in `labs.py`, SQLite connection usable across API worker threads,
  version normalized to 3.2.0, CI runs mypy, security workflow installs
  pinned dev extras (pip-audit pinned).

## G0 review fixes — 2026-12-31
- Ledger legacy migration: signed migration checkpoint
  (evidence/checkpoints/migration-2026-12-31.json) pins the 21 pre-G0-3
  unsigned record hashes so strict verify passes on committed data
  without rewriting history. Attests unchanged-since-migration only.
- LICENSE reduced to the plain MIT text (provenance note moved to docs)
  so GitHub license detection reports MIT instead of NOASSERTION.

## G0 closure — 2026-12-30
- G0-3 Evidence Ledger strict signed mode (default): append requires signing
  seed, unsigned only explicit test flag marked unsigned-test; tamper tests
  for edited/deleted/replaced/reordered/truncated records; signed
  checkpoints + AnchorSink external-anchoring interface; key management doc.
- G0-5 Execution Gateway fail-closed: untrusted workloads (default) are
  REFUSED without a real bubblewrap sandbox (user/mount/pid/ipc/uts/net
  namespaces, uid nobody, ro system binds, writable cwd/tmp); trusted
  process mode is explicit and labelled not-a-sandbox. Breaking: executing
  first-party scripts without sandbox now needs trust_level="trusted".
- G0-4 Durable Knowledge Fabric / Scientific Memory: SQLite DurableStore
  (migrations, WAL, integrity, optimistic-concurrency conflicts, history,
  backup/restore, export/import checksum) wired via db_path.
- Android client APK source (org.nirl.omegacore, WebView, HTTPS/LAN-dev
  rules, token only in app-private storage; debug keystore/APK not
  committed). Physical-device test NOT_RUN.
- PC validation script (scripts/pc_validation.py); VM PC-proxy PASS.

## v3.0.0-omega-infinity — 2026-12-30
- NIRL Ω∞ layer (`nirl_omega/infinity/`): 15-layer architecture registry,
  60 logical institutes (6 divisions, 17 tested / 43 proposed), 12 research
  scales, 10 foundation systems (2 proposed), 22-repo ecosystem decision
  (modular monorepo, no empty repos).
- 20 intelligence engines implemented and unit-tested with measured
  synthetic results; causal engine refuses without randomized design;
  math proof via SymPy (Lean/Z3 NOT_RUN).
- 22-step research workflow with immutable hash-chained version history,
  Evidence Constitution validator, Knowledge Fabric (graph + hashing-vector
  search), Scientific Memory (no silent promotion), Independent Science
  Network (blind review/COI/disputes), governance risk gates
  (bio/chem/physical/cyber/dual-use/human-subjects), model router with
  cost/token accounting, experiment cloud secure defaults.
- API: GET /api/v1/infinity/summary. Docs: OMEGA-INFINITY.md,
  ACCEPTANCE-OMEGA-INFINITY.md. Benchmarks: scripts/bench_infinity.py.
- No AGI/ASI/discovery claims; E4 not achieved.

## v2.0.0 — 2026-12-30
- Master Prompt upgrade: full spec repository structure (core/institutes/
  agents/adapters/backend/frontend/mobile/benchmarks/datasets/evidence/
  security/infrastructure/docs/examples/scripts/tests), LICENSE (MIT),
  CONTRIBUTING/SECURITY/CODE_OF_CONDUCT, Makefile, Dockerfile,
  docker-compose, .env.example, Cargo.toml (Rust planned, no cargo).
- Central systems: orchestrator, experiment planner, execution gateway,
  research registry, policy engine, independent review E0-E4,
  mathematical verification adapters.
- Multi-agent framework (10 roles), LLM provider adapters, extended
  data federation (PubMed/EuropePMC/Zenodo live PASS; OpenAlex 429,
  NASA timeout, ESA/Materials NOT_RUN), Neuralese read-only integration
  (14/14 live commit SHAs).
- SQLite database + migrations + backup/restore, FastAPI 12 endpoint
  groups with RBAC/rate-limit/audit log, static dashboard, benchmark
  framework with measured raw results, security controls + threat model.
- CI/CD: ci/security/benchmark/release workflows, least-privilege.
- Quality gates actually run: pytest, ruff, mypy, bandit, pip-audit
  (see docs/ACCEPTANCE-V2-OMEGA-CORE.md for exact results).


## v1.0.0 — 2026-12-30
- Extracted NIRL Omega core from song-nguyet/nirl-research-lab
  v4.0.0-omega (head 1fcb33dd0571) into a standalone installable package.
- Modules: universal research registry, data federation connectors
  (NOAA/CERN/UniProt/Crossref verified live; NASA/ESA/Materials Project
  NOT_RUN), 31 institutes, cosmic knowledge graph + hypothesis engine,
  simulation labs, universal compute adapters, governance gates,
  Omega evidence metadata, portal rendering, Ed25519-signed evidence ledger.
- CLI: `nirl-omega run|institutes|compute`.
- No dependency on the neuralese-audit parts of nirl-research-lab.
