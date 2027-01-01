"""Independent review: evidence levels E0-E4, earned in order.

Levels (cumulative; each level needs its own evidence, not just effort):

- E0  claim stated with an explicit falsification condition
- E1  internal test/simulation record against a baseline
      (a unit test can support E1, never E4 by itself)
- E2  dataset/observation record plus an analysis record
- E3  independent replication record
- E4  unaffiliated external review

E4 is the scientific-acceptance level: the author and any agent that worked
on the claim cannot approve it, the reviewer must be unaffiliated, and a
conflict-of-interest (COI) declaration is mandatory for every approval.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field

LEVELS = ("E0", "E1", "E2", "E3", "E4")

# Each level: list of requirement groups; a group is satisfied by any one
# of its evidence kinds. Requirements are cumulative across levels.
EVIDENCE_REQUIREMENTS: dict[str, list[set[str]]] = {
    "E0": [{"claim_statement"}, {"falsification_condition"}],
    "E1": [{"unit_test", "test_record", "simulation_record"}, {"baseline_record"}],
    "E2": [{"dataset_record", "observation_record"}, {"analysis_record"}],
    "E3": [{"independent_replication_record"}],
    "E4": [{"unaffiliated_review_record"}],
}

KNOWN_EVIDENCE_KINDS = set().union(
    *(group for groups in EVIDENCE_REQUIREMENTS.values() for group in groups))


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


@dataclass
class ReviewCase:
    case_id: str
    claim_id: str
    title: str
    author: str
    author_affiliation: str = ""
    agents: list[str] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    approvals: list[dict] = field(default_factory=list)
    current_level: str | None = None  # None = not yet E0

    def evidence_kinds(self) -> set[str]:
        return {e["kind"] for e in self.evidence}

    def missing_for(self, level: str) -> list[str]:
        """Requirement groups (for ``level`` and below) not yet evidenced."""
        kinds = self.evidence_kinds()
        missing = []
        for lvl in LEVELS[: LEVELS.index(level) + 1]:
            for group in EVIDENCE_REQUIREMENTS[lvl]:
                if not (group & kinds):
                    missing.append(f"{lvl}: one of {sorted(group)}")
        return missing

    def to_dict(self) -> dict:
        return {"case_id": self.case_id, "claim_id": self.claim_id,
                "title": self.title, "author": self.author,
                "author_affiliation": self.author_affiliation,
                "agents": list(self.agents), "evidence": list(self.evidence),
                "approvals": list(self.approvals),
                "current_level": self.current_level}

    @classmethod
    def from_dict(cls, data: dict) -> ReviewCase:
        return cls(
            case_id=data["case_id"], claim_id=data["claim_id"],
            title=data["title"], author=data["author"],
            author_affiliation=data.get("author_affiliation", ""),
            agents=list(data.get("agents") or []),
            evidence=[dict(e) for e in data.get("evidence") or []],
            approvals=[dict(a) for a in data.get("approvals") or []],
            current_level=data.get("current_level"))


class ReviewManager:
    """Tracks review cases and enforces the E0-E4 gates."""

    def __init__(self) -> None:
        self.cases: dict[str, ReviewCase] = {}

    def create_case(self, claim_id: str, title: str, author: str,
                    author_affiliation: str = "",
                    agents: list[str] | None = None) -> ReviewCase:
        if not claim_id or not author:
            raise ValueError("claim_id and author are required")
        case_id = "rev-" + hashlib.sha256(
            f"{claim_id}|{author}".encode()).hexdigest()[:12]
        if case_id in self.cases:
            raise ValueError(f"duplicate review case {case_id}")
        case = ReviewCase(case_id, claim_id, title, author,
                          author_affiliation, list(agents or []))
        self.cases[case_id] = case
        return case

    def get_case(self, case_id: str) -> ReviewCase:
        try:
            return self.cases[case_id]
        except KeyError:
            raise KeyError(f"unknown review case {case_id}") from None

    def add_evidence(self, case_id: str, kind: str, reference: str,
                     submitted_by: str = "") -> dict:
        case = self.get_case(case_id)
        if kind not in KNOWN_EVIDENCE_KINDS:
            raise ValueError(f"unknown evidence kind {kind!r}; "
                             f"known: {sorted(KNOWN_EVIDENCE_KINDS)}")
        if not str(reference or "").strip():
            raise ValueError("evidence reference is required")
        record = {"kind": kind, "reference": reference,
                  "submitted_by": submitted_by, "recorded_at": _now()}
        case.evidence.append(record)
        return record

    def approve(self, case_id: str, level: str, reviewer: str,
                reviewer_affiliation: str = "", affiliated: bool = False,
                coi_declaration: str = "") -> dict:
        """Approve ``level`` for a case, enforcing order, evidence and COI.

        Raises ValueError with the reason when any gate fails; a failed
        approval changes nothing.
        """
        case = self.get_case(case_id)
        if level not in LEVELS:
            raise ValueError(f"unknown evidence level {level!r}")
        if not reviewer:
            raise ValueError("reviewer is required")
        if not str(coi_declaration or "").strip():
            raise ValueError("COI declaration is mandatory for approval")

        # Levels are earned in order: E(n) only after E(n-1).
        expected_index = 0 if case.current_level is None \
            else LEVELS.index(case.current_level) + 1
        if LEVELS.index(level) != expected_index:
            raise ValueError(
                f"levels are sequential: current={case.current_level}, "
                f"next approvable is "
                f"{LEVELS[expected_index] if expected_index < len(LEVELS) else 'none'}, "
                f"not {level}")

        missing = case.missing_for(level)
        if missing:
            raise ValueError(f"insufficient evidence for {level}; missing: "
                             + "; ".join(missing))

        if level == "E4":
            # Scientific acceptance: never self-approved, never by an
            # agent that worked on the claim, never by an affiliate.
            if reviewer == case.author:
                raise ValueError("author cannot approve their own claim at E4")
            if reviewer in case.agents:
                raise ValueError("an agent that worked on the claim cannot approve E4")
            if affiliated:
                raise ValueError("E4 reviewer must be unaffiliated")
            if reviewer_affiliation and case.author_affiliation and \
                    reviewer_affiliation.strip().lower() == \
                    case.author_affiliation.strip().lower():
                raise ValueError("E4 reviewer affiliation matches the author's: "
                                 "not unaffiliated")

        record = {"level": level, "reviewer": reviewer,
                  "reviewer_affiliation": reviewer_affiliation,
                  "affiliated": affiliated,
                  "coi_declaration": coi_declaration, "approved_at": _now()}
        case.approvals.append(record)
        case.current_level = level
        return record
