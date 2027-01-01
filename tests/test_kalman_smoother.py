"""World Model v1 extension: Rauch-Tung-Striebel linear-Gaussian smoother."""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.infinity.kalman import smooth_trajectory

TOKEN = "smoother-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}


def test_scalar_single_step_smoother_matches_closed_form():
    steps = [{"F": [[1.0]], "Q": [[0.0]], "H": [[1.0]], "z": [1.0],
              "R": [[1.0]]}]
    out = smooth_trajectory(mean=[0.0], covariance=[[1.0]], steps=steps)
    assert out["n_steps"] == 1
    # filtered at t=1: mean 0.5 var 0.5; smoothed t=0: mean 0.5 var 0.5
    assert out["smoothed"][0]["mean"] == pytest.approx([0.5])
    assert out["smoothed"][0]["covariance"][0][0] == pytest.approx(0.5)
    assert out["smoothed"][1]["mean"] == pytest.approx([0.5])
    assert out["smoothed"][1]["covariance"][0][0] == pytest.approx(0.5)
    assert out["filtered"][0]["mean"] == pytest.approx([0.0])
    assert "RTS" in out["note"] and "not a predictive" in out["note"]


def test_constant_state_smoother_uses_all_observations():
    # x_t = x_0 (F=1,Q=0), z1=1, z2=2, R=1, prior N(0,1)
    steps = [
        {"F": [[1.0]], "Q": [[0.0]], "H": [[1.0]], "z": [1.0], "R": [[1.0]]},
        {"F": [[1.0]], "Q": [[0.0]], "H": [[1.0]], "z": [2.0], "R": [[1.0]]},
    ]
    out = smooth_trajectory(mean=[0.0], covariance=[[1.0]], steps=steps)
    # posterior with prior + two observations: mean 1, var 1/3 at every time
    for point in out["smoothed"]:
        assert point["mean"] == pytest.approx([1.0], abs=1e-9)
        assert point["covariance"][0][0] == pytest.approx(1 / 3, abs=1e-9)
    # filtered t0 is just the prior
    assert out["filtered"][0]["mean"] == pytest.approx([0.0])
    # smoothed variance never exceeds filtered variance
    for f, s in zip(out["filtered"], out["smoothed"], strict=True):
        assert s["covariance"][0][0] <= f["covariance"][0][0] + 1e-12


def test_vector_smoother_reduces_uncertainty_and_validates():
    # 2-state constant velocity, observe position only, two noisy steps
    base = {"F": [[1.0, 1.0], [0.0, 1.0]],
            "Q": [[0.01, 0.0], [0.0, 0.01]],
            "H": [[1.0, 0.0]], "R": [[0.25]]}
    steps = [
        {**base, "z": [1.0]},
        {**base, "z": [2.0]},
        {**base, "z": [3.1]},
    ]
    out = smooth_trajectory(mean=[0.0, 1.0],
                            covariance=[[1.0, 0.0], [0.0, 1.0]], steps=steps)
    assert len(out["smoothed"]) == 4 and len(out["filtered"]) == 4
    tr_f = [np.trace(p["covariance"]) for p in out["filtered"]]
    tr_s = [np.trace(p["covariance"]) for p in out["smoothed"]]
    assert all(s <= f + 1e-9 for s, f in zip(tr_s, tr_f, strict=True))
    # future observations move the initial estimate and reduce uncertainty
    assert abs(out["smoothed"][0]["mean"][0]) > 1e-6
    assert np.trace(out["smoothed"][0]["covariance"]) < np.trace(
        out["filtered"][0]["covariance"])
    cov = np.array(out["smoothed"][0]["covariance"])
    assert cov == pytest.approx(cov.T, abs=1e-10)

    with pytest.raises(ValueError):
        smooth_trajectory(mean=[0.0], covariance=[[1.0]], steps=[])
    with pytest.raises(ValueError):
        smooth_trajectory(mean=[0.0], covariance=[[1.0]],
                          steps=[{"F": [[1.0]], "Q": [[0.0]],
                                  "H": [[1.0]], "z": [1.0, 2.0],
                                  "R": [[1.0]]}])
    with pytest.raises(ValueError):
        smooth_trajectory(mean=[0.0], covariance=[[1.0]],
                          steps=[{"F": [[1.0]], "Q": [[0.0]],
                                  "H": [[1.0]], "z": [1.0], "R": [[0.0]]}])
    with pytest.raises(ValueError):
        smooth_trajectory(mean=[0.0], covariance=[[-1.0]],
                          steps=[{"F": [[1.0]], "Q": [[0.0]],
                                  "H": [[1.0]], "z": [1.0], "R": [[1.0]]}])


def test_api_kalman_smoother():
    c = TestClient(create_app(token=TOKEN))
    body = {
        "mean": [0.0], "covariance": [[1.0]],
        "steps": [{"F": [[1.0]], "Q": [[0.0]], "H": [[1.0]],
                   "z": [1.0], "R": [[1.0]]}],
    }
    r = c.post("/api/v1/infinity/kalman/smooth", headers=RESEARCHER, json=body)
    assert r.status_code == 200
    out = r.json()
    assert out["smoothed"][0]["mean"] == pytest.approx([0.5])
    assert out["n_steps"] == 1
    assert c.post("/api/v1/infinity/kalman/smooth", headers=AUTH,
                  json=body).status_code == 403
    bad = {**body, "steps": []}
    assert c.post("/api/v1/infinity/kalman/smooth", headers=RESEARCHER,
                  json=bad).status_code == 422
    assert c.post("/api/v1/infinity/kalman/smooth",
                  json=body).status_code == 401
