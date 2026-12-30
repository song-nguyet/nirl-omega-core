"""NIRL Omega benchmark framework: real measurements only.

Every number here is measured with time.perf_counter on this machine at run
time — nothing is hardcoded or estimated. Fixed small datasets + explicit
seeds make runs reproducible; baselines are trivial/reference operations
measured the same way. Raw per-repetition results are kept in the returned
dict (JSON-serialisable) alongside mean/std summaries and hardware/software
metadata.

Scope honesty: the "orchestrator" benchmark measures a local deterministic
task-classification function defined in this module (keyword routing), NOT a
separate orchestrator service — it is labelled as such. Agent coordination
is a deterministic stub simulation, labelled stub.
"""
from __future__ import annotations

import hashlib
import heapq
import json
import os
import platform
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

from .database import Database
from .institutes import INSTITUTES
from .knowledge_graph import HypothesisEngine, KnowledgeGraph
from .ledger import Ledger

DEFAULT_SEED = 20261230


def _metadata() -> dict:
    meta = {"platform": platform.platform(), "machine": platform.machine(),
            "processor": platform.processor() or "unknown",
            "cpu_count": os.cpu_count(), "python": sys.version.split()[0]}
    try:
        import resource
        meta["max_rss_kb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except Exception:  # pragma: no cover - non-POSIX  # noqa: BLE001 - deliberate boundary, failure recorded not hidden
        meta["max_rss_kb"] = None
    return meta


def _summarise(samples: list[float]) -> dict:
    return {"n": len(samples), "mean": statistics.fmean(samples),
            "std": statistics.pstdev(samples) if len(samples) > 1 else 0.0,
            "min": min(samples), "max": max(samples), "raw": samples}


def _timed(fn, repetitions: int) -> list[float]:
    """Wall-clock seconds per repetition of fn()."""
    out = []
    for _ in range(repetitions):
        t0 = time.perf_counter()
        fn()
        out.append(time.perf_counter() - t0)
    return out


# --------------------------------------------------------------------------
# Local deterministic task classifier (orchestrator-throughput stand-in,
# explicitly not a separate service)
# --------------------------------------------------------------------------

_ROUTES = {
    "quantum": "quantum-physics", "gene": "genetics", "climate": "climate-science",
    "neuron": "neuroscience", "robot": "robotics", "galaxy": "astrophysics",
    "protein": "molecular-biology", "chip": "semiconductor-engineering",
}
_FIXED_TASKS = [f"task {i}: analyse {kw} system variant {i % 7}"
                for i, kw in enumerate(list(_ROUTES) * 25)]  # 200 fixed tasks


def classify_task(text: str) -> str:
    lowered = text.lower()
    for keyword, institute in _ROUTES.items():
        if keyword in lowered:
            return institute
    return "fundamental-science"


def bench_orchestrator_throughput(repetitions: int = 5) -> dict:
    def run():
        return [classify_task(t) for t in _FIXED_TASKS]
    samples = _timed(run, repetitions)
    mean = statistics.fmean(samples)
    baseline = _timed(lambda: [len(t) for t in _FIXED_TASKS], repetitions)
    return {"benchmark": "orchestrator_throughput",
            "note": "local deterministic keyword classifier (this module), "
                    "not a separate orchestrator service",
            "dataset_size": len(_FIXED_TASKS),
            "seconds": _summarise(samples),
            "tasks_per_second": len(_FIXED_TASKS) / mean if mean else float("inf"),
            "baseline_len_scan_seconds": _summarise(baseline)}


def bench_knowledge_graph(repetitions: int = 5, nodes: int = 200) -> dict:
    def build():
        kg = KnowledgeGraph()
        for i in range(nodes):
            kg.add_node(f"n{i}", "concept" if i % 3 else "theory",
                        f"node {i}", "theory", "benchmark:fixed-dataset")
        for i in range(nodes - 1):
            kg.add_edge(f"n{i}", f"n{i+1}", "explains", "benchmark:fixed-dataset")
        return kg.summary()
    samples = _timed(build, repetitions)
    mean = statistics.fmean(samples)
    ops = nodes + (nodes - 1)
    return {"benchmark": "knowledge_graph_ops", "nodes": nodes,
            "edges": nodes - 1, "seconds": _summarise(samples),
            "ops_per_second": ops / mean if mean else float("inf")}


def bench_hypothesis_workflow(repetitions: int = 5, count: int = 50) -> dict:
    def run():
        engine = HypothesisEngine()
        for i in range(count):
            engine.propose(f"h{i}", f"claim {i}", f"falsified if metric {i} < 0",
                           proposer="benchmark-agent", proposer_is_ai=True)
            for _ in range(3):
                engine.advance(f"h{i}", {"evidence_level": "E1", "status": "PASS"})
        return len(engine.hypotheses)
    samples = _timed(run, repetitions)
    return {"benchmark": "hypothesis_workflow_validation", "hypotheses": count,
            "seconds": _summarise(samples),
            "workflows_per_second": count / statistics.fmean(samples)}


def bench_experiment_scheduling(repetitions: int = 5, jobs: int = 500) -> dict:
    rng = random.Random(DEFAULT_SEED)
    fixed = [(rng.random(), i) for i in range(jobs)]  # fixed by seed

    def run():
        heap = []
        for priority, i in fixed:
            heapq.heappush(heap, (priority, i))
        return [heapq.heappop(heap)[1] for _ in range(jobs)]
    samples = _timed(run, repetitions)
    return {"benchmark": "experiment_scheduling", "jobs": jobs,
            "note": "priority-queue schedule/drain, fixed seeded priorities",
            "seconds": _summarise(samples),
            "jobs_per_second": jobs / statistics.fmean(samples)}


def bench_agent_coordination(repetitions: int = 5, agents: int = 8,
                             rounds: int = 100) -> dict:
    """Deterministic stub: round-robin message passing between in-process
    agent dicts. Labelled stub — no real multi-agent runtime is measured."""
    def run():
        state = {a: 0 for a in range(agents)}
        for r in range(rounds):
            for a in range(agents):
                state[(a + 1) % agents] += state[a] % 3 + 1
        return sum(state.values())
    samples = _timed(run, repetitions)
    messages = agents * rounds
    return {"benchmark": "agent_coordination", "status": "stub_simulation",
            "agents": agents, "rounds": rounds, "messages": messages,
            "seconds": _summarise(samples),
            "messages_per_second": messages / statistics.fmean(samples)}


def bench_evidence_ledger(repetitions: int = 2, records: int = 20) -> dict:
    # Small defaults on purpose: ledger signing is pure-Python Ed25519
    # (~0.1-0.5 s/op on this VM), so 100-record defaults would take minutes.
    # The measured rate is the honest number either way.
    append_samples, verify_samples = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for rep in range(repetitions):
            ledger = Ledger(Path(tmp) / f"bench-{rep}.jsonl",
                            signing_seed=b"\x01" * 32)
            t0 = time.perf_counter()
            for i in range(records):
                ledger.append({"claim_id": f"c{i}", "status": "PASS",
                               "evidence_level": "E1",
                               "raw_result": {"value": i},
                               "random_seed": DEFAULT_SEED})
            append_samples.append(time.perf_counter() - t0)
            t0 = time.perf_counter()
            result = ledger.verify()
            verify_samples.append(time.perf_counter() - t0)
            assert result["valid"], result
    return {"benchmark": "evidence_ledger", "records": records,
            "signed": True,
            "append_seconds": _summarise(append_samples),
            "append_records_per_second": records / statistics.fmean(append_samples),
            "verify_seconds": _summarise(verify_samples),
            "verify_records_per_second": records / statistics.fmean(verify_samples)}


def bench_database(repetitions: int = 3, rows: int = 200) -> dict:
    insert_samples, query_samples = [], []
    for _ in range(repetitions):
        db = Database(":memory:")
        t0 = time.perf_counter()
        for i in range(rows):
            db.create_project(f"project-{i}", institute_id=INSTITUTES[i % len(INSTITUTES)]["id"])
        insert_samples.append(time.perf_counter() - t0)
        t0 = time.perf_counter()
        listed = db.list_projects(limit=rows)
        query_samples.append(time.perf_counter() - t0)
        assert len(listed) == rows
        db.close()
    return {"benchmark": "database_performance", "engine": "sqlite3 (stdlib)",
            "rows": rows,
            "insert_seconds": _summarise(insert_samples),
            "inserts_per_second": rows / statistics.fmean(insert_samples),
            "list_seconds": _summarise(query_samples)}


def bench_reproducibility(seed: int = DEFAULT_SEED, draws: int = 1000) -> dict:
    """Same seed rerun must be bit-identical; different seed must differ."""
    def digest(s: int) -> str:
        rng = random.Random(s)
        values = [rng.random() for _ in range(draws)]
        return hashlib.sha256(json.dumps(values).encode()).hexdigest()
    t0 = time.perf_counter()
    first, second, other = digest(seed), digest(seed), digest(seed + 1)
    elapsed = time.perf_counter() - t0
    return {"benchmark": "reproducibility", "seed": seed, "draws": draws,
            "seconds": elapsed,
            "same_seed_identical": first == second,
            "different_seed_differs": first != other,
            "digest_sha256": first}


def bench_resource_consumption() -> dict:
    meta = _metadata()
    return {"benchmark": "resource_consumption",
            "max_rss_kb": meta["max_rss_kb"], "cpu_count": meta["cpu_count"],
            "note": "ru_maxrss of this process at call time (KB on Linux)"}


def bench_failure_recovery(repetitions: int = 5) -> dict:
    """Retry with deterministic failure injection: fail twice, then succeed."""
    attempts = {"n": 0}

    def flaky():
        attempts["n"] += 1
        if attempts["n"] % 3 != 0:
            raise ConnectionError("injected failure")
        return "ok"

    def run_with_retry(max_attempts: int = 5) -> tuple[str, int]:
        for attempt in range(1, max_attempts + 1):
            try:
                return flaky(), attempt
            except ConnectionError:
                if attempt == max_attempts:
                    raise
        raise AssertionError("unreachable")

    samples, attempts_used = [], []
    for _ in range(repetitions):
        attempts["n"] = 0
        t0 = time.perf_counter()
        _, used = run_with_retry()
        samples.append(time.perf_counter() - t0)
        attempts_used.append(used)
    return {"benchmark": "failure_recovery",
            "note": "deterministic injected failures (2 fails then success), no backoff sleep",
            "seconds": _summarise(samples), "attempts_used": attempts_used,
            "recovered": all(a == 3 for a in attempts_used)}


_BENCHMARKS = {
    "orchestrator_throughput": bench_orchestrator_throughput,
    "knowledge_graph_ops": bench_knowledge_graph,
    "hypothesis_workflow_validation": bench_hypothesis_workflow,
    "experiment_scheduling": bench_experiment_scheduling,
    "agent_coordination": bench_agent_coordination,
    "evidence_ledger": bench_evidence_ledger,
    "database_performance": bench_database,
    "reproducibility": bench_reproducibility,
    "resource_consumption": bench_resource_consumption,
    "failure_recovery": bench_failure_recovery,
}


def run_benchmarks(names: list[str] | None = None, seed: int = DEFAULT_SEED) -> dict:
    """Run selected (default: all) benchmarks; returns JSON-serialisable dict
    with raw results, summaries, seed and hardware/software metadata."""
    selected = names or list(_BENCHMARKS)
    unknown = [n for n in selected if n not in _BENCHMARKS]
    if unknown:
        raise ValueError(f"unknown benchmarks: {unknown}; known: {list(_BENCHMARKS)}")
    results = {}
    for name in selected:
        fn = _BENCHMARKS[name]
        results[name] = fn(seed=seed) if name == "reproducibility" else fn()  # type: ignore[operator]
    return {"seed": seed, "metadata": _metadata(),
            "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "results": results}


if __name__ == "__main__":
    import json as _json
    print(_json.dumps(run_benchmarks(), indent=1, default=str))
