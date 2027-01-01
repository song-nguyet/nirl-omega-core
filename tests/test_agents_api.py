"""Agent role registry API/CLI tests: 10 defined roles, permissions, budgets,
human gates; honest status that no agent runtime exists yet."""
import json

from fastapi.testclient import TestClient

from nirl_omega.api import create_app

TOKEN = "agents-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def test_agents_api_lists_defined_roles_without_runtime_claims():
    c = TestClient(create_app(token=TOKEN))
    r = c.get("/api/v1/agents", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 10
    assert body["status"] == "ROLES_DEFINED_RUNTIME_NOT_RUN"
    assert "no agent runtime" in body["note"]
    by_id = {a["role_id"]: a for a in body["agents"]}
    assert set(by_id) == {
        "research_coordinator", "literature_researcher", "data_analyst",
        "hypothesis_generator", "experiment_designer", "scientific_programmer",
        "mathematical_verifier", "security_auditor", "evidence_auditor",
        "independent_reviewer"}
    reviewer = by_id["independent_reviewer"]
    assert "approve_result" in reviewer["permissions"]
    assert "ledger_read" in reviewer["tool_allowlist"]
    assert reviewer["requires_human_gate"] is False
    assert reviewer["budget"]["max_tokens"] == 40_000
    designer = by_id["experiment_designer"]
    assert designer["requires_human_gate"] is True
    assert designer["retry"]["max_attempts"] == 3
    # sorted for deterministic output
    assert reviewer["permissions"] == sorted(reviewer["permissions"])
    # single role
    r = c.get("/api/v1/agents/independent_reviewer", headers=AUTH)
    assert r.status_code == 200 and r.json()["title"] == "Independent Reviewer"
    assert c.get("/api/v1/agents/nope", headers=AUTH).status_code == 404
    assert c.get("/api/v1/agents").status_code == 401


def test_agents_cli(capsys):
    from nirl_omega.cli import main
    assert main(["agents"]) == 0
    body = json.loads(capsys.readouterr().out)
    assert body["count"] == 10
    assert len(body["agents"]) == 10
    assert main(["agents", "--id", "independent_reviewer"]) == 0
    one = json.loads(capsys.readouterr().out)
    assert one["role_id"] == "independent_reviewer"
    assert one["budget"]["max_cost_usd"] == 1.0
    assert main(["agents", "--id", "nope"]) == 1
