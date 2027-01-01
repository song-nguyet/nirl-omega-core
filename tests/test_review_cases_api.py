"""Review-case API tests wiring ReviewManager E0-E4 gates: sequential levels,
evidence requirements, COI/self-approval/unaffiliated E4, RBAC, durability."""
from fastapi.testclient import TestClient

from nirl_omega.api import create_app

TOKEN = "review-cases-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}
REVIEWER = {**AUTH, "X-NIRL-Role": "reviewer"}


def _case(c, author="alice", affiliation="Lab A"):
    r = c.post("/api/v1/review-cases", headers=RESEARCHER, json={
        "claim_id": "claim-x", "title": "Effect X is real",
        "author": author, "author_affiliation": affiliation,
        "agents": ["agent-1"]})
    assert r.status_code == 201, r.text
    return r.json()["case_id"]


def _add_all_evidence(c, cid):
    kinds = ["claim_statement", "falsification_condition", "unit_test",
             "baseline_record", "dataset_record", "analysis_record",
             "independent_replication_record", "unaffiliated_review_record"]
    for kind in kinds:
        r = c.post(f"/api/v1/review-cases/{cid}/evidence", headers=RESEARCHER,
                   json={"kind": kind, "reference": f"ref:{kind}",
                         "submitted_by": "alice"})
        assert r.status_code == 200, r.text


def test_review_case_lifecycle_e0_to_e4_gates():
    c = TestClient(create_app(token=TOKEN))
    cid = _case(c)
    r = c.get(f"/api/v1/review-cases/{cid}", headers=AUTH)
    assert r.status_code == 200 and r.json()["current_level"] is None
    # cannot skip levels or approve without evidence
    body = {"level": "E1", "reviewer": "bob", "reviewer_affiliation": "Lab B",
            "coi_declaration": "no conflicts"}
    assert c.post(f"/api/v1/review-cases/{cid}/approve", headers=REVIEWER,
                  json=body).status_code == 422
    # unknown evidence kind rejected
    assert c.post(f"/api/v1/review-cases/{cid}/evidence", headers=RESEARCHER,
                  json={"kind": "bogus", "reference": "x"}).status_code == 422
    _add_all_evidence(c, cid)
    for level in ("E0", "E1", "E2", "E3"):
        r = c.post(f"/api/v1/review-cases/{cid}/approve", headers=REVIEWER,
                   json={**body, "level": level})
        assert r.status_code == 200, r.text
        assert r.json()["case"]["current_level"] == level
        assert r.json()["record"]["level"] == level
    # missing COI declaration rejected at API validation
    assert c.post(f"/api/v1/review-cases/{cid}/approve", headers=REVIEWER,
                  json={"level": "E4", "reviewer": "bob"}).status_code == 422
    # E4: author cannot self-approve
    e4 = {**body, "level": "E4", "reviewer": "alice",
          "reviewer_affiliation": "Lab C"}
    r = c.post(f"/api/v1/review-cases/{cid}/approve", headers=REVIEWER, json=e4)
    assert r.status_code == 422 and "author cannot approve" in r.json()["detail"]
    # E4: same affiliation not unaffiliated
    e4b = {**body, "level": "E4", "reviewer": "bob",
           "reviewer_affiliation": "Lab A"}
    r = c.post(f"/api/v1/review-cases/{cid}/approve", headers=REVIEWER, json=e4b)
    assert r.status_code == 422 and "affiliation" in r.json()["detail"]
    # E4: declared affiliate rejected
    e4c = {**body, "level": "E4", "reviewer": "bob",
           "reviewer_affiliation": "Lab B", "affiliated": True}
    r = c.post(f"/api/v1/review-cases/{cid}/approve", headers=REVIEWER, json=e4c)
    assert r.status_code == 422 and "unaffiliated" in r.json()["detail"]
    # valid unaffiliated reviewer with COI passes
    e4d = {**body, "level": "E4", "reviewer": "carol",
           "reviewer_affiliation": "Lab C"}
    r = c.post(f"/api/v1/review-cases/{cid}/approve", headers=REVIEWER, json=e4d)
    assert r.status_code == 200 and r.json()["case"]["current_level"] == "E4"
    # listing and unknown cases
    r = c.get("/api/v1/review-cases", headers=AUTH)
    assert r.status_code == 200 and r.json()["count"] == 1
    assert c.get("/api/v1/review-cases/nope", headers=AUTH).status_code == 404
    assert c.post("/api/v1/review-cases/nope/evidence", headers=RESEARCHER,
                  json={"kind": "unit_test", "reference": "r"}).status_code == 404
    assert c.post("/api/v1/review-cases/nope/approve", headers=REVIEWER,
                  json=e4d).status_code == 404
    # duplicate case rejected
    r = c.post("/api/v1/review-cases", headers=RESEARCHER, json={
        "claim_id": "claim-x", "title": "dup", "author": "alice"})
    assert r.status_code == 422


def test_review_cases_rbac_and_durability(tmp_path):
    db = str(tmp_path / "reviews.db")
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    # auth/rbac
    assert c.post("/api/v1/review-cases",
                  json={"claim_id": "x", "title": "t",
                        "author": "alice"}).status_code == 401
    assert c.post("/api/v1/review-cases", headers=AUTH,
                  json={"claim_id": "x", "title": "t",
                        "author": "alice"}).status_code == 403
    cid = _case(c, author="alice", affiliation="Lab A")
    assert c.post(f"/api/v1/review-cases/{cid}/evidence", headers=AUTH,
                  json={"kind": "claim_statement", "reference": "r"}
                  ).status_code == 403
    for kind in ("claim_statement", "falsification_condition"):
        assert c.post(f"/api/v1/review-cases/{cid}/evidence",
                      headers=RESEARCHER,
                      json={"kind": kind, "reference": f"ref:{kind}"}
                      ).status_code == 200
    body = {"level": "E0", "reviewer": "bob",
            "reviewer_affiliation": "Lab B", "coi_declaration": "none"}
    assert c.post(f"/api/v1/review-cases/{cid}/approve", headers=RESEARCHER,
                  json=body).status_code == 403
    assert c.post(f"/api/v1/review-cases/{cid}/approve", headers=REVIEWER,
                  json=body).status_code == 200
    # restart: case persisted with evidence + E0 approval
    c2 = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    r = c2.get(f"/api/v1/review-cases/{cid}", headers=AUTH)
    assert r.status_code == 200
    body2 = r.json()
    assert body2["current_level"] == "E0"
    assert len(body2["evidence"]) == 2 and len(body2["approvals"]) == 1
