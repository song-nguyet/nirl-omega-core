"""Filters for claims list and review-cases list."""
from fastapi.testclient import TestClient

from nirl_omega.api import create_app

TOKEN = "filters-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}
REVIEWER = {**AUTH, "X-NIRL-Role": "reviewer"}


def test_claims_list_filters():
    c = TestClient(create_app(token=TOKEN))
    for cid, prop, repo in (("c1", "alice", "repo-a"),
                            ("c2", "bob", "repo-a"),
                            ("c3", "alice", "repo-b")):
        assert c.post("/api/v1/claims", headers=RESEARCHER, json={
            "claim_id": cid, "statement": "s", "provenance": "p",
            "proposer": prop, "source_repo": repo}).status_code == 201
    body = c.get("/api/v1/claims", headers=AUTH,
                 params={"proposer": "alice"}).json()
    assert body["total"] == 2
    assert {x["claim_id"] for x in body["claims"]} == {"c1", "c3"}
    body = c.get("/api/v1/claims", headers=AUTH,
                 params={"source_repo": "repo-a"}).json()
    assert body["total"] == 2
    assert {x["claim_id"] for x in body["claims"]} == {"c1", "c2"}
    # status filter: confirm c1 first
    assert c.post("/api/v1/claims/c1/status", headers=REVIEWER, json={
        "status": "CONFIRMED", "evidence_refs": ["ledger:1"],
        "reviewer": "carol", "coi_declaration": "none"}).status_code == 200
    body = c.get("/api/v1/claims", headers=AUTH,
                 params={"status": "CONFIRMED"}).json()
    assert body["total"] == 1 and body["claims"][0]["claim_id"] == "c1"
    body = c.get("/api/v1/claims", headers=AUTH,
                 params={"status": "NOT_RUN", "proposer": "alice"}).json()
    assert body["total"] == 1 and body["claims"][0]["claim_id"] == "c3"
    # filter + pagination
    body = c.get("/api/v1/claims", headers=AUTH,
                 params={"proposer": "alice", "limit": 1, "offset": 1}).json()
    assert body["count"] == 1 and body["total"] == 2
    assert c.get("/api/v1/claims", headers=AUTH,
                 params={"status": "BOGUS"}).status_code == 422


def test_review_cases_list_filters():
    c = TestClient(create_app(token=TOKEN))
    for cid, title, author in (("cl1", "t1", "alice"),
                               ("cl2", "t2", "bob"),
                               ("cl3", "t3", "alice")):
        assert c.post("/api/v1/review-cases", headers=RESEARCHER, json={
            "claim_id": cid, "title": title, "author": author
        }).status_code == 201
    body = c.get("/api/v1/review-cases", headers=AUTH,
                 params={"author": "alice"}).json()
    assert body["total"] == 2
    assert {x["claim_id"] for x in body["cases"]} == {"cl1", "cl3"}
    body = c.get("/api/v1/review-cases", headers=AUTH,
                 params={"claim_id": "cl2"}).json()
    assert body["total"] == 1 and body["cases"][0]["author"] == "bob"
    body = c.get("/api/v1/review-cases", headers=AUTH,
                 params={"author": "alice", "limit": 1, "offset": 1}).json()
    assert body["count"] == 1 and body["total"] == 2
    body = c.get("/api/v1/review-cases", headers=AUTH,
                 params={"author": "nobody"}).json()
    assert body["total"] == 0 and body["cases"] == []
