# Engine registry — 30 measured engines (v3.17.0)

The Omega-Infinity registry now has 30 small, real, unit-tested engines with
synthetic/labelled inputs and provenance stamps (no discovery claims).

Added in v3.17.0:
- `spearman_correlation(x, y)` — average ranks for ties, Pearson on ranks;
  deterministic, validates 1-D equal length >= 2 finite.
- `fft_spectrum(signal, sample_rate)` — removes mean, one-sided rFFT,
  reports dominant non-DC frequency, dominant power, total power.
- `pca_variance(data)` — rows = samples, SVD on centered data, per-component
  explained variance, ratios, cumulative ratio.
- `markov_stationary(transition)` — validates non-negative square
  row-stochastic matrix, power iteration to stationary distribution
  (tolerance 1e-12, max_iterations 100k), returns residual; NOT_RUN if it
  does not converge (labelled, not fabricated).

Tests: `tests/test_engines_extra.py` plus updated registry count assertions
across existing tests. API `GET /api/v1/infinity/engines` lists 30 engine
metadata entries; POST `/api/v1/infinity/engines/run` can run them by name.
