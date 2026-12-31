"""Reproducibility runner: run deterministic simulation labs, hash results
canonically, record signed E1 evidence, and rerun/verify stored evidence.

Honest scope: these are simulation/test labs labelled SIMULATION; a local
deterministic rerun is E1 internal reproducibility, NOT independent E3/E4
replication. No absent hardware is simulated into existence.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from . import labs
from .ledger import canonical, sha256_hex

EXPERIMENTS = {fn.__name__: fn for fn in labs.LAB_EXPERIMENTS}


def _plain(value):
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, TypeError):
            pass
    if hasattr(value, "tolist"):
        return _plain(value.tolist())
    return str(value)


def _labs_source_hash() -> str:
    return hashlib.sha256(Path(labs.__file__).read_bytes()).hexdigest()


def _validate_name_seed(name: str, seed: int) -> None:
    if name not in EXPERIMENTS:
        raise ValueError(f"unknown experiment {name!r}; "
                         f"known: {sorted(EXPERIMENTS)}")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")


def _validate_sha(value: str) -> None:
    if (not isinstance(value, str) or len(value) != 64
            or any(c not in "0123456789abcdef" for c in value.lower())):
        raise ValueError("expected_sha256 must be a 64-char hex digest")


def run_experiment(name: str, seed: int = 0) -> dict:
    _validate_name_seed(name, seed)
    result = _plain(EXPERIMENTS[name](seed=seed))
    if not isinstance(result, dict):
        raise TypeError(f"experiment {name} returned non-dict result")
    digest = sha256_hex(canonical(result))
    return {"experiment": name, "seed": seed, "result": result,
            "result_sha256": digest,
            "source_sha256": _labs_source_hash(),
            "observation_type": result.get("observation_type", "simulation"),
            "evidence_level": result.get("evidence_level", "E1"),
            "status": result.get("status"),
            "note": ("deterministic local rerun hash; simulation labelled; "
                     "not independent E3/E4 replication")}


def reproduce(name: str, seed: int, expected_sha256: str) -> dict:
    _validate_sha(expected_sha256)
    run = run_experiment(name, seed)
    ok = run["result_sha256"] == expected_sha256.lower()
    return {"experiment": name, "seed": seed,
            "verdict": "REPRODUCED" if ok else "NOT_REPRODUCED",
            "expected_sha256": expected_sha256.lower(),
            "actual_sha256": run["result_sha256"],
            "status": run["status"],
            "note": "canonical result hash comparison on deterministic rerun"}


def record_experiment(name: str, seed: int, ledger, claim_id: str | None = None) -> dict:
    run = run_experiment(name, seed)
    result = run["result"]
    status = result.get("status") if result.get("status") in (
        "PASS", "FAIL", "INCONCLUSIVE", "NOT_RUN", "NOT_TESTABLE_YET",
        "INVALID_RUN") else "INCONCLUSIVE"
    limitations = list(result.get("limitations") or [])
    limitations.append(
        "SIMULATION, not observation of physical reality; E1 internal "
        "deterministic rerun only, not independent E3/E4 replication")
    record = {
        "experiment_id": f"exp-{name}-s{seed}",
        "claim_id": claim_id or f"LAB-{name.upper()}",
        "repository": "nirl-omega-core",
        "commit_sha": None,
        "source_hash": run["source_sha256"],
        "command": f"nirl-omega experiment {name} --seed {seed}",
        "random_seed": seed,
        "raw_result": {"experiment": name, "seed": seed, "result": result,
                       "result_sha256": run["result_sha256"]},
        "evidence_level": "E1",
        "status": status,
        "reviewer": None,
        "limitations": limitations,
    }
    rec = ledger.append(record)
    return {"experiment": name, "seed": seed, "result_sha256": run["result_sha256"],
            "record": rec}


def reproduce_record(record: dict) -> dict:
    if not isinstance(record, dict):
        return {"verdict": "NOT_RUN", "reason": "record is not an object"}
    raw = record.get("raw_result")
    if not isinstance(raw, dict) or not all(
            k in raw for k in ("experiment", "seed", "result_sha256")):
        return {"verdict": "NOT_RUN",
                "reason": "record has no reproducibility payload"}
    try:
        res = reproduce(raw["experiment"], raw["seed"], raw["result_sha256"])
    except (TypeError, ValueError) as exc:
        return {"verdict": "NOT_RUN", "reason": str(exc)}
    res["record_experiment_id"] = record.get("experiment_id")
    res["record_status"] = record.get("status")
    return res
