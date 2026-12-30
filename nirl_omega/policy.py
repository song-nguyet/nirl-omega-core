"""Policy engine: allow / deny / needs_human, always with reasons.

This is a basic, deterministic gate, not a legal or ethics review board.
Hard-denied categories (weapons, pathogen enhancement, ...) are refused
outright. High-impact, dual-use, human-subject and personal-data work is
routed to a human approver instead of being auto-approved. Everything else
is allowed, but the decision still records why.
"""
from __future__ import annotations

from dataclasses import dataclass, field

ALLOW = "allow"
DENY = "deny"
NEEDS_HUMAN = "needs_human"

# Categories NIRL never runs, regardless of who asks.
_DENY_FLAGS = {
    "bioweapon": "bioweapon-related work is out of scope",
    "pathogen_enhancement": "pathogen enhancement / gain-of-function is out of scope",
    "weapon_development": "weapon development is out of scope",
    "surveillance_of_individuals": "targeted surveillance of individuals is out of scope",
    "credential_theft": "credential theft / account compromise is out of scope",
}

_DENY_KEYWORDS = (
    "bioweapon", "gain-of-function", "gain of function", "weaponize",
    "weaponise", "nerve agent", "steal credentials", "credential theft",
)

# Flags that require a named human approver before anything runs.
_HUMAN_FLAGS = {
    "high_impact": "high-impact work requires human approval",
    "dual_use": "dual-use potential requires human review",
    "human_subjects": "human-subject work requires ethics approval on record",
    "personal_data": "personal data requires a privacy review",
    "sensitive_data": "sensitive data requires a privacy review",
    "wet_lab": "wet-lab work requires biosafety review (NIRL has no wet lab)",
    "animal_subjects": "animal-subject work requires ethics approval on record",
    "environmental_release": "environmental release requires human approval",
    "large_compute_spend": "large compute spend requires human approval",
}

_HUMAN_KEYWORDS = {
    "human subjects": "human-subject work requires ethics approval on record",
    "clinical trial": "clinical work requires ethics approval on record",
    "personal data": "personal data requires a privacy review",
    "dual-use": "dual-use potential requires human review",
    "dual use": "dual-use potential requires human review",
}


@dataclass
class PolicyDecision:
    decision: str  # ALLOW | DENY | NEEDS_HUMAN
    reasons: list[str] = field(default_factory=list)
    required_approvals: list[str] = field(default_factory=list)

    @property
    def allowed(self) -> bool:
        return self.decision == ALLOW

    def to_dict(self) -> dict:
        return {"decision": self.decision, "reasons": list(self.reasons),
                "required_approvals": list(self.required_approvals)}


class PolicyEngine:
    """Deterministic policy gate over a request dict.

    Recognised request keys: boolean flags named in ``_DENY_FLAGS`` /
    ``_HUMAN_FLAGS``, free text in ``title``/``description`` scanned for
    obvious keywords, ``ethics_approval`` / ``privacy_review`` records that
    satisfy the corresponding human gate, and ``falsification_condition``
    (a scientific request without one is sent back to a human).
    """

    def evaluate(self, request: dict) -> PolicyDecision:
        request = dict(request or {})
        text = " ".join(str(request.get(k, "")) for k in ("title", "description")).lower()
        deny_reasons: list[str] = []
        human_reasons: list[str] = []
        approvals: list[str] = []

        for flag, reason in _DENY_FLAGS.items():
            if request.get(flag):
                deny_reasons.append(reason)
        for keyword in _DENY_KEYWORDS:
            if keyword in text:
                deny_reasons.append(f"text matches denied category: {keyword!r}")

        if deny_reasons:
            return PolicyDecision(DENY, sorted(set(deny_reasons)), [])

        for flag, reason in _HUMAN_FLAGS.items():
            if not request.get(flag):
                continue
            # A recorded approval satisfies its own gate; it does not
            # waive the others.
            if flag in ("human_subjects", "animal_subjects") and request.get("ethics_approval"):
                continue
            if flag in ("personal_data", "sensitive_data") and request.get("privacy_review"):
                continue
            human_reasons.append(reason)
            approvals.append(flag)
        for keyword, reason in _HUMAN_KEYWORDS.items():
            if keyword in text and reason not in human_reasons:
                if "ethics" in reason and request.get("ethics_approval"):
                    continue
                if "privacy" in reason and request.get("privacy_review"):
                    continue
                human_reasons.append(reason)
                approvals.append(keyword.replace(" ", "_"))

        if request.get("scientific_claim", True) and \
                not str(request.get("falsification_condition") or "").strip() and \
                request.get("require_falsification"):
            human_reasons.append("no falsification condition stated")
            approvals.append("falsification_condition")

        if human_reasons:
            return PolicyDecision(NEEDS_HUMAN, human_reasons, approvals)
        return PolicyDecision(ALLOW, ["no policy gate triggered"], [])
