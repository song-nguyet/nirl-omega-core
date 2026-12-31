"""End-to-end research pipeline v1: workflow -> deterministic lab experiment
-> signed E1 evidence -> knowledge fabric -> scientific memory -> optional
signed bundle + audit report.

Honesty rules are enforced in the flow itself: the 22-step workflow stops
BEFORE independent_verification/human_review/publication, memory records stay
``unverified_hypothesis`` (no self-promotion), and E4 is reported NOT_RUN.
Simulation labs are labelled SIMULATION / E1; a local deterministic rerun is
not independent E3/E4 replication.
"""
from __future__ import annotations

from .bundle import export_bundle, verify_bundle, write_bundle
from .infinity import (
    WORKFLOW_STEPS,
    KnowledgeFabric,
    ResearchProject,
    ScientificMemory,
)
from .ledger import Ledger, public_key_of
from .report import build_report, write_markdown
from .reproduce import EXPERIMENTS, record_experiment

PIPELINE_STEPS = 16  # stop before independent_verification (index 16)


def run_research_pipeline(
    *,
    title: str,
    proposer: str,
    experiment: str,
    experiment_seed: int,
    ledger_path,
    signing_seed: bytes,
    db_path=None,
    bundle_path=None,
    report_path=None,
) -> dict:
    if not title or not proposer:
        raise ValueError("title and proposer are required")
    if experiment not in EXPERIMENTS:
        raise ValueError(f"unknown experiment {experiment!r}")
    public_key = public_key_of(signing_seed)  # validates seed length

    project = ResearchProject(title, proposer)
    for _ in range(PIPELINE_STEPS):
        project.advance(note=f"pipeline: {title}")

    fabric = KnowledgeFabric(db_path=db_path) if db_path else KnowledgeFabric()
    memory = ScientificMemory(db_path=db_path) if db_path else ScientificMemory()

    question_id = f"q-{project.project_id}"
    hypothesis_id = f"h-{project.project_id}"
    experiment_node = f"e-{project.project_id}"
    prov = f"pipeline:{project.project_id}; proposer:{proposer}"
    fabric.add_node(question_id, "question", title, prov)
    fabric.add_node(hypothesis_id, "hypothesis",
                    f"Working hypothesis for: {title}", prov)
    fabric.add_edge(hypothesis_id, question_id, "addresses", prov)

    ledger = Ledger(ledger_path, signing_seed=signing_seed)
    rec_result = record_experiment(experiment, experiment_seed, ledger)
    record = rec_result["record"]
    run_sha = rec_result["result_sha256"]

    fabric.add_node(
        experiment_node, "experiment_result",
        f"{experiment} seed={experiment_seed} status={record['status']} "
        f"result_sha256={run_sha}",
        f"ledger:{record['record_hash']}")
    fabric.add_edge(experiment_node, hypothesis_id, "tests",
                    "deterministic simulation lab; E1; not independent E3/E4")

    memory_id = f"mem-{project.project_id}"
    memory.add(memory_id, "unverified_hypothesis",
               f"Working hypothesis for: {title} (not independently verified)",
               proposer)

    if db_path is not None and fabric.store is not None:
        fabric.store.save_state("workflow", project.project_id, project.to_dict())

    verify = ledger.verify(expected_public_key=public_key)
    summary: dict = {
        "project_id": project.project_id,
        "title": title,
        "proposer": proposer,
        "steps_completed": project.step_index,
        "step_index": project.step_index,
        "next_step": (WORKFLOW_STEPS[project.step_index]
                      if project.step_index < len(WORKFLOW_STEPS) else None),
        "status": "AWAITING_INDEPENDENT_VERIFICATION",
        "independent_verification": "NOT_RUN",
        "e4": "NOT_RUN",
        "experiment": {
            "name": experiment, "seed": experiment_seed,
            "status": record["status"], "result_sha256": run_sha,
            "record_hash": record["record_hash"],
        },
        "ledger": {
            "path": str(ledger_path), "records": len(ledger),
            "valid": verify["valid"], "head_hash": ledger.head_hash(),
        },
        "fabric": {"nodes": len(fabric.nodes), "edges": len(fabric.edges)},
        "memory": {"record_id": memory_id,
                   "category": "unverified_hypothesis", "promoted": False},
        "bundle": None,
        "report": None,
        "report_markdown": None,
        "note": ("simulation/E1 pipeline; independent verification and "
                 "human review not auto-approved; E4 NOT_RUN"),
    }

    if bundle_path is not None:
        records = export_bundle(ledger.records(), signing_seed=signing_seed,
                                producer="nirl-omega-pipeline")
        write_bundle(bundle_path, records)
        bver = verify_bundle(records, expected_public_key=public_key)
        summary["bundle"] = {
            "path": str(bundle_path), "valid": bver["valid"],
            "records": len(records), "bundle_id": records[0]["bundle_id"],
            "head_hash": records[-1]["bundle_record_hash"],
        }

    report = build_report(ledger_path=ledger_path, db_path=db_path)
    summary["report"] = {
        "ledger_valid": report["ledger"]["verify"]["valid"],
        "records": report["ledger"]["records"],
        "reproduced": report["ledger"]["reproducibility"]["reproduced"],
        "not_reproduced": report["ledger"]["reproducibility"]["failed"],
        "runtime_present": report["runtime"]["present"],
    }
    if report_path is not None:
        write_markdown(report, report_path)
        summary["report_markdown"] = str(report_path)
    return summary
