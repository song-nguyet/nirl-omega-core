"""Experiment Planner: a structured, falsifiable experiment plan.

A plan is only valid when it states, up front, what would make it fail:
a baseline to beat and an explicit falsification condition are mandatory,
along with variables, controls, metrics and safety constraints. Missing
pieces are reported by :meth:`ExperimentPlan.validate` as a list of
human-readable errors instead of being silently defaulted.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class ExperimentPlan:
    """One preregistered experiment design.

    List fields default to empty so an incomplete draft can be constructed
    and validated; ``validate()`` then names every missing piece.
    """

    objective: str = ""
    hypothesis: str = ""
    methodology: str = ""
    independent_variables: list[str] = field(default_factory=list)
    dependent_variables: list[str] = field(default_factory=list)
    controls: list[str] = field(default_factory=list)
    baselines: list[str] = field(default_factory=list)
    dataset: str = ""
    metrics: list[str] = field(default_factory=list)
    statistical_methods: list[str] = field(default_factory=list)
    sample_size_rationale: str = ""
    failure_criteria: list[str] = field(default_factory=list)
    safety_constraints: list[str] = field(default_factory=list)
    falsification_condition: str = ""

    def validate(self) -> list[str]:
        """Return a list of validation errors; empty means the plan is valid."""
        errors: list[str] = []

        for name in ("objective", "hypothesis", "methodology", "dataset",
                     "sample_size_rationale"):
            if not str(getattr(self, name) or "").strip():
                errors.append(f"missing {name}")

        # Falsification is the core gate: a plan that cannot fail is not
        # an experiment, whatever else it contains.
        if not str(self.falsification_condition or "").strip():
            errors.append("missing falsification_condition: state what result "
                          "would refute the hypothesis")

        for name in ("independent_variables", "dependent_variables", "controls",
                     "metrics", "statistical_methods", "failure_criteria",
                     "safety_constraints"):
            values = getattr(self, name) or []
            if not [v for v in values if str(v).strip()]:
                errors.append(f"missing {name}")

        # Baseline is the other core gate: no baseline, no claim of progress.
        if not [b for b in (self.baselines or []) if str(b).strip()]:
            errors.append("missing baselines: at least one baseline "
                          "(trivial/null or strongest existing) is required")

        overlap = {v.strip().lower() for v in self.independent_variables} & \
                  {v.strip().lower() for v in self.dependent_variables}
        if overlap:
            errors.append("variables cannot be both independent and dependent: "
                          + ", ".join(sorted(overlap)))

        return errors

    @property
    def is_valid(self) -> bool:
        return not self.validate()

    def to_dict(self) -> dict:
        return asdict(self)
