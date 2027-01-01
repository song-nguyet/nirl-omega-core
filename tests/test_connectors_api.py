"""Federation connector metadata API/CLI tests (no network calls)."""
import json

from fastapi.testclient import TestClient

from nirl_omega.api import create_app

TOKEN = "connectors-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def test_connectors_api_and_cli(capsys):
    c = TestClient(create_app(token=TOKEN))
    r = c.get("/api/v1/federation/connectors", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 7
    names = {x["name"] for x in body["connectors"]}
    assert names == {"noaa", "cern", "uniprot", "crossref", "nasa", "esa",
                     "materials-project"}
    by_name = {x["name"]: x for x in body["connectors"]}
    noaa = by_name["noaa"]
    assert "NOAA" in noaa["source"]
    assert noaa["license"] and noaa["access_policy"] and noaa["rate_limit"]
    assert noaa["kind"] == "observation"
    assert by_name["materials-project"]["url"] is None
    r = c.get("/api/v1/federation/connectors/noaa", headers=AUTH)
    assert r.status_code == 200 and r.json()["name"] == "noaa"
    assert c.get("/api/v1/federation/connectors/nope",
                 headers=AUTH).status_code == 404
    assert c.get("/api/v1/federation/connectors").status_code == 401
    # honest note: metadata only; no fetch through this endpoint
    assert "no network" in body["note"].lower()

    from nirl_omega.cli import main
    assert main(["connectors"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["count"] == 7
    assert main(["connectors", "--name", "noaa"]) == 0
    one = json.loads(capsys.readouterr().out)
    assert one["name"] == "noaa"
    assert main(["connectors", "--name", "nope"]) == 1
