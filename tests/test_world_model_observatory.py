"""World Model v0 + Civilization Observatory v0 tests (honest scope:
diagonal Gaussian belief tracker and descriptive longitudinal indicators)."""
import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.infinity import FOUNDATION_SYSTEMS
from nirl_omega.infinity.observatory import CivilizationObservatory
from nirl_omega.infinity.world_model import WorldModel

TOKEN = "wm-obs-test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}


# ---------------------------------------------------------------- world model
def test_world_model_prior_observe_update_and_history():
    wm = WorldModel("demo")
    wm.set_state("x", mean=0.0, variance=1.0, provenance="prior:lab")
    assert wm.uncertainty()["x"] == pytest.approx(1.0)
    wm.observe("x", value=10.0, observation_variance=1.0, provenance="sensor:1")
    snap = wm.snapshot()
    assert snap["mean"]["x"] == pytest.approx(5.0)
    assert snap["variance"]["x"] == pytest.approx(0.5)
    assert wm.uncertainty()["x"] == pytest.approx(0.5 ** 0.5)
    assert wm.verify_history() is True
    assert snap["history_entries"] == 2
    # snapshots are copies, caller mutation cannot alter the model
    snap["mean"]["x"] = 999.0
    assert wm.snapshot()["mean"]["x"] == pytest.approx(5.0)


def test_world_model_predict_and_validation():
    wm = WorldModel("demo")
    wm.set_state("a", mean=1.0, variance=1.0, provenance="p")
    wm.set_state("b", mean=2.0, variance=4.0, provenance="p")
    wm.predict(
        transition={"a": {"a": 2.0}, "b": {"a": 1.0, "b": 1.0}},
        process_noise={"a": 0.5, "b": 0.0},
        provenance="model:linear",
    )
    snap = wm.snapshot()
    assert snap["mean"]["a"] == pytest.approx(2.0)
    assert snap["variance"]["a"] == pytest.approx(4.5)
    assert snap["mean"]["b"] == pytest.approx(3.0)
    assert snap["variance"]["b"] == pytest.approx(5.0)
    assert wm.verify_history() is True

    with pytest.raises(ValueError):
        wm.set_state("c", mean=0.0, variance=-1.0, provenance="p")
    with pytest.raises(ValueError):
        wm.set_state("c", mean=0.0, variance=1.0, provenance="")
    with pytest.raises(ValueError):
        wm.observe("missing", value=1.0, observation_variance=1.0, provenance="p")
    with pytest.raises(ValueError):
        wm.observe("a", value=1.0, observation_variance=0.0, provenance="p")
    with pytest.raises(ValueError):
        wm.observe("a", value=1.0, observation_variance=1.0, provenance="")
    with pytest.raises(ValueError):
        wm.predict({"a": {"a": 1.0}}, process_noise={"a": -0.1}, provenance="p")
    with pytest.raises(ValueError):
        wm.predict({"unknown": {"a": 1.0}}, process_noise={}, provenance="p")


# ---------------------------------------------------------------- observatory
def test_observatory_trend_composite_and_immutability():
    obs = CivilizationObservatory()
    with pytest.raises(ValueError):
        obs.add_indicator("a", "A", "index", "")
    obs.add_indicator("a", "A", "index", "source:real")
    obs.add_indicator("b", "B", "index", "source:real")
    with pytest.raises(ValueError):
        obs.add_indicator("a", "A dup", "index", "source:real")
    for year, val in [(2000, 0), (2001, 3), (2002, 6), (2003, 9)]:
        obs.record("a", year, val, "source:real")
    for year, val in [(2000, 10), (2001, 7), (2002, 4), (2003, 1)]:
        obs.record("b", year, val, "source:real")
    trend = obs.trend("a")
    assert trend["slope"] == pytest.approx(3.0) and trend["n"] == 4
    assert obs.composite(2000)["score"] == pytest.approx(0.5)
    assert obs.composite(2003)["score"] == pytest.approx(0.5)
    assert obs.composite(1999)["status"] == "NOT_RUN"
    assert obs.composite(2000)["note"].startswith("descriptive")
    with pytest.raises(ValueError):
        obs.record("a", 2000, 99, "source:real")  # duplicate year, no overwrite
    with pytest.raises(ValueError):
        obs.record("a", 2004, 1, "")
    with pytest.raises(KeyError):
        obs.record("zz", 2000, 1, "source:real")
    with pytest.raises(ValueError):
        obs.record("a", 2005, float("nan"), "source:real")
    series = obs.series("a")
    series[0]["value"] = 999  # copy: internal data unchanged
    assert obs.series("a")[0]["value"] == 0
    summary = obs.summary()
    assert summary["indicators"] == 2 and summary["observations"] == 8
    assert obs.trend("only_one") == {"status": "NOT_RUN", "reason": "indicator not found"}


# ---------------------------------------------------------------- registries
def test_world_model_and_observatory_foundations_tested():
    status = {f["system_id"]: f["status"] for f in FOUNDATION_SYSTEMS}
    assert status["world_model"] == "tested"
    assert status["civilization_observatory"] == "tested"


# ---------------------------------------------------------------- API
def test_api_world_model_and_observatory():
    c = TestClient(create_app(token=TOKEN))
    r = c.post("/api/v1/infinity/world-model", headers=RESEARCHER,
               json={"name": "demo", "states": [
                   {"name": "x", "mean": 0.0, "variance": 1.0, "provenance": "prior:lab"}]})
    assert r.status_code == 201
    mid = r.json()["model_id"]
    r = c.post(f"/api/v1/infinity/world-model/{mid}/observe", headers=RESEARCHER,
               json={"name": "x", "value": 10.0, "observation_variance": 1.0,
                     "provenance": "sensor:1"})
    assert r.status_code == 200
    assert r.json()["mean"]["x"] == pytest.approx(5.0)
    r = c.get(f"/api/v1/infinity/world-model/{mid}", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["variance"]["x"] == pytest.approx(0.5)
    assert c.get("/api/v1/infinity/world-model/nope", headers=AUTH).status_code == 404
    # viewer cannot mutate
    assert c.post(f"/api/v1/infinity/world-model/{mid}/observe", headers=AUTH,
                  json={"name": "x", "value": 1.0, "observation_variance": 1.0,
                        "provenance": "s"}).status_code == 403

    r = c.post("/api/v1/infinity/observatory/indicators", headers=RESEARCHER,
               json={"indicator_id": "gdp", "name": "GDP", "unit": "USD",
                     "provenance": "source:real"})
    assert r.status_code == 201
    for year, val in [(2000, 10), (2001, 20)]:
        r = c.post("/api/v1/infinity/observatory/indicators/gdp/observations",
                   headers=RESEARCHER,
                   json={"year": year, "value": val, "source": "source:real"})
        assert r.status_code == 201
    r = c.get("/api/v1/infinity/observatory/indicators/gdp", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["trend"]["slope"] == pytest.approx(10.0)
    r = c.get("/api/v1/infinity/observatory/composite", headers=AUTH,
              params={"year": 2000})
    assert r.status_code == 200
    assert r.json()["score"] == pytest.approx(0.0)
    r = c.get("/api/v1/infinity/observatory/summary", headers=AUTH)
    assert r.status_code == 200 and r.json()["indicators"] == 1
    assert c.get("/api/v1/infinity/observatory/indicators/nope",
                 headers=AUTH).status_code == 404
