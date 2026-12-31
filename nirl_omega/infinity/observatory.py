"""NIRL Civilization Observatory v0: longitudinal indicator registry with
immutable observations, robust descriptive trend and normalized composite.

Honest scope: descriptive statistics over operator-supplied series with
provenance. Not a predictive model, not a causal claim, and no synthetic
observations are generated here. Missing data is simply absent; composite is
NOT_RUN when no indicator has an observation for the requested year.
"""
from __future__ import annotations

import math
from statistics import median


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
