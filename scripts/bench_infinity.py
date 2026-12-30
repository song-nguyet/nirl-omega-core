"""Measured Omega-Infinity benchmarks (synthetic inputs, labelled).
Writes evidence/infinity-benchmarks.json with raw timings."""
import json
import time

import numpy as np

from nirl_omega.infinity import KnowledgeFabric, ResearchProject, validate_registries
from nirl_omega.infinity import engines as E


def timed(name, fn, reps):
    t0 = time.perf_counter()
    out = None
    for _ in range(reps):
        out = fn()
    dt = time.perf_counter() - t0
    return {"name": name, "reps": reps, "seconds": dt, "ops_per_second": reps / dt,
            "sample_result": str(out)[:200]}


def main():
    rng = np.random.default_rng(42)
    data = rng.normal(0, 1, 10000)
    kf = KnowledgeFabric()
    for i in range(200):
        kf.add_node(f"n{i}", "claim", f"quantum climate gene theorem topic {i}", "bench")
    results = {
        "kind": "synthetic benchmark, labelled; not scientific discovery",
        "registries": validate_registries(),
        "benchmarks": [
            timed("discovery_10k", lambda: E.discovery(data), 200),
            timed("anomaly_10k", lambda: E.anomaly(data), 200),
            timed("fabric_search_200_nodes", lambda: kf.search("quantum theorem"), 200),
            timed("workflow_create", lambda: ResearchProject("t", "a").project_id, 200),
            timed("simulation_1000_steps", lambda: E.simulation(1000), 200),
            timed("meta_research", lambda: E.meta_research(
                np.array([0.5, 0.6, 0.4]), np.array([0.1, 0.2, 0.1])), 2000),
        ],
        "engine_checks": {
            "causal_refusal_without_design": E.causal_ate(data[:10], data[10:20])["status"],
            "math_proof_is_zero": E.math_proof("(x+1)**2-x**2-2*x-1")["is_zero"],
            "simulation_lyapunov": E.simulation(5000)["lyapunov_estimate"],
            "experiment_design_n": E.experiment_design(0.5, 1.0)["n_per_group"],
        },
    }
    with open("evidence/infinity-benchmarks.json", "w") as f:
        json.dump(results, f, indent=2)
    print(json.dumps(results, indent=2)[:2000])


if __name__ == "__main__":
    main()
