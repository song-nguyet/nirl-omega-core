"""Extended Kalman Filter tests: linear equivalence with KalmanFilter,
nonlinear quadratic observation update, validation, history, serialization."""
import numpy as np
import pytest

from nirl_omega.infinity.ekf import ExtendedKalmanFilter
from nirl_omega.infinity.kalman import KalmanFilter


def test_ekf_matches_kalman_on_linear_model():
    A = np.array([[1.0, 1.0], [0.0, 1.0]])
    H = np.array([[1.0, 0.0]])
    Q = np.array([[0.01, 0.0], [0.0, 0.01]])
    R = np.array([[0.25]])
    ekf = ExtendedKalmanFilter(["pos", "vel"], [0.0, 1.0],
                               [[1.0, 0.0], [0.0, 1.0]], provenance="prior")
    kf = KalmanFilter(["pos", "vel"], [0.0, 1.0],
                      [[1.0, 0.0], [0.0, 1.0]], provenance="prior")
    for z in ([1.0], [2.0], [3.1]):
        ekf.predict(lambda x: A @ x, lambda x: A, Q, provenance="p")
        kf.predict(A, Q, provenance="p")
        ekf.observe(lambda x: H @ x, lambda x: H, z, R, provenance="o")
        kf.observe(H, z, R, provenance="o")
        s_e, s_k = ekf.snapshot(), kf.snapshot()
        assert s_e["mean"]["pos"] == pytest.approx(s_k["mean"]["pos"])
        assert s_e["mean"]["vel"] == pytest.approx(s_k["mean"]["vel"])
        assert np.array(s_e["covariance"]) == pytest.approx(
            np.array(s_k["covariance"]), abs=1e-12)
    assert ekf.verify_history() is True
    assert ekf.snapshot()["history_entries"] == 7  # init + 3*(predict+observe)


def test_ekf_nonlinear_quadratic_observation():
    ekf = ExtendedKalmanFilter(["x"], [1.0], [[1.0]], provenance="prior")
    ekf.predict(lambda x: x, lambda x: [[1.0]], [[0.0]], provenance="f")
    ekf.observe(lambda x: np.array([x[0] ** 2]),
                lambda x: [[2.0 * x[0]]], [9.0], [[1.0]], provenance="h")
    snap = ekf.snapshot()
    # y = 9 - 1 = 8, S = 2^2*1 + 1 = 5, K = 2/5 = 0.4 -> mean 4.2
    assert snap["mean"]["x"] == pytest.approx(4.2)
    # Joseph: (1-0.4*2)^2*1 + 0.4^2*1 = 0.04 + 0.16 = 0.2
    assert snap["covariance"][0][0] == pytest.approx(0.2)
    assert "EKF" in snap["note"] and "lineariz" in snap["note"]
    assert ekf.verify_history() is True
    # snapshot copy isolation
    snap["mean"]["x"] = 999
    assert ekf.snapshot()["mean"]["x"] == pytest.approx(4.2)


def test_ekf_validation_and_serialization():
    with pytest.raises(ValueError):
        ExtendedKalmanFilter([], [], [[]], provenance="p")
    with pytest.raises(ValueError):
        ExtendedKalmanFilter(["x"], [0.0], [[1.0]], provenance="")
    with pytest.raises(ValueError):
        ExtendedKalmanFilter(["x"], [0.0], [[-1.0]], provenance="p")
    ekf = ExtendedKalmanFilter(["x"], [0.0], [[1.0]], provenance="p")
    with pytest.raises(TypeError):
        ekf.predict("not-callable", lambda x: [[1.0]], [[0.0]], provenance="p")
    with pytest.raises(ValueError):
        ekf.predict(lambda x: x, lambda x: [[1.0]], [[0.0]], provenance="")
    with pytest.raises(ValueError):
        ekf.predict(lambda x: x, lambda x: [[1.0]], [[-0.1]], provenance="p")
    with pytest.raises(ValueError):
        ekf.observe(lambda x: np.array([x[0], x[0]]), lambda x: [[1.0], [1.0]],
                    [1.0], [[1.0]], provenance="p")  # H shape mismatch with R
    with pytest.raises(ValueError):
        ekf.observe(lambda x: x, lambda x: [[1.0]], [1.0], [[0.0]],
                    provenance="p")  # R not PD
    restored = ExtendedKalmanFilter.from_state(ekf.to_state())
    assert restored.snapshot() == ekf.snapshot()
    assert restored.model_id == ekf.model_id
