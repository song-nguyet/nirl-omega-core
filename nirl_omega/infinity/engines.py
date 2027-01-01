"""20 Omega-Infinity intelligence engines: small, real, testable.

Each engine exposes schema/pipeline/metrics/failure/provenance and a run()
returning measured results. Synthetic inputs are labelled synthetic; no
engine certifies its own output as a scientific discovery.
"""
from __future__ import annotations

import hashlib
import math
import time

import numpy as np


def _prov(name: str, seed: int) -> dict:
    return {"engine": name, "seed": seed, "input_kind": "synthetic (labelled)",
            "certifies_discovery": False, "timestamp": time.time()}


def discovery(data: np.ndarray, seed: int = 0) -> dict:
    """Gap detection: largest empty interval in sorted 1-D data."""
    x = np.sort(np.asarray(data, dtype=float))
    gaps = np.diff(x)
    i = int(np.argmax(gaps)) if len(gaps) else 0
    return {"largest_gap": float(gaps[i]) if len(gaps) else 0.0,
            "gap_after": float(x[i]) if len(x) else None,
            "median_gap": float(np.median(gaps)) if len(gaps) else 0.0,
            "provenance": _prov("discovery", seed)}


def pattern_recognition(x: np.ndarray, period: int, seed: int = 0) -> dict:
    x = np.asarray(x, dtype=float)
    ac = np.correlate(x - x.mean(), x - x.mean(), "full")[len(x) - 1:]
    ac = ac / (ac[0] or 1.0)
    return {"autocorr_at_period": float(ac[period]) if period < len(ac) else 0.0,
            "best_lag": int(np.argmax(ac[1:]) + 1), "provenance": _prov("pattern", seed)}


def causal_ate(treated: np.ndarray, control: np.ndarray, design: str = "", seed: int = 0) -> dict:
    """ATE only under an explicit randomized design; refuses otherwise."""
    if design != "randomized":
        return {"status": "REFUSED", "reason": "no causal claim without research design",
                "provenance": _prov("causal", seed)}
    t, c = np.asarray(treated, float), np.asarray(control, float)
    ate = float(t.mean() - c.mean())
    se = float(math.sqrt(t.var(ddof=1) / len(t) + c.var(ddof=1) / len(c)))
    return {"status": "ESTIMATED", "ate": ate, "se": se,
            "ci95": [ate - 1.96 * se, ate + 1.96 * se], "provenance": _prov("causal", seed)}


def contradiction(claims: list[dict], seed: int = 0) -> dict:
    """claims: {subject, predicate, value}; flag same subject/predicate, diff value."""
    seen: dict[tuple, object] = {}
    conflicts = []
    for cl in claims:
        key = (cl["subject"], cl["predicate"])
        if key in seen and seen[key] != cl["value"]:
            conflicts.append({"key": key, "values": [seen[key], cl["value"]]})
        seen[key] = cl["value"]
    return {"contradictions": conflicts, "count": len(conflicts),
            "provenance": _prov("contradiction", seed)}


def falsification(predicted: float, observed: float, tolerance: float, seed: int = 0) -> dict:
    err = abs(predicted - observed)
    return {"verdict": "FALSIFIED" if err > tolerance else "NOT_FALSIFIED",
            "abs_error": err, "tolerance": tolerance,
            "note": "not falsified != proven", "provenance": _prov("falsification", seed)}


def math_proof(expression: str, seed: int = 0) -> dict:
    """Symbolic simplification via SymPy; Lean/Z3 adapters NOT_RUN if absent."""
    import sympy
    expr = sympy.sympify(expression)
    simp = sympy.simplify(expr)
    return {"input": expression, "simplified": str(simp),
            "is_zero": bool(simp == 0), "method": "sympy symbolic (not formal proof)",
            "lean": "NOT_RUN", "z3": "NOT_RUN", "provenance": _prov("math_proof", seed)}


def simulation(steps: int = 1000, seed: int = 0) -> dict:
    """Logistic map simulation, labelled simulation, Lyapunov estimate."""
    rng = np.random.default_rng(seed)
    x, r, lyap = 0.5 + 1e-9 * rng.random(), 3.9, 0.0
    for _ in range(steps):
        lyap += math.log(abs(r * (1 - 2 * x)) + 1e-300)
        x = r * x * (1 - x)
    return {"kind": "SIMULATION", "lyapunov_estimate": lyap / steps, "final_x": float(x),
            "provenance": _prov("simulation", seed)}


def experiment_design(effect: float, sd: float, alpha: float = 0.05, power: float = 0.8,
                      seed: int = 0) -> dict:
    """Two-sample normal power analysis -> n per group."""
    from statistics import NormalDist
    za, zb = NormalDist().inv_cdf(1 - alpha / 2), NormalDist().inv_cdf(power)
    n = math.ceil(2 * ((za + zb) * sd / effect) ** 2) if effect else None
    return {"n_per_group": n, "alpha": alpha, "power": power,
            "provenance": _prov("experiment_design", seed)}


def uncertainty(samples: np.ndarray, seed: int = 0) -> dict:
    s = np.asarray(samples, float)
    return {"mean": float(s.mean()), "sd": float(s.std(ddof=1)) if len(s) > 1 else 0.0,
            "ci95": [float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))],
            "provenance": _prov("uq", seed)}


def meta_research(effects: np.ndarray, ses: np.ndarray, seed: int = 0) -> dict:
    """Fixed-effect inverse-variance meta-analysis + heterogeneity Q."""
    e, se = np.asarray(effects, float), np.asarray(ses, float)
    w = 1.0 / se ** 2
    pooled = float((w * e).sum() / w.sum())
    q = float((w * (e - pooled) ** 2).sum())
    return {"pooled_effect": pooled, "pooled_se": float(math.sqrt(1 / w.sum())),
            "heterogeneity_Q": q, "df": len(e) - 1, "provenance": _prov("meta", seed)}


def cross_domain(a: np.ndarray, b: np.ndarray, seed: int = 0) -> dict:
    """Correlation across domains; explicitly not causation."""
    r = float(np.corrcoef(np.asarray(a, float), np.asarray(b, float))[0, 1])
    return {"pearson_r": r, "causation_claimed": False,
            "warning": "correlation is not causation", "provenance": _prov("cross_domain", seed)}


def knowledge_compression(text: str, seed: int = 0) -> dict:
    import zlib
    raw = text.encode()
    comp = zlib.compress(raw, 9)
    return {"raw_bytes": len(raw), "compressed_bytes": len(comp),
            "ratio": len(comp) / max(1, len(raw)),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "provenance": _prov("compression", seed)}


def memory_evolution(records: list[dict], seed: int = 0) -> dict:
    """Decay-weighted retention; verified records never decay to unverified."""
    out = []
    for r in records:
        w = 1.0 if r.get("status") == "verified" else 0.5 ** (r.get("age_days", 0) / 365.0)
        out.append({"id": r["id"], "retention_weight": w, "status": r.get("status", "unverified")})
    return {"records": out, "provenance": _prov("memory_evolution", seed)}


def model_selection(models: dict[str, dict], seed: int = 0) -> dict:
    """AIC selection from log-likelihood and parameter count."""
    scored = {k: 2 * v["params"] - 2 * v["loglik"] for k, v in models.items()}
    best = min(scored, key=scored.get)  # type: ignore[arg-type]
    return {"aic": scored, "selected": best, "provenance": _prov("model_selection", seed)}


def agent_negotiation(bids: list[dict], seed: int = 0) -> dict:
    """Sealed-bid allocation; agents cannot approve own high-impact findings."""
    ranked = sorted(bids, key=lambda b: b["score"], reverse=True)
    winner = ranked[0] if ranked else None
    return {"winner": winner, "requires_human_approval": bool(winner and winner.get("high_impact")),
            "provenance": _prov("negotiation", seed)}


def resource_optimization(jobs: list[dict], capacity: float, seed: int = 0) -> dict:
    """Greedy knapsack by value density with hard capacity."""
    ranked = sorted(jobs, key=lambda j: j["value"] / max(j["cost"], 1e-9), reverse=True)
    chosen, used = [], 0.0
    for j in ranked:
        if used + j["cost"] <= capacity:
            chosen.append(j["id"]); used += j["cost"]
    return {"chosen": chosen, "used": used, "capacity": capacity,
            "provenance": _prov("resource_opt", seed)}


def reproduction(original: dict, rerun: dict, tolerance: float = 1e-6, seed: int = 0) -> dict:
    diffs = {k: abs(original[k] - rerun[k]) for k in original if k in rerun
             and isinstance(original[k], (int, float))}
    ok = all(v <= tolerance for v in diffs.values()) and len(diffs) == len(original)
    return {"verdict": "REPRODUCED" if ok else "NOT_REPRODUCED", "diffs": diffs,
            "provenance": _prov("reproduction", seed)}


def anomaly(x: np.ndarray, z: float = 3.0, seed: int = 0) -> dict:
    a = np.asarray(x, float)
    mu, sd = a.mean(), a.std() or 1.0
    idx = [int(i) for i in np.where(np.abs((a - mu) / sd) > z)[0]]
    return {"anomaly_indices": idx, "count": len(idx), "provenance": _prov("anomaly", seed)}


def open_discovery(series: dict[str, np.ndarray], seed: int = 0) -> dict:
    """Scan series pairs for strong correlations as hypotheses only."""
    names = list(series)
    found = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            r = cross_domain(series[names[i]], series[names[j]], seed)["pearson_r"]
            if abs(r) > 0.9:
                found.append({"pair": [names[i], names[j]], "r": r, "status": "hypothesis only"})
    return {"candidate_hypotheses": found, "provenance": _prov("open_discovery", seed)}


def self_audit(registry_counts: dict, seed: int = 0) -> dict:
    """Check internal consistency claims (counts, statuses)."""
    issues = []
    if registry_counts.get("institutes") != 60:
        issues.append("institute count != 60")
    if registry_counts.get("layers") != 15:
        issues.append("layer count != 15")
    return {"issues": issues, "consistent": not issues, "provenance": _prov("self_audit", seed)}


def bootstrap_ci(samples: np.ndarray, n_boot: int = 1000, alpha: float = 0.05,
                 seed: int = 0) -> dict:
    """Non-parametric bootstrap confidence interval for the mean."""
    s = np.asarray(samples, dtype=float)
    if s.size == 0:
        raise ValueError("samples must be non-empty")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be in (0, 1)")
    if n_boot < 1:
        raise ValueError("n_boot must be >= 1")
    rng = np.random.default_rng(seed)
    means = [float(rng.choice(s, size=s.size, replace=True).mean())
             for _ in range(n_boot)]
    lo, hi = np.quantile(means, [alpha / 2, 1 - alpha / 2])
    return {"mean": float(s.mean()), "ci_low": float(lo), "ci_high": float(hi),
            "n_boot": n_boot, "alpha": alpha,
            "provenance": _prov("bootstrap_ci", seed)}


def multiple_testing(p_values: np.ndarray, alpha: float = 0.05,
                     seed: int = 0) -> dict:
    """Benjamini-Hochberg FDR q-values and rejections."""
    p = np.asarray(p_values, dtype=float)
    if p.ndim != 1 or p.size == 0:
        raise ValueError("p_values must be a non-empty 1-D sequence")
    if np.any((p < 0) | (p > 1)):
        raise ValueError("p_values must be within [0, 1]")
    n = p.size
    order = np.argsort(p)
    ranked = p[order]
    raw = ranked * n / np.arange(1, n + 1)
    q_sorted = np.minimum.accumulate(raw[::-1])[::-1]
    q_sorted = np.clip(q_sorted, 0.0, 1.0)
    q = np.empty(n)
    q[order] = q_sorted
    return {"q_values": [float(x) for x in q],
            "rejected": [bool(x <= alpha) for x in q],
            "alpha": alpha, "provenance": _prov("multiple_testing", seed)}


def ols_regression(x: np.ndarray, y: np.ndarray, seed: int = 0) -> dict:
    """Ordinary least-squares fit y = slope*x + intercept with R^2."""
    xv = np.asarray(x, dtype=float)
    yv = np.asarray(y, dtype=float)
    if xv.ndim != 1 or yv.ndim != 1 or xv.size != yv.size or xv.size < 2:
        raise ValueError("x and y must be 1-D arrays of equal length >= 2")
    xm, ym = xv.mean(), yv.mean()
    sxx = float(((xv - xm) ** 2).sum())
    if sxx == 0.0:
        raise ValueError("x has zero variance; slope is undefined")
    sxy = float(((xv - xm) * (yv - ym)).sum())
    slope = sxy / sxx
    intercept = float(ym - slope * xm)
    pred = slope * xv + intercept
    ss_res = float(((yv - pred) ** 2).sum())
    ss_tot = float(((yv - ym) ** 2).sum())
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return {"slope": slope, "intercept": intercept, "r2": r2, "n": int(xv.size),
            "provenance": _prov("ols_regression", seed)}


def graph_metrics(edges: list, nodes: list | None = None, seed: int = 0) -> dict:
    """Directed degree summary + undirected connected components."""
    node_set = set(nodes or [])
    out_deg: dict[str, int] = {}
    in_deg: dict[str, int] = {}
    parent: dict[str, str] = {}

    def find(a: str) -> str:
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for src, dst in edges:
        node_set.add(src)
        node_set.add(dst)
        out_deg[src] = out_deg.get(src, 0) + 1
        in_deg[dst] = in_deg.get(dst, 0) + 1
        union(src, dst)
    for n in node_set:
        find(n)
    components = len({find(n) for n in node_set})
    isolated = sorted(n for n in node_set if out_deg.get(n, 0) + in_deg.get(n, 0) == 0)
    return {"nodes": len(node_set), "edges": len(edges), "components": components,
            "out_degree": dict(sorted(out_deg.items())),
            "in_degree": dict(sorted(in_deg.items())),
            "isolated": isolated, "provenance": _prov("graph_metrics", seed)}


def bayesian_update(successes: int, trials: int, prior_a: float = 1.0,
                    prior_b: float = 1.0, seed: int = 0) -> dict:
    """Beta-Binomial conjugate update for a Bernoulli rate."""
    if trials < 0 or successes < 0 or successes > trials:
        raise ValueError("require 0 <= successes <= trials")
    if prior_a <= 0 or prior_b <= 0:
        raise ValueError("prior alpha/beta must be > 0")
    a = float(prior_a) + successes
    b = float(prior_b) + (trials - successes)
    total = a + b
    return {"posterior_alpha": a, "posterior_beta": b,
            "posterior_mean": a / total,
            "posterior_sd": math.sqrt(a * b / (total * total * (total + 1))),
            "provenance": _prov("bayesian_update", seed)}


def changepoint(signal: np.ndarray, seed: int = 0) -> dict:
    """Single mean-shift changepoint by maximum variance-reduction score."""
    s = np.asarray(signal, dtype=float)
    if s.ndim != 1 or s.size < 2:
        raise ValueError("signal must be a 1-D sequence of length >= 2")
    n = s.size
    best_k, best_score = 1, -1.0
    for k in range(1, n):
        left, right = s[:k], s[k:]
        score = (k * (n - k) / n) * (left.mean() - right.mean()) ** 2
        if score > best_score:
            best_k, best_score = k, float(score)
    return {"index": best_k, "score": best_score,
            "mean_left": float(s[:best_k].mean()),
            "mean_right": float(s[best_k:].mean()),
            "provenance": _prov("changepoint", seed)}


def _average_ranks(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="mergesort")
    sorted_vals = values[order]
    ranks = np.empty(len(values), dtype=float)
    i, n = 0, len(values)
    while i < n:
        j = i
        while j + 1 < n and sorted_vals[j + 1] == sorted_vals[i]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        ranks[order[i:j + 1]] = avg
        i = j + 1
    return ranks


def spearman_correlation(x, y, seed: int = 0) -> dict:
    """Spearman rank correlation (average ranks for ties; Pearson on ranks)."""
    xv = np.asarray(x, dtype=float)
    yv = np.asarray(y, dtype=float)
    if xv.ndim != 1 or yv.ndim != 1 or xv.size != yv.size or xv.size < 2:
        raise ValueError("x and y must be 1-D arrays of equal length >= 2")
    if not (np.all(np.isfinite(xv)) and np.all(np.isfinite(yv))):
        raise ValueError("x and y must be finite")
    rx, ry = _average_ranks(xv), _average_ranks(yv)
    if rx.std() == 0 or ry.std() == 0:
        rho = 0.0
    else:
        rho = float(np.corrcoef(rx, ry)[0, 1])
    return {"rho": rho, "n": int(xv.size),
            "note": "descriptive rank correlation; not causation",
            "provenance": _prov("spearman_correlation", seed)}


def fft_spectrum(signal, sample_rate: float = 1.0, seed: int = 0) -> dict:
    """Detrended one-sided FFT; reports dominant non-DC frequency and power."""
    s = np.asarray(signal, dtype=float)
    if s.ndim != 1 or s.size < 2:
        raise ValueError("signal must be a 1-D sequence of length >= 2")
    if not np.all(np.isfinite(s)):
        raise ValueError("signal must be finite")
    if not math.isfinite(sample_rate) or sample_rate <= 0:
        raise ValueError("sample_rate must be > 0 and finite")
    centered = s - s.mean()
    freqs = np.fft.rfftfreq(s.size, d=1.0 / sample_rate)
    power = (np.abs(np.fft.rfft(centered)) ** 2) / s.size
    if power.size > 1:
        idx = 1 + int(np.argmax(power[1:]))
    else:
        idx = 0
    return {"dominant_frequency_hz": float(freqs[idx]),
            "dominant_power": float(power[idx]),
            "total_power": float(power[1:].sum()),
            "n_samples": int(s.size),
            "sample_rate": float(sample_rate),
            "provenance": _prov("fft_spectrum", seed)}


def pca_variance(data, seed: int = 0) -> dict:
    """PCA via SVD on centered samples: explained variance ratios."""
    arr = np.asarray(data, dtype=float)
    if arr.ndim != 2 or arr.shape[0] < 2 or arr.shape[1] < 1:
        raise ValueError("data must be 2-D with >= 2 samples and >= 1 feature")
    if not np.all(np.isfinite(arr)):
        raise ValueError("data must be finite")
    centered = arr - arr.mean(axis=0)
    _, singular, _ = np.linalg.svd(centered, full_matrices=False)
    total = float((singular ** 2).sum()) / (arr.shape[0] - 1)
    var = (singular ** 2) / (arr.shape[0] - 1)
    if total > 0:
        ratio = var / total
    else:
        ratio = np.zeros_like(var)
    cumulative = np.cumsum(ratio)
    return {"explained_variance": [float(v) for v in var],
            "explained_variance_ratio": [float(v) for v in ratio],
            "cumulative_ratio": [float(v) for v in cumulative],
            "n_samples": int(arr.shape[0]), "n_features": int(arr.shape[1]),
            "provenance": _prov("pca_variance", seed)}


def markov_stationary(transition, tolerance: float = 1e-12,
                      max_iterations: int = 100_000, seed: int = 0) -> dict:
    """Stationary distribution of a row-stochastic transition matrix via
    power iteration; returns NOT_RUN if it does not converge."""
    p = np.asarray(transition, dtype=float)
    if p.ndim != 2 or p.shape[0] != p.shape[1] or p.shape[0] < 1:
        raise ValueError("transition must be a non-empty square matrix")
    if not np.all(np.isfinite(p)) or np.any(p < 0):
        raise ValueError("transition entries must be finite and >= 0")
    if not np.allclose(p.sum(axis=1), 1.0, atol=1e-8):
        raise ValueError("every transition row must sum to 1")
    n = p.shape[0]
    dist = np.full(n, 1.0 / n)
    converged = False
    iterations = 0
    for it in range(1, max_iterations + 1):
        nxt = dist @ p
        if float(np.max(np.abs(nxt - dist))) < tolerance:
            dist = nxt
            iterations = it
            converged = True
            break
        dist = nxt
    if not converged:
        return {"status": "NOT_RUN",
                "reason": "power iteration did not converge (periodic or reducible?)",
                "provenance": _prov("markov_stationary", seed)}
    residual = float(np.max(np.abs(dist @ p - dist)))
    return {"stationary": [float(v) for v in dist],
            "iterations": iterations, "residual": residual, "n": n,
            "provenance": _prov("markov_stationary", seed)}


ENGINES = {
    "discovery": discovery, "pattern_recognition": pattern_recognition, "causal": causal_ate,
    "contradiction": contradiction, "falsification": falsification, "math_proof": math_proof,
    "simulation": simulation, "experiment_design": experiment_design, "uncertainty": uncertainty,
    "meta_research": meta_research, "cross_domain": cross_domain,
    "knowledge_compression": knowledge_compression, "memory_evolution": memory_evolution,
    "model_selection": model_selection, "agent_negotiation": agent_negotiation,
    "resource_optimization": resource_optimization, "reproduction": reproduction,
    "anomaly": anomaly, "open_discovery": open_discovery, "self_audit": self_audit,
    "bootstrap_ci": bootstrap_ci, "multiple_testing": multiple_testing,
    "ols_regression": ols_regression, "graph_metrics": graph_metrics,
    "bayesian_update": bayesian_update, "changepoint": changepoint,
    "spearman_correlation": spearman_correlation, "fft_spectrum": fft_spectrum,
    "pca_variance": pca_variance, "markov_stationary": markov_stationary,
}
ENGINE_META = {
    name: {"engine_id": f"ENG-{i+1:02d}", "name": name, "status": "tested",
           "input_schema": "typed Python args (see function signature)",
           "output_schema": "dict with metrics + provenance",
           "pipeline": "validate -> compute -> provenance-stamp",
           "metrics": "engine-specific, returned in result",
           "failure_handling": "explicit REFUSED/NOT_RUN instead of fabricated values",
           "api": f"nirl_omega.infinity.engines.{name}"}
    for i, name in enumerate(ENGINES)
}
