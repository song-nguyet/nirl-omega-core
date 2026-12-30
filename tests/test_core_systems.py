"""Core systems tests: orchestrator, planner, gateway, registry, review,
policy. Real execution only through the gateway allowlist on local_cpu;
absent backends must answer NOT_RUN, never fabricated output."""
import os
import sys
import time

import pytest

from nirl_omega.gateway import ExecutionGateway, WorkloadRequest
from nirl_omega.orchestrator import ResearchOrchestrator, ResearchRequest, classify_domain
from nirl_omega.planner import ExperimentPlan
from nirl_omega.policy import PolicyEngine
from nirl_omega.registry import ENTITY_TYPES, ResearchRegistry
from nirl_omega.review import ReviewManager

COI = "No conflicts of interest to declare."


def valid_plan(**overrides):
    plan = ExperimentPlan(
        objective="Measure effect X",
        hypothesis="X increases Y",
        methodology="Randomised A/B with preregistered endpoint",
        independent_variables=["treatment"],
        dependent_variables=["outcome_y"],
        controls=["placebo arm", "blinding"],
        baselines=["null model", "strongest published method"],
        dataset="open dataset v1 (license MIT)",
        metrics=["mean difference with 95% CI"],
        statistical_methods=["Welch t-test", "bootstrap CI"],
        sample_size_rationale="Power 0.8 for effect 0.5 at alpha 0.05",
        failure_criteria=["CI includes zero", "baseline not beaten"],
        safety_constraints=["no human subjects", "compute cap 1h"],
        falsification_condition="Effect absent or reversed in replication",
    )
    for key, value in overrides.items():
        setattr(plan, key, value)
    return plan


# -- planner ---------------------------------------------------------------
def test_plan_valid():
    assert valid_plan().validate() == []
    assert valid_plan().is_valid


def test_plan_missing_baseline_and_falsification_invalid():
    errors = valid_plan(baselines=[], falsification_condition="").validate()
    assert any("baselines" in e for e in errors)
    assert any("falsification" in e for e in errors)
    assert not valid_plan(baselines=[]).is_valid


def test_plan_empty_reports_everything_and_overlap_rejected():
    assert len(ExperimentPlan().validate()) >= 10
    errors = valid_plan(dependent_variables=["treatment"]).validate()
    assert any("both independent and dependent" in e for e in errors)


# -- policy ------------------------------------------------------------------
def test_policy_allow_deny_needs_human():
    engine = PolicyEngine()
    assert engine.evaluate({"title": "Benchmark sorting algorithms"}).decision == "allow"
    denied = engine.evaluate({"title": "x", "bioweapon": True})
    assert denied.decision == "deny" and denied.reasons
    assert engine.evaluate({"title": "gain-of-function study"}).decision == "deny"
    human = engine.evaluate({"title": "x", "high_impact": True, "dual_use": True})
    assert human.decision == "needs_human" and len(human.reasons) == 2
    # Recorded approvals satisfy their own gate only.
    assert engine.evaluate({"human_subjects": True,
                            "ethics_approval": "IRB-1"}).decision == "allow"
    assert engine.evaluate({"personal_data": True}).decision == "needs_human"
    assert engine.evaluate({"personal_data": True,
                            "privacy_review": "PR-1"}).decision == "allow"


# -- registry ------------------------------------------------------------------
def test_registry_stable_ids_search_and_audit():
    reg = ResearchRegistry()
    a = reg.register("hypothesis", "Dark energy is constant",
                     metadata={"domain": "cosmology"}, actor="alice")
    assert a["entity_id"].startswith("hypo-")
    with pytest.raises(ValueError):
        reg.register("hypothesis", "Dark energy is constant")  # same stable id
    with pytest.raises(ValueError):
        reg.register("spaceship", "Nope")
    reg.register("dataset", "CMB map", metadata={"domain": "cosmology"})
    assert len(reg.search("cosmology")) == 2
    assert len(reg.search("cmb", entity_type="dataset")) == 1
    assert reg.search("nonexistent-term") == []
    reg.update_status(a["entity_id"], "under_review", actor="bob")
    history = reg.audit_history(a["entity_id"])
    assert [h["action"] for h in history] == ["register", "update_status"]
    history[0]["action"] = "tampered"  # copies: audit is append-only
    assert reg.audit_history(a["entity_id"])[0]["action"] == "register"
    assert reg.summary()["total"] == 2


def test_registry_seeds_all_institutes_and_entity_types():
    reg = ResearchRegistry()
    seeded = reg.register_institutes()
    assert len(seeded) == 31
    assert reg.get("quantum-physics")["entity_type"] == "institute"
    assert reg.register_institutes() == []  # idempotent seeding
    for entity_type in ENTITY_TYPES:
        reg.register(entity_type, f"sample {entity_type}")
    assert reg.summary()["by_type"]["release"] == 1


# -- review --------------------------------------------------------------------
def _case_with_all_evidence(manager):
    case = manager.create_case("claim-1", "Effect X is real", author="alice",
                               author_affiliation="Lab A", agents=["agent-1"])
    for kind in ("claim_statement", "falsification_condition", "unit_test",
                 "baseline_record", "dataset_record", "analysis_record",
                 "independent_replication_record", "unaffiliated_review_record"):
        manager.add_evidence(case.case_id, kind, f"ref:{kind}", submitted_by="alice")
    return case


def test_review_levels_sequential_and_evidence_gated():
    manager = ReviewManager()
    case = manager.create_case("c1", "Claim", author="alice")
    with pytest.raises(ValueError):
        manager.approve(case.case_id, "E1", "bob", coi_declaration=COI)  # skip E0
    with pytest.raises(ValueError):
        manager.approve(case.case_id, "E0", "bob", coi_declaration=COI)  # no evidence
    manager.add_evidence(case.case_id, "claim_statement", "doc:1")
    manager.add_evidence(case.case_id, "falsification_condition", "doc:2")
    with pytest.raises(ValueError):
        manager.approve(case.case_id, "E0", "bob", coi_declaration="")  # COI mandatory
    manager.approve(case.case_id, "E0", "bob", coi_declaration=COI)
    assert manager.get_case(case.case_id).current_level == "E0"
    with pytest.raises(ValueError):
        manager.add_evidence(case.case_id, "vibes", "ref")


def test_unit_test_is_not_e4():
    manager = ReviewManager()
    case = manager.create_case("c2", "Claim", author="alice")
    for kind in ("claim_statement", "falsification_condition", "unit_test",
                 "baseline_record"):
        manager.add_evidence(case.case_id, kind, f"ref:{kind}")
    manager.approve(case.case_id, "E0", "bob", coi_declaration=COI)
    manager.approve(case.case_id, "E1", "bob", coi_declaration=COI)
    with pytest.raises(ValueError, match="insufficient evidence"):
        manager.approve(case.case_id, "E2", "bob", coi_declaration=COI)


def test_e4_self_approval_and_affiliation_rejected():
    manager = ReviewManager()
    case = _case_with_all_evidence(manager)
    for level in ("E0", "E1", "E2", "E3"):
        manager.approve(case.case_id, level, "bob", coi_declaration=COI)
    with pytest.raises(ValueError, match="author cannot"):
        manager.approve(case.case_id, "E4", "alice", coi_declaration=COI)
    with pytest.raises(ValueError, match="agent"):
        manager.approve(case.case_id, "E4", "agent-1", coi_declaration=COI)
    with pytest.raises(ValueError, match="unaffiliated"):
        manager.approve(case.case_id, "E4", "carol", affiliated=True,
                        coi_declaration=COI)
    with pytest.raises(ValueError, match="affiliation matches"):
        manager.approve(case.case_id, "E4", "carol",
                        reviewer_affiliation="Lab A", coi_declaration=COI)
    manager.approve(case.case_id, "E4", "carol",
                    reviewer_affiliation="External Institute",
                    coi_declaration=COI)
    assert manager.get_case(case.case_id).current_level == "E4"


# -- gateway -------------------------------------------------------------------
def _script(tmp_path, name, body):
    path = tmp_path / name
    path.write_text(body)
    return str(path)


def test_gateway_dry_run_default_does_not_execute(tmp_path):
    marker = tmp_path / "ran.txt"
    script = _script(tmp_path, "touch.py",
                     f"open({str(marker)!r}, 'w').write('ran')\n")
    gateway = ExecutionGateway()
    result = gateway.execute(WorkloadRequest(argv=[sys.executable, script]))
    assert result.status == "DRY_RUN" and not result.executed
    assert not marker.exists()
    assert result.provenance["network_allowed"] is False
    assert "NOT a complete sandbox" in result.provenance["isolation"]


def test_gateway_local_cpu_real_execution(tmp_path):
    script = _script(tmp_path, "hello.py", "print('hello-gateway')\n")
    result = ExecutionGateway().execute(WorkloadRequest(
        argv=[sys.executable, script], dry_run=False, purpose="smoke",
        trust_level="trusted"))
    assert result.status == "COMPLETED" and result.executed
    assert result.exit_code == 0 and "hello-gateway" in result.stdout
    assert result.provenance["workload_id"].startswith("wl-")
    assert result.provenance["purpose"] == "smoke"


def test_gateway_rejects_shell_injection_and_string_commands():
    gateway = ExecutionGateway()
    with pytest.raises(ValueError):
        gateway.execute(WorkloadRequest(argv="echo hi; rm -rf /"))  # type: ignore[arg-type]
    for argv in ([sys.executable, "-c", "print(1); print(2)"],
                 [sys.executable, "x.py", "a && b"],
                 [sys.executable, "$(whoami)"],
                 ["/bin/sh", "-c", "echo hi"],
                 ["/bin/echo", "hi"]):  # not on allowlist
        with pytest.raises(ValueError):
            gateway.execute(WorkloadRequest(argv=argv, dry_run=False))


def test_gateway_strips_credentials_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_API_KEY", "super-secret-value")
    monkeypatch.setenv("SOME_TOKEN", "another-secret")
    script = _script(tmp_path, "env.py",
                     "import os\nprint(sorted(os.environ))\n")
    result = ExecutionGateway().execute(WorkloadRequest(
        argv=[sys.executable, script], dry_run=False, trust_level="trusted",
        env={"EXTRA_SECRET": "nope", "PATH": os.environ.get("PATH", "")}))
    assert result.status == "COMPLETED"
    assert "MY_API_KEY" not in result.stdout
    assert "SOME_TOKEN" not in result.stdout
    assert "EXTRA_SECRET" not in result.stdout
    assert "super-secret-value" not in str(result.provenance)
    assert "MY_API_KEY" in result.provenance["env_keys_stripped"]


def test_gateway_timeout_and_cancellation(tmp_path):
    script = _script(tmp_path, "sleep.py", "import time\ntime.sleep(30)\n")
    gateway = ExecutionGateway()
    started = time.monotonic()
    result = gateway.execute(WorkloadRequest(
        argv=[sys.executable, script], dry_run=False, timeout_seconds=0.5,
        trust_level="trusted"))
    assert result.status == "TIMEOUT" and time.monotonic() - started < 10

    handle = gateway.start(WorkloadRequest(
        argv=[sys.executable, script], dry_run=False, timeout_seconds=30,
        trust_level="trusted"))
    handle.cancel()
    assert handle.wait().status == "CANCELLED"


def test_gateway_unavailable_backends_not_run():
    gateway = ExecutionGateway()
    for backend in ("gpu", "cloud", "hpc", "quantum_simulator"):
        result = gateway.execute(WorkloadRequest(
            argv=[sys.executable, "-c", "print(1)"], backend=backend,
            dry_run=False))
        assert result.status == "NOT_RUN" and not result.executed
        assert result.stdout == "" and result.exit_code is None
    with pytest.raises(ValueError):
        gateway.execute(WorkloadRequest(argv=[sys.executable], backend="magic"))


# -- orchestrator ----------------------------------------------------------------
def test_classify_domain_picks_institute():
    assert classify_domain("Qubit error correction for quantum computing")[0] \
        == "quantum-computing"
    assert classify_domain("Entanglement and Bell inequality test")[0] \
        == "quantum-physics"
    assert classify_domain("Climate warming trend in the atmosphere")[0] \
        == "climate-science"
    assert classify_domain("Something entirely unspecified")[0] \
        == "fundamental-science"


def test_orchestrator_happy_path_stops_at_needs_review():
    orch = ResearchOrchestrator()
    wf = orch.submit(ResearchRequest(
        title="Machine learning model evaluation with held-out data",
        requester="alice", plan=valid_plan()))
    assert wf.institute_id == "artificial-intelligence"
    assert wf.status == "pending"
    assert "execution_agent" in wf.agents
    assert "independent_reviewer" in wf.agents
    orch.run(wf.workflow_id, executor=lambda step, w: True)
    # Never auto-accepts: review is a separate, unaffiliated act.
    assert wf.status == "needs_review"
    with pytest.raises(ValueError):
        orch.approve_acceptance(wf.workflow_id, "alice", coi_declaration=COI)
    with pytest.raises(ValueError):
        orch.approve_acceptance(wf.workflow_id, "execution_agent",
                                coi_declaration=COI)
    with pytest.raises(ValueError):
        orch.approve_acceptance(wf.workflow_id, "carol", affiliated=True,
                                coi_declaration=COI)
    with pytest.raises(ValueError):
        orch.approve_acceptance(wf.workflow_id, "carol", coi_declaration="")
    orch.approve_acceptance(wf.workflow_id, "carol", coi_declaration=COI)
    assert wf.status == "completed" and wf.acceptance["reviewer"] == "carol"


def test_orchestrator_retry_limit_and_failure():
    orch = ResearchOrchestrator(max_retries=2)
    wf = orch.submit(ResearchRequest(title="Robot control stability",
                                     requester="alice"))
    calls = {"execution": 0}

    def flaky(step, workflow):
        if step.name == "execution":
            calls["execution"] += 1
            return calls["execution"] >= 2  # fail once, then succeed
        return True

    orch.run(wf.workflow_id, executor=flaky)
    assert wf.status == "needs_review"
    assert wf.step("execution").attempts == 2

    wf2 = orch.submit(ResearchRequest(title="Robot control stability 2",
                                      requester="alice"))
    orch.run(wf2.workflow_id, executor=lambda step, w: step.name != "execution")
    assert wf2.status == "failed"
    assert wf2.step("execution").attempts == 3  # 1 try + 2 retries, then stop


def test_orchestrator_invalid_plan_and_no_executor_fail_honestly():
    orch = ResearchOrchestrator()
    wf = orch.submit(ResearchRequest(title="Gene inheritance study",
                                     requester="alice",
                                     plan=valid_plan(baselines=[])))
    orch.run(wf.workflow_id, executor=lambda step, w: True)
    assert wf.status == "failed"
    assert "baselines" in wf.step("experiment_planning").detail

    wf2 = orch.submit(ResearchRequest(title="Gene inheritance study 2",
                                      requester="alice", plan=valid_plan()))
    orch.run(wf2.workflow_id)  # no executor: execution must not be fabricated
    assert wf2.status == "failed"
    assert "does not fabricate" in wf2.step("execution").detail


def test_orchestrator_policy_gates():
    orch = ResearchOrchestrator()
    denied = orch.submit(ResearchRequest(title="Bioweapon design",
                                         requester="mallory"))
    assert denied.status == "failed"

    gated = orch.submit(ResearchRequest(
        title="High impact climate intervention", requester="alice",
        metadata={"high_impact": True}))
    assert gated.status == "needs_review"
    with pytest.raises(ValueError):
        orch.run(gated.workflow_id, executor=lambda s, w: True)
    with pytest.raises(ValueError):
        orch.approve_policy_gate(gated.workflow_id, "alice",
                                 coi_declaration=COI)  # requester cannot self-clear
    orch.approve_policy_gate(gated.workflow_id, "human-approver",
                             coi_declaration=COI)
    assert gated.status == "pending"
    orch.run(gated.workflow_id, executor=lambda s, w: True)
    assert gated.status == "needs_review"

    with pytest.raises(KeyError):
        orch.submit(ResearchRequest(title="x", domain_hint="no-such-institute"))
