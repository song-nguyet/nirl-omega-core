"""NIRL Omega: multi-agent research system (deterministic, no LLM pretence).

Ten explicit roles with permissions, tool allowlists, budget/token limits,
timeouts, retry policies, identity, activity logs, human approval gates and
conflict-of-interest (COI) tracking.

Hard rule enforced in code: an agent can NEVER approve its own result as the
Independent Reviewer. `approve()` raises SelfApprovalError when the reviewer
identity equals the author identity, and also when the reviewer has a recorded
COI with the author/task. Review must come from a different agent holding the
'independent_reviewer' role (or a human gate).

The Coordinator runs a simple real workflow over DETERMINISTIC STUB tasks.
Stubs are labelled `kind="stub"` in every log/result: they simulate the shape
of research work for pipeline testing and are NOT LLM output, NOT evidence.
"""
from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass, field


# ---------------------------------------------------------------- errors
class AgentError(Exception):
    pass


class PermissionDenied(AgentError):
    pass


class SelfApprovalError(AgentError):
    """Raised when an agent tries to approve its own work (or COI review)."""


class BudgetExceeded(AgentError):
    pass


class ApprovalGateError(AgentError):
    pass


# ---------------------------------------------------------------- policies
@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    backoff_s: float = 0.0          # deterministic in tests; real runs may raise
    retryable: tuple = ("transient", "timeout")


@dataclass(frozen=True)
class Budget:
    max_tokens: int = 50_000
    max_cost_usd: float = 1.00
    max_tasks: int = 20


@dataclass(frozen=True)
class RoleSpec:
    role_id: str
    title: str
    permissions: frozenset          # e.g. {"read_evidence", "write_draft"}
    tool_allowlist: frozenset       # tools this role may invoke, nothing else
    budget: Budget
    timeout_s: float
    retry: RetryPolicy
    requires_human_gate: bool = False   # outputs need human approval to publish


def _role(rid, title, perms, tools, tokens, cost, timeout, gate=False):
    return RoleSpec(rid, title, frozenset(perms), frozenset(tools),
                    Budget(tokens, cost), timeout, RetryPolicy(), gate)


ROLES: dict[str, RoleSpec] = {r.role_id: r for r in [
    _role("research_coordinator", "Research Coordinator",
          {"plan", "assign_task", "read_evidence", "read_logs"},
          {"task_queue", "activity_log"}, 20_000, 0.50, 60),
    _role("literature_researcher", "Literature Researcher",
          {"read_evidence", "query_sources", "write_draft"},
          {"federation_query", "knowledge_graph_read"}, 80_000, 2.00, 300),
    _role("data_analyst", "Data Analyst",
          {"read_evidence", "run_analysis", "write_draft"},
          {"python_sandbox", "knowledge_graph_read"}, 60_000, 1.50, 300),
    _role("hypothesis_generator", "Hypothesis Generator",
          {"read_evidence", "write_draft"},
          {"knowledge_graph_read", "knowledge_graph_write_draft"}, 60_000, 1.50, 180),
    _role("experiment_designer", "Experiment Designer",
          {"read_evidence", "write_draft", "propose_experiment"},
          {"knowledge_graph_read", "experiment_registry_draft"}, 60_000, 1.50, 180, gate=True),
    _role("scientific_programmer", "Scientific Programmer",
          {"read_evidence", "write_code_draft", "run_tests"},
          {"python_sandbox", "test_runner"}, 100_000, 3.00, 600),
    _role("mathematical_verifier", "Mathematical Verifier",
          {"read_evidence", "verify_proof", "write_verdict"},
          {"python_sandbox", "proof_checker"}, 60_000, 1.50, 300),
    _role("security_auditor", "Security Auditor",
          {"read_evidence", "audit_code", "write_verdict"},
          {"static_analysis", "secret_scan"}, 60_000, 1.50, 300),
    _role("evidence_auditor", "Evidence Auditor",
          {"read_evidence", "audit_evidence", "write_verdict"},
          {"ledger_read", "federation_query"}, 60_000, 1.50, 300),
    _role("independent_reviewer", "Independent Reviewer",
          {"read_evidence", "approve_result", "reject_result"},
          {"ledger_read", "activity_log"}, 40_000, 1.00, 300),
]}

assert len(ROLES) == 10


def role_summary(spec: RoleSpec) -> dict:
    """Serializable role definition (no runtime claims)."""
    return {
        "role_id": spec.role_id, "title": spec.title,
        "permissions": sorted(spec.permissions),
        "tool_allowlist": sorted(spec.tool_allowlist),
        "budget": {"max_tokens": spec.budget.max_tokens,
                   "max_cost_usd": spec.budget.max_cost_usd,
                   "max_tasks": spec.budget.max_tasks},
        "timeout_s": spec.timeout_s,
        "retry": {"max_attempts": spec.retry.max_attempts,
                  "backoff_s": spec.retry.backoff_s,
                  "retryable": list(spec.retry.retryable)},
        "requires_human_gate": spec.requires_human_gate,
    }


def list_roles() -> list[dict]:
    return [role_summary(ROLES[k]) for k in sorted(ROLES)]


def get_role(role_id: str) -> dict:
    if role_id not in ROLES:
        raise KeyError(f"unknown agent role {role_id!r}")
    return role_summary(ROLES[role_id])


# ---------------------------------------------------------------- agent
@dataclass
class ActivityLog:
    entries: list = field(default_factory=list)

    def record(self, agent_id: str, action: str, detail: str = "", **kw):
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "agent_id": agent_id, "action": action, "detail": detail, **kw}
        self.entries.append(entry)
        return entry


@dataclass
class Agent:
    role_id: str
    name: str
    agent_id: str = field(default_factory=lambda: f"agent-{uuid.uuid4().hex[:12]}")
    tokens_used: int = 0
    cost_used_usd: float = 0.0
    tasks_done: int = 0
    conflicts: set = field(default_factory=set)   # agent_ids / task_ids with COI
    log: ActivityLog = field(default_factory=ActivityLog)

    @property
    def role(self) -> RoleSpec:
        return ROLES[self.role_id]

    def __post_init__(self):
        if self.role_id not in ROLES:
            raise AgentError(f"unknown role: {self.role_id}")
        self.log.record(self.agent_id, "identity_created",
                        f"{self.name} as {self.role.title}")

    # -- permission / tool enforcement ------------------------------------
    def require(self, permission: str):
        if permission not in self.role.permissions:
            self.log.record(self.agent_id, "permission_denied", permission)
            raise PermissionDenied(
                f"{self.role.title} lacks permission {permission!r}")

    def use_tool(self, tool: str):
        if tool not in self.role.tool_allowlist:
            self.log.record(self.agent_id, "tool_denied", tool)
            raise PermissionDenied(
                f"{self.role.title} may not use tool {tool!r} "
                f"(allowlist: {sorted(self.role.tool_allowlist)})")
        self.log.record(self.agent_id, "tool_used", tool)
        return tool

    # -- budget enforcement -------------------------------------------------
    def charge(self, tokens: int, cost_usd: float = 0.0):
        b = self.role.budget
        if self.tokens_used + tokens > b.max_tokens:
            self.log.record(self.agent_id, "budget_exceeded",
                            f"tokens {self.tokens_used}+{tokens} > {b.max_tokens}")
            raise BudgetExceeded(
                f"token budget exceeded for {self.name}: "
                f"{self.tokens_used}+{tokens} > {b.max_tokens}")
        if self.cost_used_usd + cost_usd > b.max_cost_usd:
            raise BudgetExceeded(
                f"cost budget exceeded for {self.name}: "
                f"${self.cost_used_usd:.4f}+${cost_usd:.4f} > ${b.max_cost_usd}")
        if self.tasks_done + 1 > b.max_tasks:
            raise BudgetExceeded(f"task budget exceeded for {self.name}")
        self.tokens_used += tokens
        self.cost_used_usd += cost_usd
        self.tasks_done += 1

    def declare_conflict(self, other_id: str, reason: str = ""):
        self.conflicts.add(other_id)
        self.log.record(self.agent_id, "coi_declared", f"{other_id}: {reason}")


# ---------------------------------------------------------------- results
@dataclass
class TaskResult:
    task_id: str
    author_id: str
    author_role: str
    kind: str                      # "stub" | "real"
    summary: str
    payload: dict = field(default_factory=dict)
    status: str = "PENDING_REVIEW"  # PENDING_REVIEW|APPROVED|REJECTED
    reviewer_id: str | None = None
    human_approved: bool = False

    @property
    def digest(self) -> str:
        return hashlib.sha256(
            f"{self.task_id}|{self.author_id}|{self.summary}".encode()).hexdigest()


def approve(result: TaskResult, reviewer: Agent, log: ActivityLog | None = None):
    """Independent review. Self-approval and COI review are impossible here."""
    reviewer.require("approve_result")
    if reviewer.agent_id == result.author_id:
        raise SelfApprovalError(
            "an agent cannot approve its own result as independent reviewer")
    if result.author_id in reviewer.conflicts or result.task_id in reviewer.conflicts:
        raise SelfApprovalError(
            "reviewer has a declared conflict of interest for this result")
    result.status = "APPROVED"
    result.reviewer_id = reviewer.agent_id
    (log or reviewer.log).record(reviewer.agent_id, "result_approved",
                                 result.task_id, digest=result.digest)
    return result


def reject(result: TaskResult, reviewer: Agent, reason: str = ""):
    reviewer.require("reject_result")
    if reviewer.agent_id == result.author_id:
        raise SelfApprovalError("an agent cannot review its own result")
    result.status = "REJECTED"
    result.reviewer_id = reviewer.agent_id
    reviewer.log.record(reviewer.agent_id, "result_rejected",
                        f"{result.task_id}: {reason}")
    return result


def human_gate(result: TaskResult, approved_by_human: bool):
    """Roles flagged requires_human_gate cannot publish without this."""
    if not approved_by_human:
        raise ApprovalGateError(
            "human approval gate not passed; result stays unpublished")
    result.human_approved = True
    return result


def publishable(result: TaskResult, author: Agent) -> bool:
    return result.status == "APPROVED" and not (
        author.role.requires_human_gate and not result.human_approved)


# ---------------------------------------------------------------- stubs
def _stub_task(agent: Agent, task_id: str, instruction: str) -> TaskResult:
    """DETERMINISTIC STUB — simulates task shape only. Not an LLM, not evidence."""
    tokens = 100 + (len(instruction) % 50)     # deterministic pseudo-usage
    agent.charge(tokens=tokens, cost_usd=0.0)  # stubs cost nothing, honestly
    digest = hashlib.sha256(instruction.encode()).hexdigest()[:16]
    result = TaskResult(
        task_id=task_id, author_id=agent.agent_id, author_role=agent.role_id,
        kind="stub",
        summary=f"[STUB deterministic, not LLM/evidence] {agent.role.title}: "
                f"{instruction} (input sha256:{digest})",
        payload={"stub": True, "input_sha256": digest, "tokens_charged": tokens})
    agent.log.record(agent.agent_id, "stub_task_done", task_id, kind="stub")
    return result


def run_with_retry(fn, policy: RetryPolicy, log: ActivityLog, agent_id: str):
    """Retry transient failures per policy; non-retryable errors propagate."""
    last = None
    for attempt in range(1, policy.max_attempts + 1):
        try:
            return fn()
        except AgentError:
            raise                       # permission/budget/self-approval: never retry
        except Exception as e:
            last = e
            kind = getattr(e, "kind", "transient")
            log.record(agent_id, "retry", f"attempt {attempt}: {e}")
            if kind not in policy.retryable or attempt == policy.max_attempts:
                raise
            if policy.backoff_s:
                time.sleep(policy.backoff_s * attempt)
    raise last  # type: ignore[misc]  # pragma: no cover


# ---------------------------------------------------------------- coordinator
class Coordinator:
    """Coordinates the 10 roles through a simple, real, stub-task workflow."""

    def __init__(self):
        self.agents: dict[str, Agent] = {
            rid: Agent(role_id=rid, name=spec.title) for rid, spec in ROLES.items()}
        self.log = ActivityLog()
        self.results: list[TaskResult] = []

    def agent(self, role_id: str) -> Agent:
        return self.agents[role_id]

    def run_workflow(self, topic: str, human_approved: bool = False) -> dict:
        """literature -> hypothesis -> experiment design -> independent review.

        Every step is a labelled deterministic stub. The reviewer is a
        different agent from every author, enforced by approve()."""
        coord = self.agent("research_coordinator")
        coord.require("assign_task")
        steps = [
            ("literature_researcher", f"survey literature on {topic}"),
            ("hypothesis_generator", f"draft hypothesis for {topic}"),
            ("experiment_designer", f"design experiment for {topic}"),
        ]
        for i, (role_id, instruction) in enumerate(steps):
            worker = self.agent(role_id)
            result = run_with_retry(
                lambda w=worker, ins=instruction, n=i:
                    _stub_task(w, f"task-{n+1}", ins),
                worker.role.retry, self.log, worker.agent_id)
            self.results.append(result)
            self.log.record(coord.agent_id, "task_assigned",
                            f"{result.task_id} -> {role_id}", kind="stub")

        reviewer = self.agent("independent_reviewer")
        for result in self.results:
            approve(result, reviewer, log=self.log)

        published = []
        for result in self.results:
            author = self.agent(result.author_role)
            if author.role.requires_human_gate and human_approved:
                human_gate(result, True)
            published.append({"task_id": result.task_id, "kind": result.kind,
                              "status": result.status,
                              "publishable": publishable(result, author),
                              "digest": result.digest})
        return {"topic": topic, "kind": "stub_workflow",
                "note": "deterministic stubs; not LLM output, not evidence",
                "results": published,
                "agents": {rid: {"agent_id": a.agent_id,
                                 "tokens_used": a.tokens_used,
                                 "tasks_done": a.tasks_done}
                           for rid, a in self.agents.items()},
                "log_entries": len(self.log.entries)}
