"""World Model v1: full-covariance linear-Gaussian Kalman filter tests."""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.infinity.kalman import KalmanFilter

TOKEN = "kalman-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}


def test_scalar_kalman_matches_gaussian_update():
    kf = KalmanFilter(["x"], mean=[0.0], covariance=[[1.0]],
                      provenance="prior:lab")
    kf.observe([[1.0]], [10.0], [[1.0]], provenance="sensor:1")
    snap = kf.snapshot()
    assert snap["mean"]["x"] == pytest.approx(5.0)
    assert snap["covariance"][0][0] == pytest.approx(0.5)
    assert snap["uncertainty"]["x"] == pytest.approx(0.5 ** 0.5)
    assert snap["history_valid"] is True and snap["history_entries"] == 2
    # snapshot copy is isolated
    snap["mean"]["x"] = 999
    assert kf.snapshot()["mean"]["x"] == pytest.approx(5.0)


def test_constant_velocity_predict_and_correlated_observe():
    kf = KalmanFilter(["pos", "vel"], mean=[0.0, 1.0],
                      covariance=[[0.01, 0.0], [0.0, 0.01]],
                      provenance="prior:init")
    kf.predict(F=[[1.0, 1.0], [0.0, 1.0]],
               Q=[[0.1, 0.0], [0.0, 0.1]], provenance="model:cv")
    snap = kf.snapshot()
    assert snap["mean"]["pos"] == pytest.approx(1.0)
    assert snap["mean"]["vel"] == pytest.approx(1.0)
    cov = np.array(snap["covariance"])
    assert cov == pytest.approx(np.array([[0.12, 0.01], [0.01, 0.11]]))
    # observe position only; covariance stays symmetric and shrinks in pos
    kf.observe(H=[[1.0, 0.0]], z=[1.4], R=[[0.04]], provenance="gps")
    snap2 = kf.snapshot()
    cov2 = np.array(snap2["covariance"])
    assert cov2 == pytest.approx(cov2.T)
    assert cov2[0, 0] < cov[0, 0]
    assert np.linalg.eigvalsh(cov2).min() > 0
    # innovation pulls pos toward measurement (0.12/(0.12+0.04))
    gain = 0.12 / 0.16
    assert snap2["mean"]["pos"] == pytest.approx(1.0 + gain * 0.4, abs=1e-9)
    assert kf.verify_history() is True


def test_kalman_validation_and_serialization():
    with pytest.raises(ValueError):
        KalmanFilter([], [], [[]], provenance="p")
    with pytest.raises(ValueError):
        KalmanFilter(["x"], [0.0], [[1.0]], provenance="")
    with pytest.raises(ValueError):
        KalmanFilter(["x"], [0.0], [[-1.0]], provenance="p")
    with pytest.raises(ValueError):
        KalmanFilter(["x", "y"], [0.0], [[1.0]], provenance="p")
    kf = KalmanFilter(["x"], [0.0], [[1.0]], provenance="p")
    with pytest.raises(ValueError):
        kf.predict(F=[[1.0, 2.0]], provenance="m")
    with pytest.raises(ValueError):
        kf.predict(F=[[2.0]], Q=[[-0.1]], provenance="m")
    with pytest.raises(ValueError):
        kf.predict(F=[[1.0]], provenance="")
    with pytest.raises(ValueError):
        kf.observe(H=[[1.0]], z=[1.0], R=[[0.0]], provenance="s")
    with pytest.raises(ValueError):
        kf.observe(H=[[1.0]], z=[1.0, 2.0], R=[[1.0]], provenance="s")
    with pytest.raises(ValueError):
        kf.observe(H=[[1.0]], z=[1.0], R=[[1.0]], provenance="")
    kf2 = KalmanFilter.from_state(kf.to_state())
    assert kf2.snapshot() == {**kf.snapshot()}
    assert kf2.model_id == kf.model_id


def test_api_kalman_and_durable_restart(tmp_path):
    db = str(tmp_path / "kalman.db")
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    r = c.post("/api/v1/infinity/kalman", headers=RESEARCHER,
               json={"name": "tracker", "states": ["pos", "vel"],
                     "mean": [0.0, 1.0],
                     "covariance": [[0.01, 0.0], [0.0, 0.01]],
                     "provenance": "prior:init"})
    assert r.status_code == 201
    kid = r.json()["model_id"]
    r = c.post(f"/api/v1/infinity/kalman/{kid}/predict", headers=RESEARCHER,
               json={"F": [[1.0, 1.0], [0.0, 1.0]],
                     "Q": [[0.1, 0.0], [0.0, 0.1]],
                     "provenance": "model:cv"})
    assert r.status_code == 200
    assert r.json()["mean"]["pos"] == pytest.approx(1.0)
    r = c.post(f"/api/v1/infinity/kalman/{kid}/observe", headers=RESEARCHER,
               json={"H": [[1.0, 0.0]], "z": [1.4], "R": [[0.04]],
                     "provenance": "gps"})
    assert r.status_code == 200
    assert r.json()["covariance"][0][0] < 0.12
    assert c.get(f"/api/v1/infinity/kalman/{kid}", headers=AUTH).status_code == 200
    assert c.get("/api/v1/infinity/kalman/nope", headers=AUTH).status_code == 404
    assert c.post(f"/api/v1/infinity/kalman/{kid}/predict", headers=AUTH,
                  json={"F": [[1.0, 0.0], [0.0, 1.0]],
                        "provenance": "m"}).status_code == 403
    assert c.post(f"/api/v1/infinity/kalman/{kid}/predict", headers=RESEARCHER,
                  json={"F": [[1.0]], "provenance": "bad"}).status_code == 422
    c2 = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    r = c2.get(f"/api/v1/infinity/kalman/{kid}", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["mean"]["pos"] == pytest.approx(
        1.0 + 0.75 * 0.4, abs=1e-6)
    assert r.json()["history_valid"] is True
