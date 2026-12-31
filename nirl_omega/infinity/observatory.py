"""NIRL Civilization Observatory v0: longitudinal indicator registry with
immutable observations, robust descriptive trend and normalized composite.

Honest scope: descriptive statistics over operator-supplied series with
provenance. Not a predictive model, not a causal claim, and no synthetic
observations are generated here. Missing data is simply absent; composite is
NOT_RUN when no indicator has an observation for the requested year.
"""
from __future__ import annotations

import math
from collections import Counter
from statistics import NormalDist, median

import numpy as np


class CivilizationObservatory:
    def __init__(self):
        self.indicators: dict[str, dict] = {}
        self._observations: dict[str, dict[int, dict]] = {}

    def add_indicator(self, indicator_id: str, name: str, unit: str,
                      provenance: str) -> dict:
        if not indicator_id or not name or not provenance:
            raise ValueError("indicator_id, name and provenance are required")
        if indicator_id in self.indicators:
            raise ValueError(f"indicator already registered: {indicator_id!r}")
        self.indicators[indicator_id] = {"indicator_id": indicator_id,
                                         "name": name, "unit": unit,
                                         "provenance": provenance}
        self._observations[indicator_id] = {}
        return dict(self.indicators[indicator_id])

    def record(self, indicator_id: str, year: int, value: float,
               source: str) -> dict:
        if indicator_id not in self.indicators:
            raise KeyError(f"unknown indicator {indicator_id!r}")
        if isinstance(year, bool) or not isinstance(year, int):
            raise TypeError("year must be an integer")
        if not source:
            raise ValueError("source/provenance required")
        if not math.isfinite(value):
            raise ValueError("value must be finite")
        year_map = self._observations[indicator_id]
        if year in year_map:
            raise ValueError("observation already exists for that year; "
                             "observations are immutable")
        rec = {"year": year, "value": float(value), "source": source}
        year_map[year] = rec
        return dict(rec)

    def series(self, indicator_id: str) -> list[dict]:
        if indicator_id not in self._observations:
            raise KeyError(f"unknown indicator {indicator_id!r}")
        return [dict(self._observations[indicator_id][y])
                for y in sorted(self._observations[indicator_id])]

    def trend(self, indicator_id: str) -> dict:
        if indicator_id not in self._observations:
            return {"status": "NOT_RUN", "reason": "indicator not found"}
        points = self.series(indicator_id)
        if len(points) < 2:
            return {"status": "NOT_RUN", "reason": "need >= 2 observations"}
        slopes = []
        for i in range(len(points)):
            for j in range(i + 1, len(points)):
                dx = points[j]["year"] - points[i]["year"]
                if dx:
                    slopes.append((points[j]["value"] - points[i]["value"]) / dx)
        if not slopes:
            return {"status": "NOT_RUN", "reason": "need distinct years"}
        return {"slope": float(median(slopes)), "n": len(points),
                "first_year": points[0]["year"],
                "last_year": points[-1]["year"],
                "note": "Theil-Sen robust slope; descriptive only, not a forecast"}

    def composite(self, year: int, weights: dict[str, float] | None = None) -> dict:
        weights = weights or {}
        components: dict[str, float] = {}
        used_weights: dict[str, float] = {}
        for indicator_id, year_map in self._observations.items():
            if year not in year_map:
                continue
            values = [rec["value"] for rec in year_map.values()]
            lo, hi = min(values), max(values)
            raw = year_map[year]["value"]
            norm = (raw - lo) / (hi - lo) if hi > lo else 0.5
            w = float(weights.get(indicator_id, 1.0))
            if not math.isfinite(w) or w < 0:
                raise ValueError("weights must be >= 0 and finite")
            if w == 0:
                continue
            components[indicator_id] = float(norm)
            used_weights[indicator_id] = w
        if not components:
            return {"year": year, "status": "NOT_RUN",
                    "reason": "no weighted observations for year"}
        total_w = sum(used_weights.values())
        if total_w == 0:
            return {"year": year, "status": "NOT_RUN",
                    "reason": "total weight is zero"}
        score = sum(components[k] * used_weights[k] for k in components) / total_w
        return {"year": year, "score": float(score),
                "components": components,
                "n_indicators": len(components),
                "note": ("descriptive min-max normalized composite within observed "
                         "range; not a prediction or causal claim")}

    def mann_kendall(self, indicator_id: str) -> dict:
        """Descriptive Mann-Kendall monotonic trend test (normal approx,
        tie-corrected variance). No causal or predictive claim."""
        if indicator_id not in self._observations:
            return {"status": "NOT_RUN", "reason": "indicator not found"}
        values = [p["value"] for p in self.series(indicator_id)]
        n = len(values)
        if n < 3:
            return {"status": "NOT_RUN", "reason": "need >= 3 observations"}
        s_stat = 0
        for i in range(n):
            for j in range(i + 1, n):
                if values[j] > values[i]:
                    s_stat += 1
                elif values[j] < values[i]:
                    s_stat -= 1
        tie_term = sum(t * (t - 1) * (2 * t + 5)
                       for t in Counter(values).values() if t > 1)
        var_s = (n * (n - 1) * (2 * n + 5) - tie_term) / 18.0
        if var_s > 0:
            if s_stat > 0:
                z = (s_stat - 1) / math.sqrt(var_s)
            elif s_stat < 0:
                z = (s_stat + 1) / math.sqrt(var_s)
            else:
                z = 0.0
            p_value = 2.0 * (1.0 - NormalDist().cdf(abs(z)))
        else:
            z, p_value = 0.0, 1.0
        tau = s_stat / (n * (n - 1) / 2.0)
        if p_value < 0.05 and s_stat > 0:
            trend = "increasing"
        elif p_value < 0.05 and s_stat < 0:
            trend = "decreasing"
        else:
            trend = "no trend"
        return {"status": "RUN", "S": s_stat, "tau": float(tau),
                "z": float(z), "p_value": float(p_value), "trend": trend,
                "n": n,
                "note": ("descriptive Mann-Kendall trend test (normal "
                         "approximation, tie-corrected); not causation or forecast")}

    def theil_sen_ci(self, indicator_id: str, n_boot: int = 500,
                     alpha: float = 0.05, seed: int = 0) -> dict:
        """Theil-Sen slope with seeded bootstrap confidence interval."""
        if indicator_id not in self._observations:
            return {"status": "NOT_RUN", "reason": "indicator not found"}
        points = self.series(indicator_id)
        n = len(points)
        if n < 2:
            return {"status": "NOT_RUN", "reason": "need >= 2 observations"}
        if n_boot < 1:
            raise ValueError("n_boot must be >= 1")
        if not 0 < alpha < 1:
            raise ValueError("alpha must be in (0, 1)")

        def slope_of(pts: list[dict]) -> float | None:
            slopes = []
            for i in range(len(pts)):
                for j in range(i + 1, len(pts)):
                    dx = pts[j]["year"] - pts[i]["year"]
                    if dx:
                        slopes.append((pts[j]["value"] - pts[i]["value"]) / dx)
            return float(median(slopes)) if slopes else None

        point = slope_of(points)
        if point is None:
            return {"status": "NOT_RUN", "reason": "need distinct years"}
        rng = np.random.default_rng(seed)
        boot = []
        for _ in range(n_boot):
            idx = rng.integers(0, n, size=n)
            sample = [points[int(i)] for i in idx]
            s = slope_of(sample)
            if s is not None:
                boot.append(s)
        if not boot:
            return {"status": "NOT_RUN", "reason": "no bootstrap slopes"}
        lo, hi = np.quantile(boot, [alpha / 2, 1 - alpha / 2])
        return {"status": "RUN", "slope": point,
                "ci_low": float(lo), "ci_high": float(hi),
                "alpha": alpha, "n_boot": n_boot, "n": n,
                "note": ("descriptive Theil-Sen slope + seeded bootstrap CI; "
                         "not a forecast")}

    def changepoint(self, indicator_id: str) -> dict:
        """Single mean-shift changepoint by maximum variance-reduction score."""
        if indicator_id not in self._observations:
            return {"status": "NOT_RUN", "reason": "indicator not found"}
        points = self.series(indicator_id)
        n = len(points)
        if n < 4:
            return {"status": "NOT_RUN", "reason": "need >= 4 observations"}
        values = np.asarray([p["value"] for p in points], dtype=float)
        best_k, best_score = 1, -1.0
        for k in range(1, n):
            left, right = values[:k], values[k:]
            score = (k * (n - k) / n) * (left.mean() - right.mean()) ** 2
            if score > best_score:
                best_k, best_score = k, float(score)
        return {"status": "RUN", "index": best_k,
                "year": points[best_k]["year"], "score": best_score,
                "mean_left": float(values[:best_k].mean()),
                "mean_right": float(values[best_k:].mean()),
                "n": n,
                "note": ("descriptive single mean-shift changepoint estimate; "
                         "not causal proof")}

    def composite_series(self, weights: dict[str, float] | None = None,
                         years: list[int] | None = None) -> dict:
        """Descriptive long-horizon composite series across years."""
        all_years = sorted({y for m in self._observations.values() for y in m})
        target = all_years if years is None else sorted(set(years))
        series = []
        for year in target:
            comp = self.composite(year, weights=weights)
            if comp.get("status") == "NOT_RUN":
                continue
            series.append({"year": year, "score": comp["score"],
                           "n_indicators": comp["n_indicators"],
                           "components": comp["components"]})
        return {"series": series,
                "note": ("descriptive long-horizon composite series; "
                         "not a forecast or causal claim")}

    def summary(self) -> dict:
        total_obs = sum(len(v) for v in self._observations.values())
        years = [y for m in self._observations.values() for y in m]
        return {"indicators": len(self.indicators),
                "observations": total_obs,
                "first_year": min(years) if years else None,
                "last_year": max(years) if years else None,
                "note": "descriptive observatory; operator-supplied series only"}

    # ------------------------------------------------------------ persistence
    def to_state(self) -> dict:
        return {
            "indicators": {k: dict(v) for k, v in self.indicators.items()},
            "observations": {
                k: {str(y): dict(rec) for y, rec in m.items()}
                for k, m in self._observations.items()},
        }

    @classmethod
    def from_state(cls, data: dict) -> CivilizationObservatory:
        obj = cls()
        indicators = data.get("indicators", {})
        if not isinstance(indicators, dict):
            raise TypeError("stored observatory indicators invalid")
        for k, ind in indicators.items():
            if not isinstance(ind, dict) or not ind.get("provenance"):
                raise ValueError("stored observatory indicator invalid")
            obj.indicators[k] = dict(ind)
            obj._observations[k] = {}
        observations = data.get("observations", {})
        for k, year_map in observations.items():
            if k not in obj.indicators:
                raise ValueError("stored observations reference unknown indicator")
            for year, rec in year_map.items():
                obj._observations[k][int(year)] = dict(rec)
        return obj
