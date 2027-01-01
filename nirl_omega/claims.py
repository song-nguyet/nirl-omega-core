"""Claim registry: track scientific claim verdicts with provenance and
evidence-gated transitions.

Rules enforced in code: a claim starts NOT_RUN; changing status requires at
least one evidence reference, an independent reviewer (the proposer cannot
review their own claim), and a COI declaration. Every change is appended to
the claim's history (nothing silently overwritten). Status vocabulary:
CONFIRMED / REJECTED / INCONCLUSIVE / NOT_RUN.
"""
from __future__ import annotations

import copy
import time
from collections import Counter

STATUSES = ("CONFIRMED", "REJECTED", "INCONCLUSIVE", "NOT_RUN")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class ClaimRegistry:
    def __init__(self):
        self.claims: dict[str, dict] = {}

    def register(self, claim_id: str, statement: str, source_repo: str = "",
                 commit_sha: str = "", provenance: str = "",
                 proposer: str = "") -> dict:
        if not claim_id or not isinstance(claim_id, str):
            raise ValueError("claim_id required")
        if not statement or not isinstance(statement, str):
            raise ValueError("statement required")
        if not provenance or not isinstance(provenance, str):
            raise ValueError("provenance required")
        if claim_id in self.claims:
            raise ValueError(f"duplicate claim {claim_id!r}")
        claim = {
            "claim_id": claim_id, "statement": statement,
            "source_repo": source_repo, "commit_sha": commit_sha,
            "provenance": provenance, "proposer": proposer,
            "status": "NOT_RUN", "history": [], "updated_at": _now(),
        }
        self.claims[claim_id] = claim
        return copy.deepcopy(claim)

    def set_status(self, claim_id: str, status: str, evidence_refs,
                   reviewer: str, coi_declaration: str = "") -> dict:
        if claim_id not in self.claims:
            raise KeyError(f"unknown claim {claim_id!r}")
        claim = self.claims[claim_id]
        if status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        if (not isinstance(evidence_refs, (list, tuple)) or not evidence_refs
                or any(not isinstance(r, str) or not r.strip()
                       for r in evidence_refs)):
            raise ValueError("at least one non-empty evidence reference required")
        if not reviewer or not isinstance(reviewer, str):
            raise ValueError("reviewer required")
        if claim.get("proposer") and reviewer == claim["proposer"]:
            raise ValueError("proposer cannot review their own claim")
        if not coi_declaration or not str(coi_declaration).strip():
            raise ValueError("COI declaration required")
        entry = {
            "from": claim["status"], "to": status,
            "evidence_refs": [str(r) for r in evidence_refs],
            "reviewer": reviewer, "coi_declaration": coi_declaration,
            "recorded_at": _now(),
        }
        claim["history"].append(entry)
        claim["status"] = status
        claim["updated_at"] = _now()
        return copy.deepcopy(claim)

    def get(self, claim_id: str) -> dict:
        if claim_id not in self.claims:
            raise KeyError(f"unknown claim {claim_id!r}")
        return copy.deepcopy(self.claims[claim_id])

    def list_claims(self) -> list[dict]:
        return [copy.deepcopy(self.claims[k]) for k in sorted(self.claims)]

    def summary(self) -> dict:
        return {"total": len(self.claims),
                "by_status": dict(Counter(
                    c["status"] for c in self.claims.values()))}

    def to_state(self) -> dict:
        return {"claims": {k: copy.deepcopy(v)
                           for k, v in self.claims.items()}}

    @classmethod
    def from_state(cls, data: dict) -> ClaimRegistry:
        obj = cls()
        claims = data.get("claims", {}) if isinstance(data, dict) else {}
        if not isinstance(claims, dict):
            raise TypeError("stored claims state invalid")
        for cid, claim in claims.items():
            if not isinstance(claim, dict) or not claim.get("provenance"):
                raise ValueError("stored claim invalid")
            if claim.get("status") not in STATUSES:
                raise ValueError("stored claim status invalid")
            obj.claims[cid] = copy.deepcopy(claim)
        return obj
