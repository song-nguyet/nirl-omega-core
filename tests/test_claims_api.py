"""Claim registry tests: evidence-required status transitions, no
self-review, COI mandatory, API RBAC, durability and report integration."""
import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.claims import ClaimRegistry
from nirl_omega.report import build_report, render_markdown

TOKEN = "claims-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}
REVIEWER = {**AUTH, "X-NIRL-Role": "reviewer"}


def test_claim_registry_transitions_and_gates():
    reg = ClaimRegistry()
    with pytest.raises(ValueError):
        reg.register("c1", "statement", "", provenance="")
    with pytest.raises(ValueError):
        reg.register("c1", "", "", provenance="src")
    c = reg.register("c1", "Gram attack Top-1 at chance", "neuralese-sdk",
                     commit_sha="abc123", provenance="paper:audit",
                     proposer="alice")
    assert c["status"] == "NOT_RUN" and c["proposer"] == "alice"
    with pytest.raises(ValueError):
        reg.register("c1", "dup", "", provenance="src")
    # cannot set CONFIRMED without evidence / reviewer / COI
    with pytest.raises(ValueError):
        reg.set_status("c1", "CONFIRMED", [], "bob", "no conflict")
    with pytest.raises(ValueError):
        reg.set_status("c1", "CONFIRMED", ["ledger:1"], "", "no conflict")
    with pytest.raises(ValueError):
        reg.set_status("c1", "CONFIRMED", ["ledger:1"], "bob", "")
    # proposer cannot self-review
    with pytest.raises(ValueError):
        reg.set_status("c1", "CONFIRMED", ["ledger:1"], "alice", "none")
    with pytest.raises(ValueError):
        reg.set_status("c1", "MAYBE", ["ledger:1"], "bob", "none")
    with pytest.raises(KeyError):
        reg.set_status("missing", "CONFIRMED", ["ledger:1"], "bob", "none")
    out = reg.set_status("c1", "CONFIRMED", ["ledger:1", "ledger:2"], "bob",
                         "no conflicts of interest")
    assert out["status"] == "CONFIRMED"
    assert out["history"][-1]["reviewer"] == "bob"
    assert out["history"][-1]["coi_declaration"] == "no conflicts of interest"
    assert len(out["history"]) == 1
    # rejected status still requires evidence
    with pytest.raises(ValueError):
        reg.set_status("c1", "REJECTED", [], "bob", "none")
    out2 = reg.set_status("c1", "REJECTED", ["ledger:3"], "carol", "none")
    assert out2["status"] == "REJECTED" and len(out2["history"]) == 2
    assert reg.summary()["total"] == 1
    assert reg.summary()["by_status"]["REJECTED"] == 1


def test_claims_api_rbac_durable_and_report(tmp_path):
    db = str(tmp_path / "claims.db")
    lp = tmp_path / "ledger.jsonl"
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db,
                              ledger_path=str(lp)))
    assert c.post("/api/v1/claims", json={
        "claim_id": "x", "statement": "s", "provenance": "p"}).status_code == 401
    assert c.post("/api/v1/claims", headers=AUTH, json={
        "claim_id": "x", "statement": "s", "provenance": "p"}).status_code == 403
    body = {"claim_id": "c1", "statement": "Claims need evidence",
            "source_repo": "neuralese-sdk", "commit_sha": "abc",
            "provenance": "paper:audit", "proposer": "alice"}
    r = c.post("/api/v1/claims", headers=RESEARCHER, json=body)
    assert r.status_code == 201 and r.json()["status"] == "NOT_RUN"
    assert c.post("/api/v1/claims", headers=RESEARCHER,
                  json=body).status_code == 422  # duplicate
    r = c.get("/api/v1/claims", headers=AUTH)
    assert r.status_code == 200 and r.json()["count"] == 1
    r = c.get("/api/v1/claims/c1", headers=AUTH)
    assert r.status_code == 200 and r.json()["claim_id"] == "c1"
    assert c.get("/api/v1/claims/nope", headers=AUTH).status_code == 404
    status_body = {"status": "CONFIRMED", "evidence_refs": ["ledger:1"],
                   "reviewer": "bob", "coi_declaration": "none"}
    # researcher cannot change status, proposer cannot self-review
    assert c.post("/api/v1/claims/c1/status", headers=RESEARCHER,
                  json=status_body).status_code == 403
    self_review = {**status_body, "reviewer": "alice"}
    assert c.post("/api/v1/claims/c1/status", headers=REVIEWER,
                  json=self_review).status_code == 422
    r = c.post("/api/v1/claims/c1/status", headers=REVIEWER, json=status_body)
    assert r.status_code == 200 and r.json()["status"] == "CONFIRMED"
    assert r.json()["history"][-1]["reviewer"] == "bob"
    # restart durability
    c2 = TestClient(create_app(token=TOKEN, fabric_db_path=db,
                               ledger_path=str(lp)))
    r = c2.get("/api/v1/claims/c1", headers=AUTH)
    assert r.status_code == 200
    got = r.json()
    assert got["status"] == "CONFIRMED"
    assert len(got["history"]) == 1
    assert c2.post("/api/v1/claims/c1/status", headers=REVIEWER,
                   json={"status": "REJECTED", "evidence_refs": ["ledger:2"],
                         "reviewer": "carol",
                         "coi_declaration": "none"}).status_code == 200
    # report runtime includes claim count
    rep = build_report(ledger_path=lp, db_path=db)
    assert rep["runtime"]["claims"] == 1
    assert "Claims: 1" in render_markdown(rep)
