# World Model v1 — Full-Covariance Kalman Filter (v3.9.0)

`nirl_omega/infinity/kalman.py::KalmanFilter` is an exact linear-Gaussian
state estimator with full covariance (unlike the v0 diagonal tracker).

## Honest scope
Linear dynamics + Gaussian noise assumptions; Joseph form for numerical
stability. It is a state estimator, NOT a general predictive world simulator,
and makes no claims about reality. Every mutation requires provenance and is
appended to a SHA-256 hash chain checked by `verify_history()`.

## Operations
- `KalmanFilter(states, mean, covariance, provenance, name=...)` — unique
  states, covariance symmetric positive definite.
- `predict(F, Q=None, provenance=...)` — mean' = F mean,
  cov' = F cov F^T + Q (Q symmetric PSD).
- `observe(H, z, R, provenance=...)` — innovation y = z - H mean,
  S = H cov H^T + R, K = cov H^T S^-1, Joseph update:
  cov' = (I-KH) cov (I-KH)^T + K R K^T; R symmetric PD.
- `snapshot()` — mean dict/covariance matrix/uncertainty (sqrt diag)/history
  validity + scope note; copies isolated from caller mutation.
- `to_state()` / `from_state()` — durable serialization with hash-chain check.

## RTS smoother (v3.19.0)
`smooth_trajectory(mean, covariance, steps)`:
- `steps`: list of `{F, Q, H, z, R}` (all matrices validated: F/H shapes,
  Q symmetric PSD, R symmetric PD, covariance PD).
- Forward filter yields filtered trajectory t=0..T; backward RTS pass yields
  smoothed trajectory using all observations; returns `{n_steps, filtered,
  smoothed, note}` with mean/covariance/uncertainty per point.
- Scope: linear-Gaussian assumptions; state estimate, NOT a predictive world
  simulator.

## API
- `GET /api/v1/infinity/kalman` (auth read; paginated list of persisted
  snapshots sorted by model_id)
- `POST /api/v1/infinity/kalman/smooth` (researcher; stateless, max 500 steps)
- `POST /api/v1/infinity/kalman` (researcher) create
- `GET /api/v1/infinity/kalman/{id}` (auth read)
- `POST /api/v1/infinity/kalman/{id}/predict` (researcher)
- `POST /api/v1/infinity/kalman/{id}/observe` (researcher)
Persisted via `runtime_state` namespace `kalman` when `fabric_db_path` is set;
reloaded across restart.

## Extended Kalman Filter (v3.33.0, library Python API)
`nirl_omega/infinity/ekf.py::ExtendedKalmanFilter(states, mean, covariance,
provenance)`:
- `predict(f, F_jacobian, Q=None, provenance="")` — f callable maps mean ->
  predicted mean; F_jacobian callable maps mean -> n x n Jacobian; Q
  symmetric PSD; full covariance update.
- `observe(h, H_jacobian, z, R, provenance="")` — h callable maps mean ->
  predicted measurement; H_jacobian callable maps mean -> m x n; R PD;
  Joseph form update; validates shapes/finiteness.
- Hash-chained history (verify_history), snapshot copies, to_state/from_state.
- Scope: first-order linearization + Gaussian approximation; state estimator,
  not a predictive world simulator. Callables are Python-only (not exposed
  over the JSON API).

## Unscented Kalman Filter (v3.34.0, library Python API)
`nirl_omega/infinity/ukf.py::UnscentedKalmanFilter(states, mean, covariance,
provenance, alpha=0.1, beta=2.0, kappa=0.0)`:
- `predict(f, Q=None, provenance="")` — propagate 2n+1 deterministic sigma
  points through f, weighted mean/covariance + Q (PSD check).
- `observe(h, z, R, provenance="")` — sigma-point measurement mean/cross
  covariance, Kalman gain, covariance update (PSD check); h returns 1-D
  finite measurement.
- Hash-chained history, snapshot copies, to_state/from_state including
  alpha/beta/kappa. Scope: unscented transform state estimator, not a
  predictive world simulator; Python callables only.

## Tests
`tests/test_kalman.py`: scalar update matches conjugate Gaussian (mean 5,
var 0.5), constant-velocity predict covariance + correlated observe shrink
with symmetric PD covariance and expected gain, validation/serialization
roundtrip, API + durable restart.
