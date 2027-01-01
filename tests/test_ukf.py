"""Unscented Kalman Filter tests: linear equivalence with KalmanFilter,
nonlinear quadratic observation, validation, history, serialization."""
import numpy as np
import pytest

from nirl_omega.infinity.kalman import KalmanFilter
from nirl_omega.infinity.ukf import UnscentedKalmanFilter


def test_ukf_matches_kalman_on_linear_model():
    A = np.array([[1.0, 1.0], [0.0, 1.0]])
    H = np.array([[1.0, 0.0]])
    Q = np.array([[0.01, 0.0], [0.0, 0.01]])
    R = np.array([[0.25]])
    ukf = UnscentedKalmanFilter(["pos", "vel"], [0.0, 1.0],
                                [[1.0, 0.0], [0.0, 1.0]], provenance="prior")
    kf = KalmanFilter(["pos", "vel"], [0.0, 1.0],
                      [[1.0, 0.0], [0.0, 1.0]], provenance="prior")
    for z in ([1.0], [2.0], [3.1]):
        ukf.predict(lambda x: A @ x, Q, provenance="p")
        kf.predict(A, Q, provenance="p")
        ukf.observe(lambda x: H @ x, z, R, provenance="o")
        kf.observe(H, z, R, provenance="o")
        su, sk = ukf.snapshot(), kf.snapshot()
        assert su["mean"]["pos"] == pytest.approx(sk["mean"]["pos"], abs=1e-6)
        assert su["mean"]["vel"] == pytest.approx(sk["mean"]["vel"], abs=1e-6)
        assert np.array(su["covariance"]) == pytest.approx(
            np.array(sk["covariance"]), abs=1e-5)
    assert ukf.verify_history() is True


def test_ukf_nonlinear_quadratic_observation():
    ukf = UnscentedKalmanFilter(["x"], [1.0], [[1.0]], provenance="prior")
    ukf.observe(lambda x: np.array([x[0] ** 2]), [9.0], [[1.0]],
                provenance="range")
    snap = ukf.snapshot()
    # unscented mean is not the EKF linearization; it moves strongly toward
    # the measurement and reduces variance
    assert 1.0 < snap["mean"]["x"] < 4.2
    assert snap["covariance"][0][0] < 0.5
    assert "UKF" in snap["note"] and "sigma" in snap["note"].lower()
    assert ukf.verify_history() is True
    snap["mean"]["x"] = 999
    assert ukf.snapshot()["mean"]["x"] != 999


def test_ukf_validation_and_serialization():
    with pytest.raises(ValueError):
        UnscentedKalmanFilter([], [], [[]], provenance="p")
    with pytest.raises(ValueError):
        UnscentedKalmanFilter(["x"], [0.0], [[1.0]], provenance="")
    with pytest.raises(ValueError):
        UnscentedKalmanFilter(["x"], [0.0], [[-1.0]], provenance="p")
    with pytest.raises(TypeError):
        UnscentedKalmanFilter(["x"], [0.0], [[1.0]], provenance="p",
                              alpha="bad")
    ukf = UnscentedKalmanFilter(["x"], [0.0], [[1.0]], provenance="p")
    with pytest.raises(TypeError):
        ukf.predict("not-callable", [[0.0]], provenance="p")
    with pytest.raises(ValueError):
        ukf.predict(lambda x: x, [[-0.1]], provenance="p")
    with pytest.raises(ValueError):
        ukf.predict(lambda x: x, [[0.0]], provenance="")
    with pytest.raises(ValueError):
        ukf.observe(lambda x: np.array([x[0], x[0]]), [1.0], [[1.0]],
                    provenance="p")  # measurement dim mismatch with R
    with pytest.raises(ValueError):
        ukf.observe(lambda x: x, [1.0], [[0.0]], provenance="p")  # R not PD
    restored = UnscentedKalmanFilter.from_state(ukf.to_state())
    assert restored.snapshot() == ukf.snapshot()
    assert restored.model_id == ukf.model_id
