"""Observatory indicators list API tests: pagination + observation counts."""
from fastapi.testclient import TestClient

from nirl_omega.api import create_app

TOKEN = "obs-list-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}


def test_observatory_indicators_list_pagination():
    c = TestClient(create_app(token=TOKEN))
    for i in range(3):
        assert c.post("/api/v1/infinity/observatory/indicators", headers=RESEARCHER,
                      json={"indicator_id": f"ind{i}", "name": f"Ind {i}",
                            "unit": "u", "provenance": "src"}
                      ).status_code == 201
    for year in (2000, 2001):
        assert c.post(
            "/api/v1/infinity/observatory/indicators/ind0/observations",
            headers=RESEARCHER,
            json={"year": year, "value": year, "source": "src"}
        ).status_code == 201
    r = c.get("/api/v1/infinity/observatory/indicators", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 3 and body["total"] == 3
    items = {x["indicator_id"]: x for x in body["indicators"]}
    assert items["ind0"]["observations"] == 2
    assert items["ind1"]["observations"] == 0
    assert items["ind0"]["name"] == "Ind 0"
    assert items["ind0"]["provenance"] == "src"
    # pagination
    r = c.get("/api/v1/infinity/observatory/indicators", headers=AUTH,
              params={"limit": 2, "offset": 1})
    b = r.json()
    assert b["count"] == 2 and b["total"] == 3
    assert b["limit"] == 2 and b["offset"] == 1
    assert c.get("/api/v1/infinity/observatory/indicators", headers=AUTH,
                 params={"limit": 0}).status_code == 422
    assert c.get("/api/v1/infinity/observatory/indicators", headers=AUTH,
                 params={"offset": -1}).status_code == 422
    assert c.get("/api/v1/infinity/observatory/indicators").status_code == 401
