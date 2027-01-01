"""World model / Kalman filter list API tests: pagination, summaries,
persistence across restart."""
from fastapi.testclient import TestClient

from nirl_omega.api import create_app

TOKEN = "model-lists-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}


def test_world_model_and_kalman_list_pagination_and_restart(tmp_path):
    db = str(tmp_path / "models.db")
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    wm_ids = []
    for i in range(3):
        r = c.post("/api/v1/infinity/world-model", headers=RESEARCHER,
                   json={"name": f"wm{i}", "states": [
                       {"name": "x", "mean": float(i), "variance": 1.0,
                        "provenance": "p"}]})
        assert r.status_code == 201
        wm_ids.append(r.json()["model_id"])
    for i in range(2):
        r = c.post("/api/v1/infinity/kalman", headers=RESEARCHER, json={
            "name": f"kf{i}", "states": ["x"], "mean": [float(i)],
            "covariance": [[1.0]], "provenance": "p"})
        assert r.status_code == 201
    r = c.get("/api/v1/infinity/world-model", headers=AUTH)
    assert r.status_code == 200
    b = r.json()
    assert b["count"] == 3 and b["total"] == 3
    assert {m["model_id"] for m in b["models"]} == set(wm_ids)
    assert all("history_entries" in m and m["history_valid"] is True
               for m in b["models"])
    r = c.get("/api/v1/infinity/world-model", headers=AUTH,
              params={"limit": 2, "offset": 2})
    b = r.json()
    assert b["count"] == 1 and b["total"] == 3
    r = c.get("/api/v1/infinity/kalman", headers=AUTH,
              params={"limit": 1})
    b = r.json()
    assert b["count"] == 1 and b["total"] == 2
    assert b["models"][0]["history_valid"] is True
    assert c.get("/api/v1/infinity/world-model", headers=AUTH,
                 params={"limit": 0}).status_code == 422
    assert c.get("/api/v1/infinity/kalman", headers=AUTH,
                 params={"offset": -1}).status_code == 422
    assert c.get("/api/v1/infinity/world-model").status_code == 401
    # restart with same db -> lists still populated
    c2 = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    assert c2.get("/api/v1/infinity/world-model",
                  headers=AUTH).json()["total"] == 3
    assert c2.get("/api/v1/infinity/kalman",
                  headers=AUTH).json()["total"] == 2
