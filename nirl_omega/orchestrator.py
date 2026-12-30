"""Research Orchestrator: request -> classified, staffed, tracked workflow.

The orchestrator coordinates; it does not do science and it never accepts
its own work. A workflow runs intake -> policy -> planning -> execution ->
analysis, then stops at ``needs_review``. Only an unaffiliated reviewer who
is not the requester, with a COI declaration, can move it to ``completed``
(scientific acceptance). Policy-denied requests fail at intake; high-impact
requests wait in ``needs_review`` for a human before anything runs.
"""
from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .institutes import get_institute
from .planner import ExperimentPlan
from .policy import DENY, NEEDS_HUMAN, PolicyDecision, PolicyEngine

STATES = ("pending", "running", "failed", "completed", "needs_review")

_TRANSITIONS = {
    "pending": {"running", "failed", "needs_review"},
    "running": {"failed", "needs_review"},
    "needs_review": {"pending", "running", "completed", "failed"},
    "failed": set(),
    "completed": set(),
}

# Keyword -> institute plugin. Longer/more specific phrases score the same
# as short ones, so ordering matters only as a tie-break: specific domains
# (quantum computing) are listed before their parents (quantum physics).
DOMAIN_KEYWORDS: dict[str, tuple[str, ...]] = {
    "quantum-computing": ("quantum computing", "qubit", "quantum circuit",
                          "error correction"),
    "quantum-physics": ("quantum", "entanglement", "bell inequality", "chsh"),
    "particle-physics": ("particle", "collider", "cross-section", "cern",
                         "higgs"),
    "relativity": ("relativity", "spacetime", "geodesic", "gravitational wave",
                   "general relativity"),
    "cosmology": ("cosmology", "dark energy", "dark matter", "cmb",
                  "expansion of the universe", "friedmann"),
    "astrophysics": ("astrophysics", "galaxy", "galaxies", "star formation",
                     "supernova", "black hole"),
    "planetary-science": ("planet", "planetary", "exoplanet", "asteroid",
                          "lunar", "mars mission"),
    "mathematics": ("mathematics", "theorem", "proof", "conjecture",
                    "topology", "algebra"),
    "atomic-science": ("atomic", "spectra", "spectral", "atom"),
    "chemistry": ("chemistry", "chemical reaction", "kinetics", "catalyst",
                  "molecule reaction"),
    "materials-science": ("materials", "crystal", "phase transition",
                          "superconductor", "alloy"),
    "photonics": ("photonics", "laser", "optics", "waveguide", "interference"),
    "energy-systems": ("energy storage", "battery", "power grid",
                       "solar cell", "efficiency audit"),
    "molecular-biology": ("protein", "molecular biology", "pathway",
                          "enzyme", "sequence alignment"),
    "genetics": ("genetics", "gene", "genome", "dna variant", "inheritance"),
    "neuroscience": ("neuroscience", "neuron", "neural circuit", "brain"),
    "biotechnology": ("biotechnology", "assay", "bioprocess", "biosafety"),
    "evolutionary-science": ("evolution", "natural selection", "phylogen",
                             "speciation"),
    "neuralese-research": ("neuralese",),
    "agi-research": ("agi", "artificial general intelligence",
                     "general capability"),
    "artificial-intelligence": ("artificial intelligence", "machine learning",
                                "neural network", "deep learning", "llm",
                                "model evaluation"),
    "cognitive-science": ("cognitive", "cognition", "behavioural experiment",
                          "behavioral experiment", "perception"),
    "robotics": ("robot", "robotics", "actuator", "embodied"),
    "distributed-computing": ("distributed", "consensus", "replication",
                              "fault tolerance", "byzantine"),
    "semiconductor-engineering": ("semiconductor", "transistor", "chip fabrication",
                                  "wafer"),
    "high-performance-computing": ("high performance computing", "hpc",
                                   "supercomputer", "gpu cluster", "roofline"),
    "computer-science": ("algorithm", "software", "programming language",
                         "compiler", "data structure"),
    "geophysics": ("geophysics", "seismic", "earthquake", "geodesy"),
    "climate-science": ("climate", "atmosphere", "greenhouse", "warming"),
    "oceanography": ("ocean", "oceanography", "marine circulation"),
    "fundamental-science": ("measurement theory", "physical constant",
                            "fundamental"),
}

# (step name, agent role). Review and acceptance are deliberately staffed
# by roles that did not do the work.
WORKFLOW_STEPS = (
    ("intake", "orchestrator"),
    ("policy_check", "policy_reviewer"),
    ("experiment_planning", "experiment_planner"),
    ("execution", "execution_agent"),
    ("analysis", "analysis_agent"),
    ("independent_review", "independent_reviewer"),
    ("scientific_acceptance", "scientific_acceptance_board"),
)
_PRE_REVIEW_STEPS = tuple(s for s, _ in WORKFLOW_STEPS
                          if s not in ("independent_review",
                                       "scientific_acceptance"))


def classify_domain(text: str) -> tuple[str, list[str]]:
    """Pick an institute by keyword score; falls back to fundamental-science."""
    lowered = f" {str(text or '').lower()} "
    best_id: str = "fundamental-science"
    best_matches: list[str] = []
    for institute_id, keywords in DOMAIN_KEYWORDS.items():
        matches = [k for k in keywords if k in lowered]
        if len(matches) > len(best_matches):
            best_id, best_matches = institute_id, matches
    return best_id, best_matches


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


@dataclass
class ResearchRequest:
    title: str
    description: str = ""
    requester: str = ""
    domain_hint: str | None = None  # explicit institute id overrides keywords
    plan: ExperimentPlan | None = None
    metadata: dict = field(default_factory=dict)  # policy flags etc.


@dataclass
class WorkflowStep:
    name: str
    role: str
    status: str = "pending"  # pending | running | completed | failed
    attempts: int = 0
    detail: str = ""

    def to_dict(self) -> dict:
        return {"name": self.name, "role": self.role, "status": self.status,
                "attempts": self.attempts, "detail": self.detail}


@dataclass
class Workflow:
    workflow_id: str
    request: ResearchRequest
    institute_id: str
    matched_keywords: list[str]
    steps: list[WorkflowStep]
    status: str = "pending"
    policy: PolicyDecision | None = None
    history: list[dict] = field(default_factory=list)
    acceptance: dict | None = None
    max_retries: int = 2

    @property
    def agents(self) -> list[str]:
        return sorted({s.role for s in self.steps})

    def step(self, name: str) -> WorkflowStep:
        for s in self.steps:
            if s.name == name:
                return s
        raise KeyError(name)

    def to_dict(self) -> dict:
        return {"workflow_id": self.workflow_id, "title": self.request.title,
                "requester": self.request.requester,
                "institute_id": self.institute_id,
                "matched_keywords": list(self.matched_keywords),
                "status": self.status,
                "steps": [s.to_dict() for s in self.steps],
                "agents": self.agents,
                "policy": self.policy.to_dict() if self.policy else None,
                "acceptance": self.acceptance,
                "history": list(self.history)}


class ResearchOrchestrator:
    def __init__(self, policy_engine: PolicyEngine | None = None,
                 max_retries: int = 2):
        self.policy_engine = policy_engine or PolicyEngine()
        self.max_retries = max_retries
        self.workflows: dict[str, Workflow] = {}

    # -- intake ------------------------------------------------------------
    def submit(self, request: ResearchRequest) -> Workflow:
        if not str(request.title or "").strip():
            raise ValueError("request title is required")
        if request.domain_hint:
            institute = get_institute(request.domain_hint)  # KeyError if bogus
            institute_id, matched = institute["id"], ["<domain_hint>"]
        else:
            institute_id, matched = classify_domain(
                f"{request.title} {request.description}")
            institute = get_institute(institute_id)

        workflow_id = "wf-" + hashlib.sha256(
            f"{request.title}|{request.requester}|{time.time_ns()}".encode()
        ).hexdigest()[:12]
        workflow = Workflow(
            workflow_id=workflow_id, request=request,
            institute_id=institute_id, matched_keywords=matched,
            steps=[WorkflowStep(name, role) for name, role in WORKFLOW_STEPS],
            max_retries=self.max_retries)
        self._log(workflow, "submitted",
                  f"institute={institute_id} capability="
                  f"{institute['execution_capability']}")

        policy_input = {"title": request.title,
                        "description": request.description,
                        **request.metadata}
        if request.plan is not None:
            policy_input.setdefault("falsification_condition",
                                    request.plan.falsification_condition)
        workflow.policy = self.policy_engine.evaluate(policy_input)
        workflow.step("intake").status = "completed"
        workflow.step("policy_check").attempts = 1
        if workflow.policy.decision == DENY:
            workflow.step("policy_check").status = "failed"
            workflow.step("policy_check").detail = "; ".join(workflow.policy.reasons)
            self._transition(workflow, "failed", "policy denied the request")
        elif workflow.policy.decision == NEEDS_HUMAN:
            workflow.step("policy_check").status = "completed"
            workflow.step("policy_check").detail = \
                "human approval required: " + "; ".join(workflow.policy.reasons)
            self._transition(workflow, "needs_review",
                             "policy requires human approval before execution")
        else:
            workflow.step("policy_check").status = "completed"
        self.workflows[workflow_id] = workflow
        return workflow

    def get_workflow(self, workflow_id: str) -> Workflow:
        try:
            return self.workflows[workflow_id]
        except KeyError:
            raise KeyError(f"unknown workflow {workflow_id}") from None

    def list_workflows(self, status: str | None = None) -> list[Workflow]:
        return [w for w in self.workflows.values()
                if status is None or w.status == status]

    # -- state machine -------------------------------------------------------
    def _log(self, workflow: Workflow, event: str, detail: str) -> None:
        workflow.history.append({"event": event, "detail": detail, "at": _now()})

    def _transition(self, workflow: Workflow, new_status: str, detail: str) -> None:
        if new_status not in _TRANSITIONS[workflow.status]:
            raise ValueError(f"invalid transition {workflow.status} -> {new_status}")
        workflow.status = new_status
        self._log(workflow, f"status:{new_status}", detail)

    def approve_policy_gate(self, workflow_id: str, approver: str,
                            coi_declaration: str = "") -> Workflow:
        """A named human clears a needs_human policy gate; back to pending."""
        workflow = self.get_workflow(workflow_id)
        if workflow.status != "needs_review" or workflow.policy is None \
                or workflow.policy.decision != NEEDS_HUMAN:
            raise ValueError("workflow is not waiting on a policy gate")
        if not approver or approver == workflow.request.requester:
            raise ValueError("policy gate must be approved by a human other "
                             "than the requester")
        if not str(coi_declaration or "").strip():
            raise ValueError("COI declaration is mandatory")
        self._log(workflow, "policy_gate_approved", f"approver={approver}")
        workflow.policy = PolicyDecision(
            "allow", [f"human approval by {approver}"], [])
        self._transition(workflow, "pending", "policy gate cleared")
        return workflow

    # -- execution -----------------------------------------------------------
    def run(self, workflow_id: str,
            executor: Callable[[WorkflowStep, Workflow], bool] | None = None
            ) -> Workflow:
        """Run pre-review steps with bounded retries, then stop for review.

        ``executor(step, workflow)`` returns True/False or raises. Without an
        executor, planning is checked against the attached plan and the
        execution step fails honestly: the orchestrator does not fabricate
        an execution it did not perform. Success never auto-accepts: the
        workflow ends in ``needs_review``.
        """
        workflow = self.get_workflow(workflow_id)
        if workflow.status == "pending":
            self._transition(workflow, "running", "workflow started")
        elif workflow.status != "running":
            raise ValueError(f"cannot run workflow in state {workflow.status}")

        for name in _PRE_REVIEW_STEPS:
            step = workflow.step(name)
            if step.status == "completed":
                continue
            if not self._run_step(workflow, step, executor):
                self._transition(workflow, "failed",
                                 f"step {name} failed after {step.attempts} attempts")
                return workflow
        self._transition(workflow, "needs_review",
                         "pre-review steps done; independent review required "
                         "before scientific acceptance")
        return workflow

    def _run_step(self, workflow: Workflow, step: WorkflowStep,
                  executor) -> bool:
        step.status = "running"
        last_error = ""
        for _ in range(workflow.max_retries + 1):
            step.attempts += 1
            try:
                ok, detail = self._attempt(workflow, step, executor)
            except Exception as exc:  # executor failure is a step failure  # noqa: BLE001 - deliberate boundary, failure recorded not hidden
                ok, detail = False, f"{type(exc).__name__}: {exc}"
            if ok:
                step.status, step.detail = "completed", detail
                self._log(workflow, f"step:{step.name}",
                          f"completed on attempt {step.attempts}")
                return True
            last_error = detail
        step.status, step.detail = "failed", last_error
        return False

    def _attempt(self, workflow: Workflow, step: WorkflowStep,
                 executor) -> tuple[bool, str]:
        if step.name == "experiment_planning" and workflow.request.plan is not None:
            errors = workflow.request.plan.validate()
            if errors:
                return False, "invalid experiment plan: " + "; ".join(errors)
            return True, "experiment plan validated"
        if executor is not None:
            return bool(executor(step, workflow)), "executor reported result"
        if step.name == "execution":
            return False, ("no executor supplied; orchestrator does not "
                           "fabricate execution")
        return True, "coordination step completed by orchestrator"

    # -- acceptance ------------------------------------------------------------
    def approve_acceptance(self, workflow_id: str, reviewer: str,
                           affiliated: bool = False,
                           coi_declaration: str = "") -> Workflow:
        """Scientific acceptance: unaffiliated, non-requester, COI declared.

        The orchestrator and its agents can never call this on their own
        behalf to self-accept.
        """
        workflow = self.get_workflow(workflow_id)
        if workflow.status != "needs_review":
            raise ValueError("acceptance requires needs_review state, "
                             f"got {workflow.status}")
        if workflow.policy and workflow.policy.decision == NEEDS_HUMAN:
            raise ValueError("policy gate still pending; approve it first")
        if not reviewer or reviewer == workflow.request.requester:
            raise ValueError("requester cannot accept their own work")
        if reviewer in workflow.agents or reviewer == "orchestrator":
            raise ValueError("workflow agents/orchestrator cannot self-accept")
        if affiliated:
            raise ValueError("acceptance reviewer must be unaffiliated")
        if not str(coi_declaration or "").strip():
            raise ValueError("COI declaration is mandatory")
        workflow.step("independent_review").status = "completed"
        workflow.step("independent_review").detail = f"reviewer={reviewer}"
        workflow.step("scientific_acceptance").status = "completed"
        workflow.acceptance = {"reviewer": reviewer, "affiliated": affiliated,
                               "coi_declaration": coi_declaration,
                               "accepted_at": _now()}
        self._transition(workflow, "completed",
                         f"scientific acceptance by {reviewer}")
        return workflow

    def reject_acceptance(self, workflow_id: str, reviewer: str,
                          reason: str) -> Workflow:
        workflow = self.get_workflow(workflow_id)
        if workflow.status != "needs_review":
            raise ValueError("rejection requires needs_review state")
        workflow.step("independent_review").status = "completed"
        workflow.step("independent_review").detail = f"rejected by {reviewer}: {reason}"
        self._transition(workflow, "failed", f"rejected at review: {reason}")
        return workflow
