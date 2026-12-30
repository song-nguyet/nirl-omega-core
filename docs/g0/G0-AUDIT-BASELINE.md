# NIRL Ω∞ — G0 Audit & Baseline (evidence record)

Date: 2026-12-30. Scope: G0 only. G1 = NOT_STARTED. No AGI/discovery claims.
Status vocabulary: PASS / FAIL / PARTIAL / NOT_RUN / BLOCKED.

## A. GitHub write permissions (verified by API, 2026-12-30)

Authenticated as `song-nguyet` via the registered `custom.github` credential
(classic PAT in Secure Vault; value never read or recorded).

| Capability | nirl-omega-core | nirl-research-lab | Evidence |
|---|---|---|---|
| Repo read + permissions field | PASS (admin/maintain/push/triage/pull = true) | PASS (same) | GET /repos/song-nguyet/<repo> 200 |
| Contents write (branch + commit) | PASS | PASS | branch refs created 201; file commits 200 |
| Issues write | PASS | PASS | labels/milestones/issues created 201 |
| Pull requests write | PASS | PASS | PRs created 201, merge 200 |
| Projects (v2, GraphQL) | PASS | n/a (user-level) | project #4 created, 6 items added |
| Branch protection read | PASS (404 = not protected) | PASS (404) | GET .../branches/main/protection |
| Branch protection write | see §D | see §D | PUT protection + read-back |

Note: the handover's `403 Resource not accessible by integration` came from a
different integration. The credential used here is not blocked. Classic
Projects REST (`/users/<user>/projects`) returns 404 (API retired); Projects
v2 GraphQL works.

## B. G0 backlog (6 items, each its own issue)

Project board: https://github.com/users/song-nguyet/projects/4
Milestone "G0 Audit & Baseline" exists in both central repos. Labels: g0, P0, P1.

1. G0-1 Fix Core CI Ruff I001 — https://github.com/song-nguyet/nirl-omega-core/issues/1
   Fix PR https://github.com/song-nguyet/nirl-omega-core/pull/6 (branch
   `g0/fix-ruff-i001`, squash-merged to main `95bc5e1cf8b5` after CI+Security
   green). Local: reproduced I001 at api.py:246; after fix `ruff check .`
   clean; pytest 75 passed.
2. G0-2 Fix Research Lab CI missing SQLAlchemy —
   https://github.com/song-nguyet/nirl-research-lab/issues/1
   Fix PR https://github.com/song-nguyet/nirl-research-lab/pull/2 (branch
   `g0/fix-ci-sqlalchemy`): pinned sqlalchemy/alembic/jsonschema added to 6
   workflow install lists; plus numpy>=2 `trapz`→`trapezoid` compat found
   during verification (local clean-venv full suite: 152 passed, 1 skipped,
   1 failed before trapz fix; failing test passes after).
3. G0-3 Evidence Ledger strict signed mode (P0) —
   https://github.com/song-nguyet/nirl-omega-core/issues/2 — OPEN, not implemented in G0.
4. G0-4 Durable Knowledge Fabric / Scientific Memory (P1) —
   https://github.com/song-nguyet/nirl-omega-core/issues/3 — OPEN.
5. G0-5 Harden Execution Gateway isolation, fail closed (P0) —
   https://github.com/song-nguyet/nirl-omega-core/issues/4 — OPEN.
6. G0-6 Branch protection & governance (P1) —
   https://github.com/song-nguyet/nirl-omega-core/issues/5 — see §D.

## C. Neuralese target repositories — baseline audit (read-only)

14 target repos + hub, checked 2026-12-30 via API. No writes to any of them.
All MIT, default branch main, none archived. Claim verdicts are from the
Research Lab claim registry (v3.1.0, 22 claims: 10 CONFIRMED / 8 REJECTED /
3 INCONCLUSIVE / 1 NOT_RUN); E4 independent reproduction = NOT_RUN everywhere.
CI-green here means the repo's own workflows pass; it is not independent
verification of scientific claims.

| Repo | Head SHA | Latest release | Recent CI | Claim status (Research Lab) |
|---|---|---|---|---|
| holoneuralese | b405d9e8101e | v2.1.0 | success | E2 mixed: anchor alignment PASS, HRR capacity FAIL at K=18 |
| neuralese-sdk | 2db3aa2d6871 | v4.2.0 | success | NTP v0.4: F-01 Critical unauthenticated-handshake default (Python), F-02 nonce reuse, F-03 non-constant-time |
| jko-neuralese | d87c57ea4349 | v5.0.2 | success | Top-1 claim INCONCLUSIVE (no embedding data in repo); Gram attack CONFIRMED |
| neuralese-stego-sspj | ef11621540e9 | v2.0.1 | success | Core SSPJ claim CONFIRMED; "invisible"/utility claims REJECTED |
| neuralese-pocket-lab | 7f83fa4a4f0d | v4.0.2 | CI/pages success; signed-APK release workflow FAILURE | RFC test vectors CONFIRMED |
| sheaf-neuralese | 641a9e5e77fb | v2.0.1 | CI success; release workflow FAILURE (macOS runner) | Heyting checks CONFIRMED |
| koopman-neuralese | cbc0a249f02e | v1.0.1 | success | CONFIRMED (internal) |
| axiom-latentshark | ec29a1bde223 | v2.0.1 | CI success; release workflow FAILURE | Radar claim REJECTED (100% false alarms) |
| universal-cognitive-bus | 8c3b787bcd6a | v1.0.1 | success | F-08/F-09 High: Gram dictionary attack; privacy terminology REJECTED |
| quantum-fisher-neuralese | f52f5b157cc3 | v1.0.1 | success | Gain claim REJECTED |
| yang-mills-rg-neuralese | 909a28747163 | v1.0.1 | success | RG claim REJECTED |
| ads-cft-neuralese | 1e70b7733c61 | v1.0.1 | success | MERA claim REJECTED |
| category-topos-neuralese | 0f7b36e5ef3e | v1.0.1 | CI success; release workflow FAILURE | CONFIRMED (internal) |
| jepa-neuralese | 48c427101d10 | v11.0.1 | success | SJ-1/SJ-3 CONFIRMED (algebraic/numeric); SJ-4/SJ-5 INCONCLUSIVE |
| song-nguyet.github.io (hub) | ec9b891f0d31 | v5.0.1 | success | NTP v0.4 correction published (epoch-1 vector retracted) |

Release-workflow failures above are the previously diagnosed macOS
runner-not-acquired cancellations / signed-APK job; releases themselves are
published. Re-verify before relying on that diagnosis for new failures.

## D. Branch protection & CI (central repos)

Baseline before G0: both `main` unprotected (protected=false, protection 404).
Core CI failing (Ruff I001), Research Lab ci+integration failing (SQLAlchemy).
After G0-1/G0-2 merges and protection enablement: see acceptance review §H
and issue G0-6 for the read-back evidence. Required checks are only added
for workflows that are green; `enforce_admins` decision and the solo-owner
self-review limitation are recorded in G0-6. Self-review is NOT independent
review.

## E. Risk register

See `RISK-REGISTER.md` in this directory.

## F. Interface contract Core ↔ Research Lab

See `INTERFACE-CONTRACT.md` in this directory. Summary: versioned, signed
evidence export; no arbitrary source copying; read-only targets with pinned
commit SHA + manifest hash.

## G. PC / Android real-device test plan (NOT_RUN)

- PC end-to-end: fresh clone both repos on the user's PC, `pip install -e .`,
  run test suites, start API + dashboard, run one evidence export/import
  round-trip Core↔Lab. Status: NOT_RUN (PC GPU/model unknown, no access).
- Android physical device: install Research Lab Android client / Core Termux
  client on Redmi K50 Pro, connect to PC API over LAN, inspect evidence,
  verify token storage (AndroidKeyStore) and HTTPS enforcement.
  Status: NOT_RUN (no device access from this VM; APK on-device test pending).
- PC↔Android integration, GPU/cloud execution, Docker runtime, Lean/Z3,
  E4 reproduction: NOT_RUN.

## H. G0 acceptance review

| Item (handover §7) | Baseline | After G0 work |
|---|---|---|
| Central repositories identified | PASS | PASS |
| Repository tree checked | PASS | PASS |
| Reusable modules identified | PASS | PASS |
| CI recorded + root causes | PASS | PASS (both root causes fixed via PR) |
| Initial risk register | PARTIAL | PASS (RISK-REGISTER.md) |
| Deep audit of target repositories | NOT_RUN | PARTIAL (baseline audit §C; code-level re-audit round not done) |
| GitHub Project board | BLOCKED | PASS (project #4, 6 items) |
| GitHub Issues created | BLOCKED | PASS (6 issues + labels + milestones) |
| Branch protection | NOT_RUN | see G0-6 read-back |
| PC validation | NOT_RUN | NOT_RUN |
| Android physical-device validation | NOT_RUN | NOT_RUN |
| Final G0 approval | BLOCKED | BLOCKED until: G0-3/G0-5 P0 implemented or explicitly waived by owner, PC/Android validation run, independent reviewer assigned |

Conclusion: G0 baseline is established and the two CI defects are fixed, but
G0 is NOT yet PASS. G1 remains NOT_STARTED. Do not start G1 until the owner
accepts the remaining conditions above or they are closed with evidence.

## I. G0 closure update (2026-12-30, "Lam full")
- G0-3 strict signed ledger: PASS (implemented + tamper tests).
- G0-5 gateway fail-closed: PASS with bubblewrap sandbox probed on VM;
  container/VM isolation NOT_RUN.
- G0-4 durable fabric/memory: PASS (SQLite, conflict, backup/restore tests).
- PC validation: PASS on VM as PC-proxy (fresh venv install, real API
  server, auth checks, Android client logic vs real API); real PC NOT_RUN.
- Android: APK org.nirl.omegacore built + logic tests 13/13 PASS;
  Redmi K50 Pro physical device NOT_RUN (owner to install/test).
- Independent reviewer / E4: NOT_RUN, cannot be self-created.
- Final G0 approval: still BLOCKED on physical-device/real-PC validation
  and independent reviewer. G1 remains NOT_STARTED.
