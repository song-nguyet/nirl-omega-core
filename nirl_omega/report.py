"""Integrated research report generator: real ledger verification,
reproducibility rerun audit, durable runtime snapshot, institute/registry
honesty summary and explicit limitations. Renders Markdown for humans and a
JSON dict for machines. No claims are fabricated; missing data is labelled.
"""
from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

from . import __version__
from .durable import DurableStore
from .infinity import (
    ENGINE_META,
    CivilizationObservatory,
    KalmanFilter,
    ResearchProject,
    WorldModel,
    validate_registries,
)
from .infinity.protocols import verify_protocols
from .ingestion import IngestionStore
from .institutes import validate_institutes
from .ledger import Ledger
from .reproduce import reproduce_record
from .review import ReviewCase
from .security import AuditLog


def _audit_reproducibility(records: list[dict]) -> dict:
    results = []
    for rec in records:
        raw = rec.get("raw_result")
        if not isinstance(raw, dict):
            continue
        if not all(k in raw for k in ("experiment", "seed", "result_sha256")):
            continue
        res = reproduce_record(rec)
        results.append({
            "experiment_id": rec.get("experiment_id"),
            "claim_id": rec.get("claim_id"),
            "experiment": raw.get("experiment"),
            "seed": raw.get("seed"),
            "verdict": res.get("verdict"),
            "expected_sha256": res.get("expected_sha256"),
            "actual_sha256": res.get("actual_sha256"),
            "reason": res.get("reason"),
        })
    reproduced = sum(1 for r in results if r["verdict"] == "REPRODUCED")
    failed = sum(1 for r in results if r["verdict"] == "NOT_REPRODUCED")
    not_run = len(results) - reproduced - failed
    return {"checked": len(results), "reproduced": reproduced,
            "failed": failed, "not_run": not_run, "results": results}


def _ledger_section(ledger_path) -> dict:
    path = Path(ledger_path)
    if not path.is_file():
        return {"exists": False, "path": str(path),
                "verify": {"valid": False, "errors": ["ledger file not found"]},
                "records": 0, "by_status": {}, "by_level": {},
                "reproducibility": {"checked": 0, "reproduced": 0,
                                    "failed": 0, "not_run": 0, "results": []}}
    ledger = Ledger(path)
    records = ledger.records()
    verify = ledger.verify()
    return {
        "exists": True, "path": str(path), "verify": verify,
        "records": len(records),
        "by_status": dict(Counter(r.get("status") for r in records)),
        "by_level": dict(Counter(r.get("evidence_level") for r in records)),
        "head_hash": ledger.head_hash(),
        "reproducibility": _audit_reproducibility(records),
    }


def _claims_count(store) -> int:
    rows = store.all_state("claim")
    if not rows:
        return 0
    payload = rows[-1].get("payload", {})
    claims = payload.get("claims", {}) if isinstance(payload, dict) else {}
    return len(claims) if isinstance(claims, dict) else 0


def _runtime_section(db_path) -> dict:
    if not db_path or not Path(db_path).is_file():
        return {"present": False,
                "note": "runtime database not provided or not found"}
    store = DurableStore(db_path)
    try:
        nodes = store.all_nodes()
        edges = store.all_edges()
        memory = store.all_memory()
        wf_rows = store.all_state("workflow")
        wf_valid = 0
        for row in wf_rows:
            try:
                ResearchProject.from_dict(row["payload"])
                wf_valid += 1
            except (KeyError, TypeError, ValueError):
                pass
        wm_rows = store.all_state("world_model")
        wm_valid = 0
        for row in wm_rows:
            try:
                WorldModel.from_state(row["payload"])
                wm_valid += 1
            except (KeyError, TypeError, ValueError):
                pass
        kf_rows = store.all_state("kalman")
        kf_valid = 0
        for row in kf_rows:
            try:
                KalmanFilter.from_state(row["payload"])
                kf_valid += 1
            except (KeyError, TypeError, ValueError):
                pass
        obs_rows = store.all_state("observatory")
        if obs_rows:
            try:
                obs_summary = CivilizationObservatory.from_state(
                    obs_rows[-1]["payload"]).summary()
            except (KeyError, TypeError, ValueError):
                obs_summary = {"indicators": 0, "observations": 0,
                               "error": "stored observatory invalid"}
        else:
            obs_summary = {"indicators": 0, "observations": 0}
        ing = IngestionStore(db_path=db_path)
        try:
            ing_entries = ing.list_entries()
            ing_ver = ing.verify_all()
        finally:
            if ing.store is not None:
                ing.store.close()
        review_rows = store.all_state("review_case")
        review_valid = 0
        levels: Counter = Counter()
        for row in review_rows:
            try:
                case = ReviewCase.from_dict(row["payload"])
                review_valid += 1
                levels[str(case.current_level)] += 1
            except (KeyError, TypeError, ValueError):
                pass
        return {"present": True, "db_path": str(db_path),
                "fabric_nodes": len(nodes), "fabric_edges": len(edges),
                "memory_records": len(memory),
                "workflows": len(wf_rows), "workflows_valid": wf_valid,
                "world_models": len(wm_rows),
                "world_models_valid": wm_valid,
                "kalman_filters": len(kf_rows),
                "kalman_filters_valid": kf_valid,
                "observatory": obs_summary,
                "ingestion": {"entries": len(ing_entries),
                              "valid": ing_ver["valid"],
                              "errors": ing_ver["errors"]},
                "review_cases": len(review_rows),
                "review_cases_valid": review_valid,
                "review_levels": dict(levels),
                "campaigns": len(store.all_state("campaign")),
                "claims": _claims_count(store)}
    finally:
        store.close()


def _audit_section(audit_log_path) -> dict:
    if not audit_log_path:
        return {"present": False, "note": "audit log path not provided"}
    p = Path(audit_log_path)
    if not p.is_file():
        return {"present": False, "path": str(p),
                "note": "audit log file not found"}
    try:
        log = AuditLog(path=p)
        return {"present": True, "path": str(p), "verify": log.verify_chain()}
    except ValueError as exc:
        return {"present": True, "path": str(p),
                "verify": {"valid": False, "errors": [str(exc)]}}


def build_report(ledger_path=None, db_path=None, root: str | Path = ".",
                 audit_log_path=None) -> dict:
    root = Path(root)
    if ledger_path is None:
        ledger_path = root / "evidence" / "ledger" / "ledger.jsonl"
    registries = validate_registries()
    registries = {**registries, "engines": len(ENGINE_META),
                  "engines_tested": sum(
                      1 for m in ENGINE_META.values()
                      if m.get("status") == "tested")}
    return {
        "metadata": {
            "repo": "nirl-omega-core", "installed_version": __version__,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "note": ("integrated audit report; missing/absent data labelled, "
                     "no AGI/discovery claims"),
        },
        "institutes": validate_institutes(),
        "registries": registries,
        "protocols": verify_protocols(),
        "ledger": _ledger_section(ledger_path),
        "audit": _audit_section(audit_log_path),
        "runtime": _runtime_section(db_path),
        "limitations": [
            ("E4 independent reproduction: NOT_RUN (requires an unaffiliated "
             "reviewer; cannot be self-created)"),
            "43/60 logical institutes remain proposed (honest capability gap)",
            ("World Model v0 is a diagonal-Gaussian state tracker, not a "
             "predictive world simulator"),
            ("Civilization Observatory v0 is descriptive only; not a prediction "
             "or causal claim"),
            ("Local deterministic rerun is E1 internal reproducibility, not "
             "independent E3/E4 replication"),
            ("Ledger/bundle tail truncation requires an externally anchored "
             "checkpoint"),
            ("Hardware/credential-dependent backends (GPU/HPC/cloud/quantum/"
             "Lean/Z3/Docker/Android physical device) are NOT_RUN where absent"),
        ],
    }


def render_markdown(report: dict) -> str:
    lines: list[str] = []
    meta = report["metadata"]
    lines.append("# NIRL Ω Core Research Report")
    lines.append("")
    lines.append(f"Repo: {meta['repo']} | Installed version: {meta['installed_version']} "
                 f"| Generated: {meta['generated_at']}")
    lines.append("")
    inst = report["institutes"]
    lines.append("## Institutes")
    lines.append(f"Institutes: {inst['count']} (valid: {inst['valid']})")
    lines.append("")
    reg = report["registries"]
    lines.append("## Registries")
    lines.append(f"Layers: {reg['layers']} | 60 logical institutes "
                 f"({reg['institutes_tested']} tested / "
                 f"{reg['institutes_proposed']} proposed) | Scales: {reg['scales']} "
                 f"| Foundations: {reg['foundations']} | Engines: {reg['engines']} "
                 f"({reg['engines_tested']} tested)")
    lines.append("")
    prot = report["protocols"]
    lines.append("## Protocols")
    lines.append(f"Protocols valid: {prot['valid']} | Count: {prot['count']} | "
                 f"Tested: {prot['tested']} | Proposed: {prot['proposed']}")
    lines.append("")
    led = report["ledger"]
    lines.append("## Ledger")
    lines.append(f"Ledger valid: {led['verify'].get('valid')} | Records: {led['records']}")
    if led.get("exists"):
        lines.append(f"Head hash: {led.get('head_hash')}")
    lines.append(f"By status: {led.get('by_status')}")
    lines.append(f"By level: {led.get('by_level')}")
    if led["verify"].get("errors"):
        lines.append("Verify errors: " + "; ".join(map(str, led["verify"]["errors"])))
    lines.append("")
    rep = led["reproducibility"]
    lines.append("## Reproducibility")
    lines.append(f"Checked: {rep['checked']} | REPRODUCED: {rep['reproduced']} | "
                 f"NOT_REPRODUCED: {rep['failed']} | NOT_RUN: {rep['not_run']}")
    if rep["results"]:
        lines.append("")
        lines.append("| experiment | claim | verdict |")
        lines.append("|---|---|---|")
        for r in rep["results"]:
            lines.append(f"| {r.get('experiment')} | {r.get('claim_id')} | "
                         f"{r.get('verdict')} |")
    lines.append("")
    aud = report["audit"]
    lines.append("## Audit Log")
    if aud.get("present"):
        lines.append(f"Audit log valid: {aud['verify'].get('valid')}")
        if aud["verify"].get("errors"):
            lines.append("Audit errors: " +
                         "; ".join(map(str, aud["verify"]["errors"][:5])))
    else:
        lines.append("Audit log: not provided")
    lines.append("")
    lines.append("## Runtime")
    rt = report["runtime"]
    if rt.get("present"):
        lines.append(f"Fabric nodes: {rt['fabric_nodes']} | Edges: {rt['fabric_edges']}")
        lines.append(f"Memory records: {rt['memory_records']}")
        lines.append(f"Workflows: {rt['workflows']} (valid: {rt['workflows_valid']})")
        lines.append(f"World models: {rt['world_models']} "
                     f"(valid: {rt['world_models_valid']})")
        lines.append(f"Kalman filters: {rt.get('kalman_filters', 0)} "
                     f"(valid: {rt.get('kalman_filters_valid', 0)})")
        obs = rt["observatory"]
        lines.append(f"Observatory indicators: {obs.get('indicators')} | "
                     f"Observations: {obs.get('observations')}")
        ing = rt.get("ingestion", {})
        lines.append(f"Ingestion entries: {ing.get('entries', 0)} | "
                     f"valid: {ing.get('valid')}")
        lines.append(f"Review cases: {rt.get('review_cases', 0)} "
                     f"(valid: {rt.get('review_cases_valid', 0)})")
        lines.append(f"Campaigns: {rt.get('campaigns', 0)}")
        lines.append(f"Claims: {rt.get('claims', 0)}")
    else:
        lines.append("Runtime state not provided (in-memory or persisted DB not supplied).")
    lines.append("")
    lines.append("## Limitations")
    for item in report["limitations"]:
        lines.append(f"- {item}")
    lines.append("")
    return "\n".join(lines)


def write_markdown(report: dict, out_path) -> Path:
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(render_markdown(report), encoding="utf-8")
    return p


def report_json(report: dict) -> str:
    return json.dumps(report, indent=1, ensure_ascii=False, default=str)
