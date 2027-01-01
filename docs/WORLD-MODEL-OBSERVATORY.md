# World Model v0 & Civilization Observatory v0 (v3.3.0)

> v3.9.0 adds **World Model v1** (full-covariance linear-Gaussian Kalman
> filter) in `nirl_omega/infinity/kalman.py`; see `docs/KALMAN-FILTER.md`.
> The v0 diagonal tracker below remains as a simpler option.

Both foundations were `proposed` through v3.2.0. v3.3.0 adds small, honest,
tested implementations. They are **not** predictive simulations of the world
or civilization, and make no AGI/discovery claims.

## World Model v0 (`nirl_omega/infinity/world_model.py`)
- `WorldModel(name)`: per-variable Gaussian `mean` + `variance` (diagonal
  covariance; cross-correlations deliberately omitted and labelled).
- `set_state(name, mean, variance, provenance)` — variance > 0, provenance
  required.
- `observe(name, value, observation_variance, provenance)` — exact conjugate
  Gaussian Bayesian update (precision adds).
- `predict(transition, process_noise, provenance)` — linear transition:
  `mean_t = sum c_j mean_s`, `var_t = sum c_j^2 var_s + noise_t`.
- Every mutation is appended to a SHA-256 hash-chained history;
  `verify_history()` detects edits; `snapshot()` returns copies.
- Scope note in every snapshot: "diagonal Gaussian belief tracker ... not a
  predictive world simulator".

## Civilization Observatory v0 (`nirl_omega/infinity/observatory.py`)
- `add_indicator(indicator_id, name, unit, provenance)` — provenance required,
  duplicates rejected.
- `record(indicator_id, year, value, source)` — finite values, no duplicate
  year (observations immutable), unknown indicator -> KeyError.
- `trend(indicator_id)` — Theil-Sen robust slope; NOT_RUN with < 2 points.
- `composite(year, weights)` — min-max normalization within observed range,
  weighted average; NOT_RUN when no weighted observation for the year. Note
  says "descriptive ... not a prediction or causal claim".
- No synthetic data is generated.

## API (bearer auth; writes require researcher; reviewer not needed)
- `POST /api/v1/infinity/world-model`, `GET /api/v1/infinity/world-model`
  (paginated list), `GET .../world-model/{id}`,
  `POST .../world-model/{id}/observe`, `POST .../world-model/{id}/predict`.
- `POST /api/v1/infinity/observatory/indicators`,
  `POST .../indicators/{id}/observations`,
  `GET .../indicators/{id}` (series + trend),
  `GET .../observatory/composite?year=`,
  `GET .../observatory/summary`.

## Status changes
- `FOUNDATION_SYSTEMS`: `world_model` and `civilization_observatory` move from
  `proposed` -> `tested`.
- Layer L14 `civilization_intelligence` remains `proposed` (full long-horizon
  coordination is still not built); 43/60 logical institutes remain proposed.
