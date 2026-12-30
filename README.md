# NIRL Omega Core

Universal, multidisciplinary, evidence-driven research infrastructure:
universal research registry, data federation, 31 research institutes,
cosmic knowledge graph + hypothesis engine, simulation labs, universal
compute adapters, governance gates, Omega evidence metadata, and an
Ed25519-signed evidence ledger.

Extracted from [song-nguyet/nirl-research-lab](https://github.com/song-nguyet/nirl-research-lab)
v4.0.0-omega (head `1fcb33dd0571`) as a standalone package with no
dependency on that repository's neuralese-audit code. License follows
the source repository (no separate license file was present there at
extraction time).

This is research infrastructure, not a claim that NIRL has solved
fundamental scientific problems. Simulations are labelled simulation;
absent hardware or credentials are reported NOT_RUN, never fabricated;
AI proposers cannot certify their own conclusions; E4 requires an
unaffiliated party.

## Install

```sh
pip install -e .
```

## Use

```sh
nirl-omega institutes   # validate the 31 institutes
nirl-omega compute      # hardware/compute adapter honesty report
nirl-omega run          # federation queries + simulation labs -> signed evidence
pytest -q
```

`nirl-omega run` writes `evidence/omega/*.json`,
`evidence/ledger/ledger.jsonl` (append-only, hash-chained, Ed25519
signed when `evidence/ledger/signing_seed.hex` exists locally — never
commit that seed) and `docs/omega-portal.html` under the current
directory.

## Modules

- `nirl_omega.institutes` — 31 institutes with methodology, protocols,
  reviewers, acceptance and falsification conditions; honest capability
  labels (simulation_e1 / data_federation / not_run).
- `nirl_omega.federation` — NASA/CERN/NOAA/ESA/UniProt/Materials
  Project/Crossref connectors with license, access policy, rate-limit
  and payload SHA-256. NOAA/CERN/UniProt/Crossref verified live;
  NASA/ESA/Materials Project NOT_RUN with recorded reasons.
- `nirl_omega.knowledge_graph` — provenance-carrying graph, competing
  theories, contradictions preserved, `causes` edges rejected without a
  research design; hypothesis engine with certification gates.
- `nirl_omega.labs` — E1 simulation experiments with analytic baselines
  and falsification conditions (CHSH, Kepler, Ising, Lennard-Jones,
  LIF, Q-learning, PD control, Hubble fit on synthetic data, LCDM age,
  finite Goldbach check — not a proof).
- `nirl_omega.systems` — universal research registry, compute adapters,
  governance gates, evidence metadata validation, portal rendering.
- `nirl_omega.ledger` / `nirl_omega.ed25519` — append-only signed
  evidence ledger.
- `nirl_omega.runner` — end-to-end Omega run.
