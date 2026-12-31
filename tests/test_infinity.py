"""Omega-Infinity tests: registries, 20 engines, workflow, fabric, memory,
network, governance, router, cloud. Synthetic inputs labelled as such."""
import numpy as np
import pytest

from nirl_omega.infinity import (
    ENGINE_META,
    ENGINES,
    INSTITUTES_60,
    LAYERS,
    WORKFLOW_STEPS,
    ExperimentCloud,
    IndependentScienceNetwork,
    KnowledgeFabric,
    ModelRouter,
    ResearchProject,
    ScientificMemory,
    cross_scale_link,
    governance_gate,
    validate_evidence_constitution,
    validate_registries,
)
from nirl_omega.infinity import engines as E


def test_registries():
    v = validate_registries()
    assert v["layers"] == 15 and v["institutes"] == 60 and v["scales"] == 12
    assert all(x["status"] in ("implemented", "tested", "verified", "proposed") for x in LAYERS)
    assert all("not a real institution" in x["kind"] for x in INSTITUTES_60)


def test_cross_scale_not_proof():
    link = cross_scale_link("atomic", "cosmic")
    assert link["physical_relation_proven"] is False


def test_twenty_six_engines_registered():
    assert len(ENGINES) == 26 and len(ENGINE_META) == 26


def test_engines_measured():
    rng = np.random.default_rng(0)
    assert E.discovery(np.array([0.0, 0.1, 5.0, 5.1]))["largest_gap"] > 4.0
    t = np.sin(2 * np.pi * np.arange(200) / 20)
    # Exact mathematical value is 0.9 (180/200 overlapping terms);
    # strict >0.9 is a float-boundary flake (core#8). Use tolerance.
    assert E.pattern_recognition(t, 20)["autocorr_at_period"] == pytest.approx(0.9, abs=1e-9)
    assert E.causal_ate(rng.normal(1, 1, 100), rng.normal(0, 1, 100))["status"] == "REFUSED"
    ate = E.causal_ate(rng.normal(1, 1, 500), rng.normal(0, 1, 500), design="randomized")
    assert abs(ate["ate"] - 1.0) < 0.3
    assert E.contradiction([{"subject": "a", "predicate": "p", "value": 1},
                            {"subject": "a", "predicate": "p", "value": 2}])["count"] == 1
    assert E.falsification(1.0, 2.0, 0.1)["verdict"] == "FALSIFIED"
    assert E.math_proof("(x+1)**2 - x**2 - 2*x - 1")["is_zero"] is True
    assert E.simulation(2000)["lyapunov_estimate"] > 0  # chaotic logistic map
    assert E.experiment_design(0.5, 1.0)["n_per_group"] == 63
    assert E.uncertainty(rng.normal(0, 1, 1000))["ci95"][0] < 0
    assert abs(E.meta_research(np.array([0.5, 0.6]), np.array([0.1, 0.1]))
               ["pooled_effect"] - 0.55) < 1e-9
    assert E.cross_domain(np.arange(10.0), np.arange(10.0))["causation_claimed"] is False
    assert E.knowledge_compression("abc" * 100)["ratio"] < 0.2
    assert E.memory_evolution([{"id": "a", "status": "verified", "age_days": 9999}]
                              )["records"][0]["retention_weight"] == 1.0
    assert E.model_selection({"m1": {"params": 2, "loglik": -50},
                              "m2": {"params": 10, "loglik": -49}})["selected"] == "m1"
    assert E.agent_negotiation([{"agent": "a", "score": 1, "high_impact": True}]
                               )["requires_human_approval"] is True
    assert E.resource_optimization([{"id": "a", "cost": 5, "value": 10},
                                    {"id": "b", "cost": 5, "value": 1}], 5)["chosen"] == ["a"]
    assert E.reproduction({"x": 1.0}, {"x": 1.0})["verdict"] == "REPRODUCED"
    assert E.anomaly(np.array([0.0] * 50 + [100.0]))["count"] == 1
    assert E.open_discovery({"a": np.arange(20.0), "b": np.arange(20.0) * 2}
                            )["candidate_hypotheses"]
    assert E.self_audit({"institutes": 60, "layers": 15})["consistent"] is True


def test_workflow_22_steps_immutable():
    p = ResearchProject("test", "alice")
    assert len(WORKFLOW_STEPS) == 22
    for _ in range(22):
        p.advance(note="reviewer:bob")
    assert p.verify_history() and len(p.versions) == 23
    with pytest.raises(ValueError):
        p.advance()


def test_evidence_constitution():
    assert validate_evidence_constitution({})["valid"] is False


def test_knowledge_fabric():
    kf = KnowledgeFabric()
    kf.add_node("n1", "claim", "quantum entanglement correlation", "paper:x")
    kf.add_node("n2", "claim", "climate ocean temperature", "dataset:y")
    assert kf.search("quantum entanglement")[0]["node_id"] == "n1"
    with pytest.raises(ValueError):
        kf.add_edge("n1", "n2", "causes", "correlation only")


def test_scientific_memory_no_silent_promotion():
    m = ScientificMemory()
    m.add("r1", "unverified_hypothesis", "X causes Y", "alice")
    assert m.promote_to_verified("r1", "", "bob", "alice")["status"] == "REFUSED"
    assert m.promote_to_verified("r1", "ev:1", "alice", "alice")["status"] == "REFUSED"
    assert m.promote_to_verified("r1", "ev:1", "bob", "alice")["status"] == "PROMOTED"


def test_science_network():
    net = IndependentScienceNetwork()
    with pytest.raises(ValueError):
        net.register_reviewer("bob", "org", "")
    net.register_reviewer("bob", "org", "no conflicts")
    assert net.blind_review("alice", "c1", "PASS", "alice")["status"] == "REFUSED"
    assert net.blind_review("bob", "c1", "PASS", "alice")["status"] == "RECORDED"


def test_governance_router_cloud():
    assert governance_gate("biological")["status"] == "BLOCKED"
    assert governance_gate("biological", human_approved=True)["status"] == "ALLOWED_WITH_APPROVAL"
    r = ModelRouter()
    assert r.route("openai", "m", 1000, 1.0, "research", high_impact=True)["status"] == "BLOCKED"
    assert "ROUTED" in r.route("local", "qwen", 1000, 0.0, "research")["status"]
    cloud = ExperimentCloud()
    assert cloud.submit("x", ["python3", "-c", "a;b"])["status"] == "REFUSED"
    assert cloud.submit("x", ["python3", "sim.py"])["status"] == "DRY_RUN"
