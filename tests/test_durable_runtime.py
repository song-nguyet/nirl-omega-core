"""Durable runtime state (workflow / world model / observatory) tests."""
import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.durable import ConflictError, DurableStore
from nirl_omega.infinity import (
    CivilizationObservatory,
    ResearchProject,
    WorldModel,
)

TOKEN = "durable-runtime-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}


def test_durable_state_kv_versioned(tmp_path):
    s = DurableStore(tmp_path / "s.db")
    assert s.integrity_check()["schema_version"] == 2
    r1 = s.save_state("workflow", "p1", {"a": 1})
    assert r1["version"] == 1
    r2 = s.save_state("workflow", "p1", {"a": 2}, expected_version=1)
    assert r2["version"] == 2
    with pytest.raises(ConflictError):
        s.save_state("workflow", "p1", {"a": 3}, expected_version=1)
    got = s.get_state("workflow", "p1")
    assert got["payload"] == {"a": 2} and got["version"] == 2
    rows = s.all_state("workflow")
    assert len(rows) == 1 and rows[0]["item_id"] == "p1"
    hist = s.history("runtime_state", "workflow:p1")
    assert [h["version"] for h in hist] == [1, 2]
    assert s.get_state("workflow", "missing") is None
    assert s.all_state("other") == []
    with pytest.raises(ValueError):
        s.save_state("", "x", {})
    with pytest.raises(ValueError):
        s.save_state("ns", "", {})
    s.close()


def test_model_serialization_roundtrips():
    p = ResearchProject("t", "a")
    p.advance(note="n")
    p2 = ResearchProject.from_dict(p.to_dict())
    assert p2.project_id == p.project_id
    assert p2.step_index == 1 and p2.verify_history()
    assert p2.to_dict() == p.to_dict()

    wm = WorldModel("w")
    wm.set_state("x", 0.0, 1.0, "p")
    wm.observe("x", 10.0, 1.0, "p")
    wm2 = WorldModel.from_state(wm.to_state())
    assert wm2.model_id == wm.model_id
    assert wm2.snapshot()["mean"]["x"] == pytest.approx(5.0)
    assert wm2.verify_history()

    obs = CivilizationObservatory()
    obs.add_indicator("a", "A", "u", "p")
    obs.record("a", 2000, 1.0, "p")
    obs2 = CivilizationObservatory.from_state(obs.to_state())
    assert obs2.series("a") == [{"year": 2000, "value": 1.0, "source": "p"}]
    assert obs2.summary()["indicators"] == 1


def test_api_runtime_state_persists_across_restart(tmp_path):
    db = str(tmp_path / "fabric.db")
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    r = c.post("/api/v1/infinity/workflow", headers=RESEARCHER,
               json={"title": "persist", "proposer": "alice"})
    assert r.status_code == 201
    pid = r.json()["project_id"]
    assert c.post(f"/api/v1/infinity/workflow/{pid}/advance", headers=RESEARCHER,
                  json={"note": "step one"}).status_code == 200

    r = c.post("/api/v1/infinity/world-model", headers=RESEARCHER,
               json={"name": "wm", "states": [
                   {"name": "x", "mean": 0.0, "variance": 1.0, "provenance": "p"}]})
    assert r.status_code == 201
    mid = r.json()["model_id"]
    r = c.post(f"/api/v1/infinity/world-model/{mid}/observe", headers=RESEARCHER,
               json={"name": "x", "value": 10.0, "observation_variance": 1.0,
                     "provenance": "s"})
    assert r.status_code == 200

    r = c.post("/api/v1/infinity/observatory/indicators", headers=RESEARCHER,
               json={"indicator_id": "gdp", "name": "GDP", "unit": "USD",
                     "provenance": "src"})
    assert r.status_code == 201
    for year, val in [(2000, 10), (2001, 20)]:
        r = c.post("/api/v1/infinity/observatory/indicators/gdp/observations",
                   headers=RESEARCHER,
                   json={"year": year, "value": val, "source": "src"})
        assert r.status_code == 201

    # simulated process restart with the same DB file
    c2 = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    r = c2.get(f"/api/v1/infinity/workflow/{pid}", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["step_index"] == 1 and r.json()["versions"] == 2
    assert r.json()["history_valid"] is True
    r = c2.get(f"/api/v1/infinity/world-model/{mid}", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["mean"]["x"] == pytest.approx(5.0)
    assert r.json()["history_valid"] is True
    r = c2.get("/api/v1/infinity/observatory/indicators/gdp", headers=AUTH)
    assert r.status_code == 200 and len(r.json()["series"]) == 2
    assert r.json()["trend"]["slope"] == pytest.approx(10.0)
    r = c2.get("/api/v1/infinity/observatory/summary", headers=AUTH)
    assert r.json()["indicators"] == 1 and r.json()["observations"] == 2

    # continued mutations after restart persist too
    assert c2.post(f"/api/v1/infinity/workflow/{pid}/advance", headers=RESEARCHER,
                   json={"note": "step two"}).json()["step_index"] == 2
    assert c2.post("/api/v1/fabric/nodes", headers=RESEARCHER,
                   json={"node_id": "n1", "kind": "claim",
                         "text": "quantum entanglement", "provenance": "p"}
                   ).status_code == 201
    c3 = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    assert c3.get(f"/api/v1/infinity/workflow/{pid}",
                  headers=AUTH).json()["step_index"] == 2


def test_api_in_memory_without_db_path_has_no_persistence():
    c = TestClient(create_app(token=TOKEN))
    r = c.post("/api/v1/infinity/workflow", headers=RESEARCHER,
               json={"title": "ephemeral", "proposer": "alice"})
    pid = r.json()["project_id"]
    c2 = TestClient(create_app(token=TOKEN))
    assert c2.get(f"/api/v1/infinity/workflow/{pid}", headers=AUTH).status_code == 404
