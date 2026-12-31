"""Omega-Infinity systems: 22-step workflow, evidence constitution,
knowledge fabric, scientific memory, independent science network,
governance risk policies, multi-agent router, simulation/experiment cloud.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from collections import Counter

import numpy as np

WORKFLOW_STEPS = [
    "question_registration", "scope_definition", "literature_dataset_retrieval",
    "source_verification", "knowledge_graph_construction", "gap_identification",
    "hypothesis_generation", "alternative_hypothesis_generation", "mathematical_model",
    "uncertainty_assessment", "experiment_design", "simulation_or_execution",
    "result_collection", "statistical_analysis", "contradiction_detection",
    "falsification_testing", "independent_verification", "reproducibility_assessment",
    "report_generation", "evidence_ledger_registration", "human_review",
    "publication_or_archival",
]


class ResearchProject:
    """22-step workflow; unique ID; immutable hash-chained version history."""

    def __init__(self, title: str, proposer: str):
        self.project_id = f"PRJ-{uuid.uuid4().hex[:12]}"
        self.title, self.proposer = title, proposer
        self.step_index = 0
        self.versions: list[dict] = []
        self._append_version("created", {"title": title})

    def _append_version(self, event: str, payload: dict) -> None:
        prev = self.versions[-1]["hash"] if self.versions else "GENESIS"
        body = json.dumps({"prev": prev, "event": event, "payload": payload,
                           "ts": time.time()}, sort_keys=True)
        self.versions.append({"event": event, "payload": payload, "prev": prev,
                              "hash": hashlib.sha256(body.encode()).hexdigest()})

    def advance(self, note: str = "") -> str:
        if self.step_index >= len(WORKFLOW_STEPS):
            raise ValueError("workflow complete")
        step = WORKFLOW_STEPS[self.step_index]
        if step == "human_review" and not note:
            raise ValueError("human review requires reviewer note/identity")
        self._append_version(step, {"note": note})
        self.step_index += 1
        return step

    def verify_history(self) -> bool:
        return all(v["prev"] == (self.versions[i - 1]["hash"] if i else "GENESIS")
                   for i, v in enumerate(self.versions))

    def to_dict(self) -> dict:
        return {"project_id": self.project_id, "title": self.title,
                "proposer": self.proposer, "step_index": self.step_index,
                "versions": [dict(v) for v in self.versions]}

    @classmethod
    def from_dict(cls, data: dict) -> ResearchProject:
        obj = cls.__new__(cls)
        obj.project_id = data["project_id"]
        obj.title = data["title"]
        obj.proposer = data["proposer"]
        obj.step_index = int(data["step_index"])
        if not 0 <= obj.step_index <= len(WORKFLOW_STEPS):
            raise ValueError("stored workflow step_index out of range")
        obj.versions = [dict(v) for v in data["versions"]]
        if not obj.verify_history():
            raise ValueError("stored workflow history hash chain invalid")
        return obj


EVIDENCE_FIELDS = [
    "research_id", "claim_id", "hypothesis", "data_source", "data_checksum", "data_version",
    "source_provenance", "code_version", "model", "model_version", "experiment_config",
    "execution_environment", "statistical_methods", "results", "limitations", "uncertainty",
    "negative_results", "independent_verification_status", "reviewer_identity", "timestamp",
]


def validate_evidence_constitution(record: dict) -> dict:
    missing = [f for f in EVIDENCE_FIELDS if record.get(f) in (None, "")]
    return {"valid": not missing, "missing": missing,
            "note": "hash chain alone is not protection against every tampering form"}


class KnowledgeFabric:
    """Graph + hashing-vector semantic search + duplicate/contradiction tracking.

    G0-4: pass ``db_path`` for durable SQLite persistence (versioning,
    history, backup/restore, conflict resolution via DurableStore);
    without it the fabric is in-memory only and loses state on restart.
    """

    def __init__(self, dim: int = 128, db_path=None):
        self.nodes: dict[str, dict] = {}
        self.edges: list[dict] = []
        self.dim = dim
        self.store = None
        if db_path is not None:
            from ..durable import DurableStore
            self.store = DurableStore(db_path)
            for n in self.store.all_nodes():
                self.nodes[n["node_id"]] = {
                    "kind": n["kind"], "text": n["text"],
                    "provenance": n["provenance"], "version": n["version"],
                    "uncertainty": n["uncertainty"]}
            self.edges = self.store.all_edges()

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim)
        for tok in re.findall(r"[a-z0-9]+", text.lower()):
            v[int(hashlib.md5(tok.encode(), usedforsecurity=False).hexdigest(), 16) % self.dim] += 1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def add_node(self, node_id: str, kind: str, text: str, provenance: str) -> dict:
        if not provenance:
            raise ValueError("provenance required")
        dup = [nid for nid, n in self.nodes.items()
               if float(self._vec(n["text"]) @ self._vec(text)) > 0.98]
        version = 1
        if self.store is not None:
            version = self.store.upsert_node(node_id, kind, text, provenance)["version"]
        self.nodes[node_id] = {"kind": kind, "text": text, "provenance": provenance,
                               "version": version, "uncertainty": "unspecified"}
        return {"node_id": node_id, "possible_duplicates": dup, "version": version}

    def add_edge(self, src: str, dst: str, relation: str, provenance: str) -> None:
        if relation == "causes" and "design" not in provenance:
            raise ValueError("causes edge requires research design in provenance")
        if self.store is not None:
            self.store.add_edge(src, dst, relation, provenance)
        self.edges.append({"src": src, "dst": dst, "relation": relation,
                           "provenance": provenance})

    def search(self, query: str, k: int = 5) -> list[dict]:
        q = self._vec(query)
        scored = sorted(((float(self._vec(n["text"]) @ q), nid)
                         for nid, n in self.nodes.items()), reverse=True)
        return [{"node_id": nid, "score": s} for s, nid in scored[:k] if s > 0]

    def contradictions(self) -> list[dict]:
        return [e for e in self.edges if e["relation"] == "contradicts"]


class ScientificMemory:
    CATEGORIES = ("verified", "unverified_hypothesis", "rejected_hypothesis",
                  "negative_result", "failed_experiment", "contradiction",
                  "open_question", "model_limitation", "reproducibility_record")

    def __init__(self, db_path=None):
        """G0-4: db_path enables durable SQLite persistence; default is
        in-memory only (state lost on restart, labelled as such)."""
        self.records: dict[str, dict] = {}
        self.store = None
        if db_path is not None:
            from ..durable import DurableStore
            self.store = DurableStore(db_path)
            for m in self.store.all_memory():
                self.records[m["record_id"]] = {
                    "category": m["category"], "text": m["text"],
                    "attribution": m["attribution"], "version": m["version"],
                    "history": self.store.history("memory_record", m["record_id"])}

    def add(self, record_id: str, category: str, text: str, attribution: str) -> None:
        if category not in self.CATEGORIES:
            raise ValueError(f"unknown category {category}")
        version = 1
        if self.store is not None:
            version = self.store.upsert_memory(
                record_id, category, text, attribution)["version"]
        self.records[record_id] = {"category": category, "text": text,
                                   "attribution": attribution, "version": version,
                                   "history": []}

    def promote_to_verified(self, record_id: str, evidence_ref: str, reviewer: str,
                            proposer: str) -> dict:
        """Never silently convert unverified -> verified."""
        if not evidence_ref or not reviewer or reviewer == proposer:
            return {"status": "REFUSED",
                    "reason": "needs evidence + independent reviewer != proposer"}
        r = self.records[record_id]
        r["history"].append({"from": r["category"], "evidence": evidence_ref,
                             "reviewer": reviewer})
        r["category"], r["version"] = "verified", r["version"] + 1
        if self.store is not None:
            stored = self.store.upsert_memory(
                record_id, "verified", r["text"], r["attribution"],
                expected_version=r["version"] - 1)
            r["version"] = stored["version"]
        return {"status": "PROMOTED", "version": r["version"]}

    def search(self, term: str) -> list[str]:
        return [rid for rid, r in self.records.items() if term.lower() in r["text"].lower()]


class IndependentScienceNetwork:
    """External reviewers, blind review, disputes, correction history."""

    def __init__(self):
        self.reviewers: dict[str, dict] = {}
        self.reviews: list[dict] = []
        self.disputes: list[dict] = []
        self.corrections: list[dict] = []

    def register_reviewer(self, reviewer_id: str, org: str, coi: str) -> None:
        if not coi:
            raise ValueError("conflict-of-interest declaration required")
        self.reviewers[reviewer_id] = {"org": org, "coi": coi}

    def blind_review(self, reviewer_id: str, claim_id: str, verdict: str,
                     author_id: str) -> dict:
        if reviewer_id == author_id:
            return {"status": "REFUSED", "reason": "author cannot independently review own work"}
        if reviewer_id not in self.reviewers:
            return {"status": "REFUSED", "reason": "unregistered reviewer"}
        rec = {"reviewer": reviewer_id, "claim_id": claim_id, "verdict": verdict,
               "blind": True, "ts": time.time()}
        self.reviews.append(rec)
        return {"status": "RECORDED", **rec}

    def dispute(self, claim_id: str, by: str, reason: str) -> dict:
        d = {"claim_id": claim_id, "by": by, "reason": reason, "status": "open"}
        self.disputes.append(d)
        return d

    def correct(self, claim_id: str, correction: str) -> dict:
        c = {"claim_id": claim_id, "correction": correction, "ts": time.time()}
        self.corrections.append(c)
        return c


RISK_POLICIES = {
    "biological": "biosafety review + human approval; wet-lab execution NOT_RUN by default",
    "chemical": "hazard review + human approval; synthesis instructions gated",
    "physical": "safety case required for high-energy/radiation work",
    "cyber": "authorized-testing scope only; no credential exfiltration paths",
    "dual_use": "dual-use risk assessment + independent review before publication",
    "human_subjects": "ethics approval required; blocked by default",
}


def governance_gate(domain_risk: str, human_approved: bool = False) -> dict:
    if domain_risk not in RISK_POLICIES:
        return {"status": "ALLOWED", "policy": "standard governance"}
    if not human_approved:
        return {"status": "BLOCKED", "policy": RISK_POLICIES[domain_risk]}
    return {"status": "ALLOWED_WITH_APPROVAL", "policy": RISK_POLICIES[domain_risk]}


AGENT_ROLES_INF = [
    "research", "mathematical", "physics", "biology", "engineering", "simulation",
    "critical", "falsification", "verification", "security", "scientific_editor",
    "human_supervisor",
]


class ModelRouter:
    """Provider-independent routing with cost/token accounting; no keys stored."""

    PROVIDERS = ("openai", "anthropic", "gemini", "deepseek", "local", "custom")

    def __init__(self):
        self.usage: Counter = Counter()
        self.cost_usd: Counter = Counter()  # float values
        self.audit: list[dict] = []

    def route(self, provider: str, model: str, tokens: int, cost_per_1k: float,
              agent: str, high_impact: bool = False, human_approved: bool = False) -> dict:
        if provider not in self.PROVIDERS:
            return {"status": "REFUSED", "reason": "unknown provider"}
        if high_impact and not human_approved:
            return {"status": "BLOCKED", "reason": "high-impact needs human approval"}
        self.usage[provider] += tokens
        self.cost_usd[provider] = self.cost_usd[provider] + tokens / 1000.0 * cost_per_1k  # type: ignore[assignment]
        rec = {"provider": provider, "model": model, "tokens": tokens, "agent": agent,
               "status": "ROUTED (adapter call itself NOT_RUN without credentials)"}
        self.audit.append(rec)
        return rec


class ExperimentCloud:
    """Job queue with secure defaults: dry-run, no arbitrary shell, quotas."""

    def __init__(self, max_jobs: int = 100):
        self.jobs: list[dict] = []
        self.max_jobs = max_jobs

    def submit(self, name: str, argv: list[str], dry_run: bool = True,
               sensitive: bool = False, human_approved: bool = False) -> dict:
        if any(tok in " ".join(argv) for tok in (";", "&&", "|", "$(", "`")):
            return {"status": "REFUSED", "reason": "shell metacharacters forbidden"}
        if sensitive and not human_approved:
            return {"status": "BLOCKED", "reason": "sensitive execution needs human approval"}
        if len(self.jobs) >= self.max_jobs:
            return {"status": "REFUSED", "reason": "quota exceeded"}
        job = {"job_id": f"JOB-{uuid.uuid4().hex[:8]}", "name": name, "argv": argv,
               "dry_run": dry_run, "status": "DRY_RUN" if dry_run else "QUEUED",
               "network": "disabled", "secrets": "isolated"}
        self.jobs.append(job)
        return job


def ontology_map(term: str) -> dict:
    mapping = {"gene": "biology/genetics", "qubit": "physics/quantum",
               "theorem": "mathematics/logic", "climate": "earth/climate"}
    return {"term": term, "mapped_to": mapping.get(term.lower(), "unmapped"),
            "note": "mapping is organizational, not evidence"}
