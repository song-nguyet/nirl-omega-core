"""API pagination tests: limit/offset clamping, validation, total counts on
DB CRUD lists, review cases, claims, ingestion."""
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.ingestion import IngestionStore
from nirl_omega.security import RESOURCE_LIMITS

TOKEN = "pagination-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}
MAX_PAGE = RESOURCE_LIMITS["max_page_size"]


def test_projects_pagination_and_validation():
    c = TestClient(create_app(token=TOKEN))
    ids = []
    for i in range(5):
        r = c.post("/api/v1/projects", headers=RESEARCHER,
                   json={"name": f"p{i}"})
        assert r.status_code == 201
        ids.append(r.json()["id"])
    r = c.get("/api/v1/projects", headers=AUTH, params={"limit": 2})
    assert r.status_code == 200
    b = r.json()
    assert b["count"] == 2 and b["total"] == 5
    assert b["limit"] == 2 and b["offset"] == 0
    page1 = [p["id"] for p in b["projects"]]
    assert len(page1) == 2 and set(page1) <= set(ids)
    r = c.get("/api/v1/projects", headers=AUTH,
              params={"limit": 2, "offset": 2})
    page2 = [p["id"] for p in r.json()["projects"]]
    assert len(page2) == 2 and not set(page1) & set(page2)
    r = c.get("/api/v1/projects", headers=AUTH,
              params={"limit": 10, "offset": 4})
    page3 = [p["id"] for p in r.json()["projects"]]
    assert len(page3) == 1 and set(page3) <= set(ids)
    assert set(page1) | set(page2) | set(page3) == set(ids)
    r = c.get("/api/v1/projects", headers=AUTH,
              params={"limit": 10, "offset": 10})
    assert r.json()["projects"] == [] and r.json()["total"] == 5
    r = c.get("/api/v1/projects", headers=AUTH, params={"limit": 999})
    assert r.json()["limit"] == MAX_PAGE
    assert c.get("/api/v1/projects", headers=AUTH,
                 params={"limit": 0}).status_code == 422
    assert c.get("/api/v1/projects", headers=AUTH,
                 params={"offset": -1}).status_code == 422
    # hypotheses endpoint shares the same pagination contract
    for i in range(3):
        assert c.post("/api/v1/hypotheses", headers=RESEARCHER, json={
            "statement": f"s{i}", "falsification_condition": "f"}).status_code == 201
    r = c.get("/api/v1/hypotheses", headers=AUTH,
              params={"limit": 1, "offset": 1})
    b = r.json()
    assert b["count"] == 1 and b["total"] == 3
    assert b["limit"] == 1 and b["offset"] == 1


def test_in_memory_list_pagination_cases_claims_ingestion(tmp_path):
    db = str(tmp_path / "page.db")
    store = IngestionStore(db_path=db)
    for i in range(3):
        store.store_record({"connector": f"c{i}", "status": "PASS",
                            "source": "test", "payload_sha256": "d" * 64})
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    # review cases
    for i in range(3):
        assert c.post("/api/v1/review-cases", headers=RESEARCHER, json={
            "claim_id": f"rc{i}", "title": "t", "author": "a"}).status_code == 201
    r = c.get("/api/v1/review-cases", headers=AUTH, params={"limit": 2})
    b = r.json()
    assert b["count"] == 2 and b["total"] == 3
    r = c.get("/api/v1/review-cases", headers=AUTH,
              params={"limit": 2, "offset": 2})
    assert r.json()["count"] == 1
    # claims
    for i in range(2):
        assert c.post("/api/v1/claims", headers=RESEARCHER, json={
            "claim_id": f"cl{i}", "statement": "s",
            "provenance": "p"}).status_code == 201
    r = c.get("/api/v1/claims", headers=AUTH,
              params={"limit": 1, "offset": 1})
    b = r.json()
    assert b["count"] == 1 and b["total"] == 2
    # ingestion
    r = c.get("/api/v1/ingestion", headers=AUTH,
              params={"limit": 1, "offset": 1})
    b = r.json()
    assert b["count"] == 1 and b["total"] == 3
    assert len(b["entries"]) == 1
    # invalid page params on in-memory lists
    assert c.get("/api/v1/claims", headers=AUTH,
                 params={"limit": 0}).status_code == 422
    assert c.get("/api/v1/ingestion", headers=AUTH,
                 params={"offset": -5}).status_code == 422
