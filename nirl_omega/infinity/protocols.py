"""Protocol registry for the 60 logical institutes (scaffolding, honest).

Every logical institute gets a falsification-oriented protocol record with
division methodology, evidence levels, risk domain/policy, acceptance criteria,
deterministic protocol hash and an execution label. ``tested`` means a local
protocol/module exists (as recorded in the registries); ``proposed`` means the
protocol is defined but NO runnable local lab exists (NOT_RUN). This is not a
claim that a logical institute is a real institution or has capability.
"""
from __future__ import annotations

from ..ledger import canonical, sha256_hex
from .registries import INSTITUTES_60
from .systems import RISK_POLICIES

METHODOLOGY = {
    "A_physics_cosmology": [
        "analytic baseline from established theory",
        "numerical simulation with fixed seed and stated assumptions",
        "falsification against observation/public dataset",
    ],
    "B_mathematics": [
        "symbolic/numerical check with SymPy (formal proof only if Lean/Z3 present)",
        "counterexample search before any claim",
        "reproducible finite verification labelled non-proof",
    ],
    "C_life_sciences": [
        "computational analysis of licensed public data only (no wet lab)",
        "stated biological assumptions and confounders",
        "falsification via held-out data or negative controls",
    ],
    "D_ai_technology": [
        "preregistered benchmark with baseline and seeds",
        "ablation and failure-mode analysis",
        "dual-use/security review before publication",
    ],
    "E_earth_environment": [
        "public observation/federation data with provenance hash",
        "baseline model or climatology comparison",
        "falsification against independent period/region",
    ],
    "F_society_interdisciplinary": [
        "descriptive analysis of public/consented data only",
        "explicit human-subjects/ethics gate when people are involved",
        "falsification condition and limitation statement mandatory",
    ],
}

_BIOLOGICAL = {
    "Molecular Biology", "Genetics", "Cellular Biology", "Neuroscience",
    "Ecology", "Evolutionary Biology", "Synthetic Biology",
    "Computational Biology", "Microbiology", "Origin of Life Research",
}
_PHYSICAL = {
    "Quantum Physics", "Particle Physics", "Field Theory",
    "Condensed Matter Physics", "Energy Physics", "Gravitation",
    "Spacetime Research", "Quantum Computing", "Semiconductor Research",
    "Photonic Computing", "Advanced Materials", "Energy Technology",
}
_DUAL_USE = {
    "Artificial Intelligence", "AGI Research", "Multi-Agent Systems",
    "Intelligent Systems Engineering",
}
_HUMAN_SUBJECTS = {
    "Economics", "Sociology", "Linguistics", "History", "Cognitive Science",
    "Policy Science", "Human-Computer Interaction", "Technology Ethics",
}
_CYBER = {"Complex Systems", "Global Risk Research"}


def risk_domain_for(name: str, division: str) -> str:
    if name in _BIOLOGICAL or division == "C_life_sciences":
        return "biological"
    if name in _HUMAN_SUBJECTS:
        return "human_subjects"
    if name in _DUAL_USE:
        return "dual_use"
    if name in _PHYSICAL:
        return "physical"
    if name in _CYBER:
        return "cyber"
    return "standard"


def _build() -> list[dict]:
    out: list[dict] = []
    for inst in INSTITUTES_60:
        name = str(inst["name"])
        division = str(inst["division"])
        status = str(inst["status"])
        risk = risk_domain_for(name, division)
        tested = status == "tested"
        rec = {
            "institute_id": inst["institute_id"],
            "name": name,
            "division": division,
            "kind": inst["kind"],
            "status": status,
            "methodology": list(METHODOLOGY[division]),
            "falsification_requirement": (
                str(inst["falsification_requirement"]) +
                "; protocol-specific: state expected effect/range and a "
                "rejection rule before running"),
            "evidence_levels": list(inst["evidence_levels"]),
            "risk_domain": risk,
            "risk_policy": RISK_POLICIES.get(risk, "standard governance"),
            "acceptance_criteria": [
                "falsifiable condition stated before data access",
                "baseline/control recorded",
                "result appended to a signed evidence ledger",
                "limitations and negative results preserved",
                "E4 requires an unaffiliated reviewer (never self-approved)",
            ],
            "execution": {
                "local_protocol": "tested" if tested else "NOT_RUN",
                "note": ("existing tested local protocol/module available"
                         if tested else
                         "proposed logical institute; protocol scaffold only, "
                         "no runnable local lab (NOT_RUN)"),
            },
        }
        rec["protocol_hash"] = sha256_hex(canonical(rec))
        out.append(rec)
    return out


PROTOCOLS = _build()


def get_protocol(institute_id: str) -> dict:
    for p in PROTOCOLS:
        if p["institute_id"] == institute_id:
            return dict(p)
    raise KeyError(f"unknown logical institute {institute_id!r}")


def verify_protocols(records: list[dict] | None = None) -> dict:
    records = PROTOCOLS if records is None else records
    errors: list[str] = []
    divisions: set[str] = set()
    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            errors.append(f"record {i}: not an object")
            continue
        body = {k: v for k, v in rec.items() if k != "protocol_hash"}
        if sha256_hex(canonical(body)) != rec.get("protocol_hash"):
            errors.append(f"record {i}: protocol_hash mismatch (altered)")
        if not rec.get("falsification_requirement"):
            errors.append(f"record {i}: missing falsification requirement")
        if rec.get("status") not in ("implemented", "tested", "verified",
                                     "proposed"):
            errors.append(f"record {i}: invalid status")
        divisions.add(rec.get("division", ""))
    tested = sum(1 for r in records
                 if isinstance(r, dict) and r.get("status") == "tested")
    proposed = sum(1 for r in records
                   if isinstance(r, dict) and r.get("status") == "proposed")
    return {"valid": not errors, "errors": errors, "count": len(records),
            "tested": tested, "proposed": proposed,
            "divisions": len(divisions)}
