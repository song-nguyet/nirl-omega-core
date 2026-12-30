"""Tests for agents, llm_adapters, federation_extra, neuralese_integration.

Network is always mocked: no test depends on a live service.
"""
import hashlib
import io
import json
import urllib.error

import pytest

from nirl_omega import agents, federation_extra, llm_adapters, neuralese_integration
from nirl_omega.agents import (
    ROLES,
    Agent,
    BudgetExceeded,
    Coordinator,
    PermissionDenied,
    SelfApprovalError,
    TaskResult,
    approve,
    human_gate,
    publishable,
)


# ------------------------------------------------------------------ agents
def test_ten_roles_with_permissions_and_allowlists():
    assert len(ROLES) == 10
    for spec in ROLES.values():
        assert spec.permissions and spec.tool_allowlist
        assert spec.budget.max_tokens > 0 and spec.timeout_s > 0
        assert spec.retry.max_attempts >= 1


def test_permission_and_tool_allowlist_enforced():
    lit = Agent("literature_researcher", "Lit")
    lit.require("query_sources")
    with pytest.raises(PermissionDenied):
        lit.require("approve_result")
    lit.use_tool("federation_query")
    with pytest.raises(PermissionDenied):
        lit.use_tool("secret_scan")          # security auditor's tool


def test_self_approval_rejected_even_for_reviewer_role():
    reviewer = Agent("independent_reviewer", "Rev")
    own = TaskResult("t1", reviewer.agent_id, "independent_reviewer",
                     "stub", "my own work")
    with pytest.raises(SelfApprovalError):
        approve(own, reviewer)
    assert own.status == "PENDING_REVIEW"


def test_coi_review_rejected_and_independent_review_passes():
    author = Agent("data_analyst", "Ana")
    result = TaskResult("t2", author.agent_id, "data_analyst", "stub", "x")
    conflicted = Agent("independent_reviewer", "Con")
    conflicted.declare_conflict(author.agent_id, "co-author")
    with pytest.raises(SelfApprovalError):
        approve(result, conflicted)
    clean = Agent("independent_reviewer", "Clean")
    approve(result, clean)
    assert result.status == "APPROVED" and result.reviewer_id == clean.agent_id


def test_budget_limit_enforced():
    agent = Agent("research_coordinator", "Coord")
    agent.charge(tokens=ROLES["research_coordinator"].budget.max_tokens)
    with pytest.raises(BudgetExceeded):
        agent.charge(tokens=1)


def test_human_gate_blocks_publish():
    designer = Agent("experiment_designer", "Exp")
    reviewer = Agent("independent_reviewer", "Rev")
    result = TaskResult("t3", designer.agent_id, "experiment_designer",
                        "stub", "design")
    approve(result, reviewer)
    assert not publishable(result, designer)       # gate not passed yet
    with pytest.raises(agents.ApprovalGateError):
        human_gate(result, approved_by_human=False)
    human_gate(result, approved_by_human=True)
    assert publishable(result, designer)


def test_coordinator_stub_workflow_is_labelled_and_reviewed():
    out = Coordinator().run_workflow("test topic")
    assert out["kind"] == "stub_workflow"
    assert all(r["kind"] == "stub" and r["status"] == "APPROVED"
               for r in out["results"])
    # experiment design (task-3) needs human gate -> not publishable by default
    assert out["results"][2]["publishable"] is False
    assert Coordinator().run_workflow("t", human_approved=True)[
        "results"][2]["publishable"] is True


# ------------------------------------------------------------- llm adapters
SECRET = "sk-test-SECRET-do-not-leak-12345"


def test_not_run_when_key_missing():
    adapter = llm_adapters.LLMAdapter("openai", environ={})
    rec = adapter.complete("hello")
    assert rec["status"] == "NOT_RUN" and "OPENAI_API_KEY" in rec["reason"]
    assert rec["text"] is None


def test_key_never_in_repr_or_records():
    adapter = llm_adapters.LLMAdapter("openai",
                                      environ={"OPENAI_API_KEY": SECRET})
    assert SECRET not in repr(adapter) and SECRET not in str(adapter)
    assert llm_adapters.REDACTED in repr(adapter)


def test_key_not_leaked_on_http_error(monkeypatch):
    def boom(url, payload, headers, timeout):
        raise urllib.error.HTTPError(url, 401, "unauthorized", {}, None)
    monkeypatch.setattr(llm_adapters, "_http_json", boom)
    adapter = llm_adapters.LLMAdapter(
        "anthropic", environ={"ANTHROPIC_API_KEY": SECRET})
    rec = adapter.complete("hello")
    assert rec["status"] == "NOT_RUN"
    assert SECRET not in json.dumps(rec)
    assert SECRET not in json.dumps(adapter.usage_log)


def test_successful_call_usage_cost_and_structured_validation(monkeypatch):
    def fake(url, payload, headers, timeout):
        assert headers["Authorization"] == f"Bearer {SECRET}"
        return {"model": "gpt-4o-mini-2024-07-18",
                "choices": [{"message": {"content": '{"answer": 42}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    monkeypatch.setattr(llm_adapters, "_http_json", fake)
    adapter = llm_adapters.LLMAdapter("openai",
                                      environ={"OPENAI_API_KEY": SECRET})
    schema = {"type": "object", "required": ["answer"],
              "properties": {"answer": {"type": "integer"}}}
    rec = adapter.complete("q", schema=schema)
    assert rec["status"] == "PASS" and rec["structured"] == {"answer": 42}
    assert rec["model_version_provenance"] == "gpt-4o-mini-2024-07-18"
    assert rec["cost_usd_estimate"] is not None and rec["cost_usd_estimate"] > 0
    assert SECRET not in json.dumps(rec)


def test_invalid_structured_output_flagged(monkeypatch):
    monkeypatch.setattr(
        llm_adapters, "_http_json",
        lambda *a: {"model": "m", "usage": {},
                    "choices": [{"message": {"content": "not json"}}]})
    adapter = llm_adapters.LLMAdapter("deepseek",
                                      environ={"DEEPSEEK_API_KEY": SECRET})
    rec = adapter.complete("q", schema={"type": "object"})
    assert rec["status"] == "INVALID_OUTPUT" and rec["validation_errors"]


def test_router_not_run_lists_reasons_and_llama_cpp_allowlist():
    router = llm_adapters.Router(
        [{"provider": "openai"}, {"provider": "ollama"}, {"provider": "llama_cpp"}],
        environ={})
    rec = router.complete("hello")
    assert rec["status"] == "NOT_RUN" and len(rec["routing"]["skipped"]) == 3
    evil = llm_adapters.LLMAdapter(
        "llama_cpp", environ={"NIRL_LLAMA_CPP_BIN": "/bin/rm",
                              "NIRL_LLAMA_CPP_MODEL": "/tmp/m.gguf"})
    assert evil.availability()["status"] == "NOT_RUN"
    assert "allowlist" in evil.availability()["reason"]


def test_validate_structured_subset():
    schema = {"type": "object", "required": ["a"],
              "properties": {"a": {"type": "array",
                                   "items": {"type": "string"}}}}
    assert llm_adapters.validate_structured({"a": ["x"]}, schema) == []
    assert llm_adapters.validate_structured({"a": [1]}, schema)
    assert llm_adapters.validate_structured({}, schema)


# --------------------------------------------------------- federation_extra
class _Resp(io.BytesIO):
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): self.close()


def test_federation_extra_pass_with_checksum(monkeypatch):
    payload = json.dumps({"esearchresult": {"count": "7",
                                             "idlist": ["123"]}}).encode()
    monkeypatch.setattr("urllib.request.urlopen",
                        lambda req, timeout=None: _Resp(payload))
    rec = federation_extra.query("pubmed", "test")
    assert rec["status"] == "PASS"
    assert rec["payload_sha256"] == hashlib.sha256(payload).hexdigest()
    assert rec["sample"] == {"count": "7", "first_id": "123"}
    assert rec["license"] and rec["retrieved_at"] and rec["version"]


def test_federation_extra_429_is_not_run(monkeypatch):
    def limited(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 429, "slow down",
                                     {"Retry-After": "60"}, None)
    monkeypatch.setattr("urllib.request.urlopen", limited)
    rec = federation_extra.query("openalex", "test")
    assert rec["status"] == "NOT_RUN" and "429" in rec["reason"]
    assert rec["payload_sha256"] is None and rec["sample"] is None


def test_federation_extra_delegates_and_validates():
    # ESA / Materials Project have no keyless API / no key -> honest NOT_RUN,
    # delegated to federation.py (no duplicate implementation, no network).
    for name in ("esa", "materials-project"):
        rec = federation_extra.query(name)
        assert rec["status"] == "NOT_RUN" and rec["implemented_in"] == "federation"
    assert federation_extra.validate_connectors() == {
        "valid": True, "count": 10, "errors": []}
    with pytest.raises(KeyError):
        federation_extra.query("nope")


# ------------------------------------------------------- neuralese targets
def test_neuralese_write_refused_without_permission():
    with pytest.raises(neuralese_integration.WriteRefused):
        neuralese_integration.request_write("holoneuralese", "push")
    rec = neuralese_integration.request_write(
        "holoneuralese", "push", explicit_permission=True)
    assert rec["executed"] is False
    assert len(neuralese_integration.NEURALESE_REPOS) == 14


def test_neuralese_fetch_mocked_sha_and_claims_separation(monkeypatch):
    def fake_get(url, timeout):
        if "/commits/" in url:
            return 200, {"sha": "a" * 40}
        return 200, {"default_branch": "main", "pushed_at": "2026-12-30T00:00:00Z",
                     "size": 10, "language": "Python",
                     "license": {"spdx_id": "MIT"}, "archived": False,
                     "private": False}
    monkeypatch.setattr(neuralese_integration, "_get_json", fake_get)
    rec = neuralese_integration.fetch_target("jepa-neuralese")
    assert rec["status"] == "PASS" and rec["commit_sha"] == "a" * 40
    assert rec["snapshot_sha256"] == neuralese_integration.snapshot_hash(
        "a" * 40, rec["metadata"])
    assert rec["claims"] == []
    assert rec["verified_results"]["status"] == "NOT_RUN"
    assert rec["read_only"] is True


def test_neuralese_rate_limit_is_not_run(monkeypatch):
    def limited(url, timeout):
        raise urllib.error.HTTPError(url, 403, "rate limit", {}, None)
    monkeypatch.setattr(neuralese_integration, "_get_json", limited)
    rec = neuralese_integration.fetch_target("holoneuralese")
    assert rec["status"] == "NOT_RUN" and rec["commit_sha"] is None
    assert "rate limit" in rec["reason"]
