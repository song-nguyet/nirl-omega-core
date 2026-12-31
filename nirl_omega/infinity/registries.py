"""NIRL Omega-Infinity registries: 15 layers, 60 institutes, 12 scales,
10 foundation systems, 22-repo ecosystem decision.

Status vocabulary is enforced: implemented (code exists), tested (tests
run), verified (independent evidence), proposed (not built). Nothing here
claims AGI/ASI, discoveries, or that logical institutes are real
institutions.
"""
from __future__ import annotations

STATUSES = ("implemented", "tested", "verified", "proposed")

_L = [
    ("reality_interface", "Reality Interface", "Collect observations via federation connectors and instruments adapters.", "tested"),
    ("data_intelligence", "Universal Data Intelligence", "Dataset provenance, licensing, integrity, leakage checks.", "tested"),
    ("ontology", "Universal Ontology", "Entity/concept types and ontology mapping.", "implemented"),
    ("knowledge_graph", "Knowledge Graph Omega", "Provenance graph with competing theories and contradictions.", "tested"),
    ("causal_intelligence", "Causal Intelligence", "Causal estimation only under explicit research designs.", "implemented"),
    ("hypothesis_discovery", "Hypothesis Discovery Engine", "Generate/classify hypotheses with falsification criteria.", "tested"),
    ("mathematical_intelligence", "Mathematical Intelligence Engine", "Symbolic/numerical verification; proof adapters.", "tested"),
    ("simulation_universe", "Simulation Universe", "Labelled simulations with analytic baselines.", "tested"),
    ("experiment_intelligence", "Experiment Intelligence", "Experiment design, planning, secure execution.", "tested"),
    ("multi_agent", "Multi-Agent Intelligence", "Permissioned agents, router, human approval gates.", "tested"),
    ("evidence_ledger", "Evidence Ledger Omega", "Append-only hash-chained signed evidence.", "tested"),
    ("verification_network", "Independent Verification Network", "External reviewers, blind review, disputes.", "implemented"),
    ("scientific_memory", "Scientific Memory", "Versioned memory; no silent promotion to verified.", "implemented"),
    ("civilization_intelligence", "Civilization Intelligence", "Long-horizon observatory coordination.", "proposed"),
    ("governance_safety", "Governance and Safety Center", "RBAC, risk policies, ethics and dual-use gates.", "tested"),
]
LAYERS = [
    {
        "layer_id": f"L{i+1:02d}-{slug}", "name": name, "responsibilities": resp,
        "module_boundary": f"nirl_omega.infinity / nirl_omega ({slug})",
        "public_interface": "Python API + /api/v1/infinity/* (read) where exposed",
        "data_schema": "dataclass/dict records validated in-module",
        "tests": "tests/test_infinity.py" if status != "proposed" else "none (proposed)",
        "security_requirements": "least privilege, credential isolation, audit log",
        "documentation": "docs/OMEGA-INFINITY.md", "version": "3.0.0",
        "acceptance_criteria": "unit+integration tests pass; status honest",
        "status": status,
    }
    for i, (slug, name, resp, status) in enumerate(_L)
]

_DIVISIONS = {
    "A_physics_cosmology": ["Quantum Physics", "Particle Physics", "Field Theory", "Condensed Matter Physics",
                            "Energy Physics", "Gravitation", "Spacetime Research", "Astronomy",
                            "Astrophysics", "Cosmology"],
    "B_mathematics": ["Algebra", "Mathematical Analysis", "Geometry", "Topology", "Number Theory",
                      "Probability", "Statistics", "Mathematical Logic", "Information Theory",
                      "Computational Science"],
    "C_life_sciences": ["Molecular Biology", "Genetics", "Cellular Biology", "Neuroscience", "Ecology",
                        "Evolutionary Biology", "Synthetic Biology", "Computational Biology",
                        "Microbiology", "Origin of Life Research"],
    "D_ai_technology": ["Artificial Intelligence", "AGI Research", "Multi-Agent Systems", "Robotics",
                        "Semiconductor Research", "Quantum Computing", "Photonic Computing",
                        "Advanced Materials", "Energy Technology", "Intelligent Systems Engineering"],
    "E_earth_environment": ["Geology", "Oceanography", "Climate Science", "Atmospheric Science",
                            "Geophysics", "Natural Disaster Research", "Natural Resources",
                            "Agricultural Science", "Ecosystem Science", "Planetary Science"],
    "F_society_interdisciplinary": ["Economics", "Sociology", "Linguistics", "History", "Cognitive Science",
                                    "Policy Science", "Complex Systems", "Global Risk Research",
                                    "Human-Computer Interaction", "Technology Ethics"],
}
# Capability honesty: only domains with runnable code/federation on this VM.
_TESTED = {"Artificial Intelligence", "AGI Research", "Multi-Agent Systems", "Quantum Computing",
           "Computational Science", "Statistics", "Probability", "Information Theory",
           "Mathematical Logic", "Algebra", "Number Theory", "Cosmology", "Astrophysics",
           "Climate Science", "Genetics", "Molecular Biology", "Cognitive Science"}
INSTITUTES_60 = []
_n = 0
for _div, _names in _DIVISIONS.items():
    for _name in _names:
        _n += 1
        INSTITUTES_60.append({
            "institute_id": f"INST-{_n:02d}", "name": _name, "division": _div,
            "kind": "logical research module (not a real institution)",
            "status": "tested" if _name in _TESTED else "proposed",
            "falsification_requirement": "every claim needs falsifiable conditions",
            "evidence_levels": ["E0", "E1", "E2", "E3", "E4"],
        })

SCALES = [
    ("planck_quantum", 1e-35), ("subatomic", 1e-15), ("atomic", 1e-10), ("molecular", 1e-9),
    ("biological", 1e-6), ("human_cognitive", 1.0), ("technological", 1e3), ("planetary", 1e7),
    ("stellar", 1e11), ("galactic", 1e21), ("cosmic", 1e26), ("universal_theory", None),
]
SCALE_RECORDS = [{"scale_id": s, "order": i + 1, "typical_length_m": v,
                  "note": "cross-scale links are hypotheses, not proof of physical relation"}
                 for i, (s, v) in enumerate(SCALES)]


def cross_scale_link(a: str, b: str, evidence: str = "") -> dict:
    ids = {s for s, _ in SCALES}
    if a not in ids or b not in ids:
        raise ValueError("unknown scale")
    return {"from": a, "to": b, "relation": "hypothesized",
            "physical_relation_proven": bool(evidence), "evidence": evidence or None,
            "warning": "mathematical connection does not prove physical relationship"}


FOUNDATIONS = [
    ("world_model", "NIRL World Model (v0 diagonal Gaussian tracker)", "tested"),
    ("knowledge_fabric", "NIRL Knowledge Fabric", "implemented"),
    ("scientific_os", "NIRL Scientific Operating System", "implemented"),
    ("agent_civilization", "NIRL Agent Civilization", "implemented"),
    ("simulation_universe", "NIRL Simulation Universe", "tested"),
    ("experiment_cloud", "NIRL Experiment Cloud", "implemented"),
    ("evidence_constitution", "NIRL Evidence Constitution", "implemented"),
    ("independent_science_network", "NIRL Independent Science Network", "implemented"),
    ("scientific_memory", "NIRL Scientific Memory", "implemented"),
    ("civilization_observatory", "NIRL Civilization Observatory (v0 descriptive)", "tested"),
]
FOUNDATION_SYSTEMS = [{"system_id": s, "name": n, "status": st} for s, n, st in FOUNDATIONS]

# Section 15: 22-repo ecosystem -> decision: modular monorepo, no empty repos.
ECOSYSTEM_REPOS = [
    "nirl-omega-core", "nirl-world-model", "nirl-universal-knowledge", "nirl-scientific-os",
    "nirl-multi-agent", "nirl-discovery-engine", "nirl-mathematical-engine", "nirl-causal-intelligence",
    "nirl-simulation-universe", "nirl-experiment-cloud", "nirl-evidence-constitution",
    "nirl-independent-science", "nirl-scientific-memory", "nirl-domain-institutes",
    "nirl-planetary-observatory", "nirl-cosmic-research", "nirl-security-center", "nirl-governance",
    "nirl-dashboard", "nirl-android", "nirl-desktop", "nirl-research-lab",
]
ECOSYSTEM_DECISION = {
    "decision": "modular monorepo in nirl-omega-core (+ existing nirl-research-lab)",
    "rationale": "spec section 15: do not create empty repositories; extract only when "
                 "boundaries/interfaces are stable",
    "existing_repos": ["nirl-omega-core", "nirl-research-lab"],
    "planned_extractions": [r for r in ECOSYSTEM_REPOS
                            if r not in ("nirl-omega-core", "nirl-research-lab")],
    "extraction_criteria": "stable public API + independent test suite + separate release cadence",
}


def validate_registries() -> dict:
    assert len(LAYERS) == 15 and all(x["status"] in STATUSES for x in LAYERS)
    assert len(INSTITUTES_60) == 60
    assert len({x["institute_id"] for x in INSTITUTES_60}) == 60
    assert len({x["division"] for x in INSTITUTES_60}) == 6
    assert len(SCALE_RECORDS) == 12 and len(FOUNDATION_SYSTEMS) == 10
    assert len(ECOSYSTEM_REPOS) == 22
    return {"layers": 15, "institutes": 60, "divisions": 6, "scales": 12,
            "foundations": 10, "ecosystem_repos_listed": 22,
            "institutes_tested": sum(1 for x in INSTITUTES_60 if x["status"] == "tested"),
            "institutes_proposed": sum(1 for x in INSTITUTES_60 if x["status"] == "proposed")}
