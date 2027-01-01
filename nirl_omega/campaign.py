"""Batch research campaign runner: execute a validated list of deterministic
labs/seeds, record signed E1 evidence for every run, audit reproducibility,
and optionally export a signed bundle + Markdown report.

Honest scope: these are simulation/test labs (E1); campaign status never
claims independent E3/E4 verification. Invalid specs are rejected before any
evidence is written.
"""
from __future__ import annotations

import uuid

from .bundle import export_bundle, verify_bundle, write_bundle
from .durable import DurableStore
from .ledger import Ledger, public_key_of
from .report import build_report, write_markdown
from .reproduce import EXPERIMENTS, record_experiment

MAX_CAMPAIGN_RUNS = 100


def _validate_spec(spec) -> list[tuple[str, int]]:
    if not isinstance(spec, list) or not spec:
        raise ValueError("campaign spec must be a non-empty list")
    runs: list[tuple[str, int]] = []
    for i, item in enumerate(spec):
        if not isinstance(item, dict):
            raise TypeError(f"spec item {i} must be an object")
        name = item.get("name")
        if not isinstance(name, str) or name not in EXPERIMENTS:
            raise ValueError(f"spec item {i}: unknown experiment {name!r}; "
                             f"known: {sorted(EXPERIMENTS)}")
        seeds = item.get("seeds")
        if not isinstance(seeds, list) or not seeds:
            raise ValueError(f"spec item {i}: seeds must be a non-empty list")
        for seed in seeds:
            if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
                raise ValueError(f"spec item {i}: seeds must be non-negative ints")
            runs.append((name, seed))
    if len(runs) > MAX_CAMPAIGN_RUNS:
        raise ValueError(f"campaign too large ({len(runs)} runs > "
                         f"{MAX_CAMPAIGN_RUNS})")
    return runs


def run_campaign(*, spec, ledger_path, signing_seed: bytes,
                 campaign_name: str = "campaign",
                 bundle_path=None, report_path=None,
                 db_path=None) -> dict:
    if not campaign_name or not isinstance(campaign_name, str):
        raise ValueError("campaign_name required")
    runs = _validate_spec(spec)
    public_key = public_key_of(signing_seed)  # validate seed before writing
    campaign_id = f"camp-{uuid.uuid4().hex[:12]}"
    ledger = Ledger(ledger_path, signing_seed=signing_seed)
    results = []
    passed = failed = 0
    for name, seed in runs:
        res = record_experiment(name, seed, ledger)
        rec = res["record"]
        if rec.get("status") == "PASS":
            passed += 1
        else:
            failed += 1
        results.append({
            "name": name, "seed": seed, "status": rec.get("status"),
            "result_sha256": res["result_sha256"],
            "record_hash": rec["record_hash"],
        })
    verify = ledger.verify(expected_public_key=public_key)
    summary: dict = {
        "campaign_id": campaign_id,
        "campaign_name": campaign_name,
        "experiments": len(results),
        "records_recorded": len(results),
        "passed": passed,
        "failed": failed,
        "results": results,
        "ledger": {"path": str(ledger_path), "records": len(ledger),
                   "valid": verify["valid"], "head_hash": ledger.head_hash()},
        "reproducibility": None,
        "bundle": None,
        "report": None,
        "report_markdown": None,
        "e4": "NOT_RUN",
        "note": ("simulation/E1 batch campaign; deterministic local reruns "
                 "only, not independent E3/E4 verification"),
    }
    if bundle_path is not None:
        records = export_bundle(ledger.records(), signing_seed=signing_seed,
                                producer="nirl-omega-campaign")
        write_bundle(bundle_path, records)
        bver = verify_bundle(records, expected_public_key=public_key)
        summary["bundle"] = {
            "path": str(bundle_path), "valid": bver["valid"],
            "records": len(records), "bundle_id": records[0]["bundle_id"],
            "head_hash": records[-1]["bundle_record_hash"],
        }
    report = build_report(ledger_path=ledger_path, db_path=db_path)
    rep = report["ledger"]["reproducibility"]
    summary["reproducibility"] = {
        "reproduced": rep["reproduced"],
        "not_reproduced": rep["failed"],
        "not_run": rep["not_run"],
    }
    summary["report"] = {
        "ledger_valid": report["ledger"]["verify"]["valid"],
        "records": report["ledger"]["records"],
        "reproduced": rep["reproduced"],
        "not_reproduced": rep["failed"],
        "runtime_present": report["runtime"]["present"],
    }
    if report_path is not None:
        write_markdown(report, report_path)
        summary["report_markdown"] = str(report_path)
    summary["persisted"] = False
    if db_path is not None:
        summary["persisted"] = True
        store = DurableStore(db_path)
        try:
            store.save_state("campaign", campaign_id, summary)
        finally:
            store.close()
    return summary


def list_campaigns(db_path=None) -> list[dict]:
    """List persisted campaign summaries (requires a runtime db path)."""
    if not db_path:
        return []
    store = DurableStore(db_path)
    try:
        items = [r["payload"] for r in store.all_state("campaign")]
    finally:
        store.close()
    items.sort(key=lambda x: str(x.get("campaign_id", "")))
    return items


def get_campaign(campaign_id: str, db_path=None) -> dict:
    for camp in list_campaigns(db_path):
        if camp.get("campaign_id") == campaign_id:
            return camp
    raise KeyError(f"unknown campaign {campaign_id!r}")
