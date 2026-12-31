"""Civilization Observatory v1 analytics tests: Mann-Kendall trend test,
Theil-Sen bootstrap CI, changepoint, composite series, API endpoints."""
import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.infinity.observatory import CivilizationObservatory

TOKEN = "obs-analytics-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}


def _obs_with(values, indicator="a"):
    obs = CivilizationObservatory()
    obs.add_indicator(indicator, indicator.upper(), "index", "source:test")
    for i, v in enumerate(values):
        obs.record(indicator, 2000 + i, v, "source:test")
    return obs


def test_mann_kendall_increasing_decreasing_and_ties():
    obs = _obs_with(range(1, 11))
    mk = obs.mann_kendall("a")
    assert mk["S"] == 45
    assert mk["tau"] == pytest.approx(1.0)
    assert mk["z"] > 3.5
    assert mk["p_value"] < 0.001
    assert mk["trend"] == "increasing"
    assert mk["note"].startswith("descriptive")

    obs_d = _obs_with(list(range(10, 0, -1)))
    mkd = obs_d.mann_kendall("a")
    assert mkd["S"] == -45 and mkd["tau"] == pytest.approx(-1.0)
    assert mkd["trend"] == "decreasing"

    obs_t = _obs_with([5, 5, 5, 5])
    mkt = obs_t.mann_kendall("a")
    assert mkt["S"] == 0 and mkt["z"] == 0.0
    assert mkt["p_value"] == 1.0 and mkt["trend"] == "no trend"

    obs_short = _obs_with([1, 2])
    assert obs_short.mann_kendall("a")["status"] == "NOT_RUN"
    assert obs.mann_kendall("missing")["status"] == "NOT_RUN"


def test_theil_sen_bootstrap_ci_and_changepoint():
    obs = _obs_with([0, 3, 6, 9, 12])
    ci = obs.theil_sen_ci("a", n_boot=300, alpha=0.05, seed=0)
    assert ci["slope"] == pytest.approx(3.0)
    assert ci["ci_low"] <= ci["slope"] <= ci["ci_high"]
    ci2 = obs.theil_sen_ci("a", n_boot=300, alpha=0.05, seed=0)
    assert (ci2["ci_low"], ci2["ci_high"]) == (ci["ci_low"], ci["ci_high"])
    assert obs.theil_sen_ci("missing")["status"] == "NOT_RUN"
    assert _obs_with([1]) .theil_sen_ci("a")["status"] == "NOT_RUN"

    cp_obs = CivilizationObservatory()
    cp_obs.add_indicator("b", "B", "u", "src")
    for year, val in [(2000, 0.0), (2001, 0.1), (2002, -0.1),
                      (2003, 1.0), (2004, 1.1), (2005, 0.9)]:
        cp_obs.record("b", year, val, "src")
    cp = cp_obs.changepoint("b")
    assert cp["index"] == 3 and cp["year"] == 2003
    assert cp["mean_left"] == pytest.approx(0.0, abs=0.11)
    assert cp["mean_right"] == pytest.approx(1.0, abs=0.11)
    assert cp["note"].startswith("descriptive")
    assert cp_obs.changepoint("missing")["status"] == "NOT_RUN"
    short = _obs_with([1, 2, 3])
    assert short.changepoint("a")["status"] == "NOT_RUN"


def test_composite_series_and_api_analysis():
    obs = CivilizationObservatory()
    obs.add_indicator("a", "A", "u", "src")
    obs.add_indicator("b", "B", "u", "src")
    for year, val in [(2000, 0), (2001, 3), (2002, 6), (2003, 9)]:
        obs.record("a", year, val, "src")
    for year, val in [(2000, 10), (2001, 7), (2002, 4), (2003, 1)]:
        obs.record("b", year, val, "src")
    series = obs.composite_series()
    assert [p["year"] for p in series["series"]] == [2000, 2001, 2002, 2003]
    assert all(p["score"] == pytest.approx(0.5) for p in series["series"])
    assert series["series"][0]["n_indicators"] == 2
    weighted = obs.composite_series(weights={"a": 1.0, "b": 0.0})
    assert weighted["series"][0]["score"] == pytest.approx(0.0)
    assert weighted["series"][-1]["score"] == pytest.approx(1.0)
    assert obs.composite_series(years=[1999])["series"] == []

    c = TestClient(create_app(token=TOKEN))
    assert c.post("/api/v1/infinity/observatory/indicators", headers=RESEARCHER,
                  json={"indicator_id": "gdp", "name": "GDP", "unit": "USD",
                        "provenance": "src"}).status_code == 201
    for year, val in zip(range(2000, 2010), range(1, 11), strict=True):
        assert c.post(
            "/api/v1/infinity/observatory/indicators/gdp/observations",
            headers=RESEARCHER,
            json={"year": year, "value": val, "source": "src"}
        ).status_code == 201
    r = c.get("/api/v1/infinity/observatory/indicators/gdp/analysis",
              headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["trend"]["slope"] == pytest.approx(1.0)
    assert body["mann_kendall"]["trend"] == "increasing"
    assert body["slope_ci"]["ci_low"] <= 1.0 <= body["slope_ci"]["ci_high"]
    assert body["changepoint"]["status"] == "RUN"
    r = c.post("/api/v1/infinity/observatory/composite-series", headers=AUTH,
               json={"weights": {"gdp": 1.0}})
    assert r.status_code == 200
    assert len(r.json()["series"]) == 10
    assert r.status_code == 200
    assert c.get(
        "/api/v1/infinity/observatory/indicators/nope/analysis",
        headers=AUTH).status_code == 404
