# Observatory v1 — Long-Horizon Analytics (v3.10.0)

Extends `CivilizationObservatory` with descriptive long-horizon statistics.
All outputs keep the honesty note: descriptive, not a forecast or causal
claim; no synthetic observations are generated.

## Methods
- `mann_kendall(indicator_id)` — Mann-Kendall monotonic trend test with
  tie-corrected variance and normal approximation: returns `S`, `tau`, `z`,
  two-sided `p_value`, `trend` (`increasing`/`decreasing`/`no trend` at
  alpha 0.05) and `n`. Returns `NOT_RUN` if missing or < 3 observations.
- `theil_sen_ci(indicator_id, n_boot=500, alpha=0.05, seed=0)` — robust
  Theil-Sen slope with seeded bootstrap confidence interval (quantile CI);
  NOT_RUN if missing or < 2 points.
- `changepoint(indicator_id)` — single mean-shift changepoint by maximum
  variance-reduction score; returns index, year, score, mean_left/right;
  NOT_RUN if missing or < 4 observations.
- `composite_series(weights=None, years=None)` — descriptive composite score
  per year using existing min-max normalization; skips years with no data.

## API
- `GET /api/v1/infinity/observatory/indicators` (auth; paginated list with
  observation counts + first/last year, sorted by indicator_id)
- `GET /api/v1/infinity/observatory/indicators/{id}/analysis` (auth) — returns
  indicator, series, trend, mann_kendall, slope_ci, changepoint.
- `POST /api/v1/infinity/observatory/composite-series` (auth) body
  `{"weights": {...}, "years": [...]}` — returns series.

## Tests
`tests/test_observatory_analytics.py`: increasing/decreasing/ties/short
Mann-Kendall, bootstrap CI determinism + changepoint detection, composite
series + weights + API endpoints.
