"""NIRL World Model v0: diagonal-Gaussian belief tracker with hash-chained
provenance history.

Honest scope: this is a small state estimator (per-variable Gaussian mean and
variance, linear transitions, diagonal/no cross-correlation covariance). It is
NOT a predictive world simulator, NOT a neural world model, and makes no
claims about reality. Every mutation requires provenance and is recorded in an
append-only hash chain that ``verify_history()`` can check.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid


class WorldModel:
    def __init__(self, name: str):
        if not name or not isinstance(name, str):
            raise ValueError("world model name required")
        self.model_id = f"WM-{uuid.uuid4().hex[:12]}"
        self.name = name
        self.mean: dict[str, float] = {}
        self.var: dict[str, float] = {}
        self._history: list[dict] = []

    # ------------------------------------------------------------ history
    def _record(self, event: str, payload: dict) -> None:
        prev = self._history[-1]["hash"] if self._history else "GENESIS"
        body = json.dumps({"prev": prev, "event": event, "payload": payload},
                          sort_keys=True, separators=(",", ":"))
        self._history.append({
            "event": event, "payload": payload, "prev": prev,
            "hash": hashlib.sha256(body.encode()).hexdigest(),
        })

    def verify_history(self) -> bool:
        for i, entry in enumerate(self._history):
            prev = self._history[i - 1]["hash"] if i else "GENESIS"
            if entry.get("prev") != prev:
                return False
            body = json.dumps({"prev": prev, "event": entry.get("event"),
                               "payload": entry.get("payload")},
                              sort_keys=True, separators=(",", ":"))
            if hashlib.sha256(body.encode()).hexdigest() != entry.get("hash"):
                return False
        return True

    # ------------------------------------------------------------ belief ops
    def set_state(self, name: str, mean: float, variance: float,
                  provenance: str) -> None:
        if not name:
            raise ValueError("state name required")
        if not provenance:
            raise ValueError("provenance required")
        if not math.isfinite(mean):
            raise ValueError("mean must be finite")
        if not math.isfinite(variance) or variance <= 0:
            raise ValueError("variance must be > 0 and finite")
        self.mean[name] = float(mean)
        self.var[name] = float(variance)
        self._record("set_state", {"name": name, "mean": float(mean),
                                   "variance": float(variance),
                                   "provenance": provenance})

    def observe(self, name: str, value: float, observation_variance: float,
                provenance: str) -> None:
        """Gaussian Bayesian update with the given observation variance."""
        if name not in self.mean:
            raise ValueError(f"unknown state {name!r}")
        if not provenance:
            raise ValueError("provenance required")
        if not math.isfinite(value):
            raise ValueError("observation value must be finite")
        if not math.isfinite(observation_variance) or observation_variance <= 0:
            raise ValueError("observation_variance must be > 0 and finite")
        prior_var = self.var[name]
        prior_mean = self.mean[name]
        info_prior = 1.0 / prior_var
        info_obs = 1.0 / observation_variance
        new_var = 1.0 / (info_prior + info_obs)
        new_mean = (prior_mean * info_prior + value * info_obs) * new_var
        self.mean[name] = float(new_mean)
        self.var[name] = float(new_var)
        self._record("observe", {"name": name, "value": float(value),
                                 "observation_variance": float(observation_variance),
                                 "new_mean": float(new_mean),
                                 "new_variance": float(new_var),
                                 "provenance": provenance})

    def predict(self, transition: dict[str, dict[str, float]],
                process_noise: dict[str, float] | None = None,
                provenance: str = "") -> None:
        """One linear-Gaussian prediction step (diagonal covariance).

        ``transition[target]`` maps source names to coefficients:
        new_mean[target] = sum_j c_j * mean[source_j].
        new_var[target] = sum_j c_j^2 * var[source_j] + noise[target]
        (cross-covariances are deliberately ignored and labelled so).
        """
        if not provenance:
            raise ValueError("provenance required")
        noise = process_noise or {}
        for target, coeffs in transition.items():
            if (not target or target not in self.mean
                    or not isinstance(coeffs, dict)):
                raise ValueError("transition must map known target -> {source: coefficient}")
            for src, coef in coeffs.items():
                if src not in self.mean:
                    raise ValueError(f"unknown source state {src!r}")
                if not math.isfinite(coef):
                    raise ValueError("transition coefficients must be finite")
            n = noise.get(target, 0.0)
            if not math.isfinite(n) or n < 0:
                raise ValueError("process_noise must be >= 0 and finite")
        new_mean: dict[str, float] = {}
        new_var: dict[str, float] = {}
        for target, coeffs in transition.items():
            if not coeffs:
                continue
            new_mean[target] = float(sum(c * self.mean[s] for s, c in coeffs.items()))
            new_var[target] = float(
                sum(c * c * self.var[s] for s, c in coeffs.items())
                + noise.get(target, 0.0))
        if not new_mean:
            raise ValueError("transition has no coefficients")
        self.mean.update(new_mean)
        self.var.update(new_var)
        self._record("predict", {"transition": transition,
                                 "process_noise": noise,
                                 "new_mean": new_mean, "new_variance": new_var,
                                 "provenance": provenance})

    # ------------------------------------------------------------ read ops
    def uncertainty(self) -> dict[str, float]:
        return {k: math.sqrt(v) for k, v in self.var.items()}

    def snapshot(self) -> dict:
        return {
            "model_id": self.model_id, "name": self.name,
            "mean": dict(self.mean), "variance": dict(self.var),
            "uncertainty": self.uncertainty(),
            "history_entries": len(self._history),
            "history_valid": self.verify_history(),
            "note": ("diagonal Gaussian belief tracker; linear transitions; "
                     "no cross-correlation; not a predictive world simulator"),
        }

    # ------------------------------------------------------------ persistence
    def to_state(self) -> dict:
        return {"model_id": self.model_id, "name": self.name,
                "mean": dict(self.mean), "var": dict(self.var),
                "history": [dict(e) for e in self._history]}

    @classmethod
    def from_state(cls, data: dict) -> WorldModel:
        obj = cls.__new__(cls)
        obj.model_id = data["model_id"]
        obj.name = data["name"]
        obj.mean = {k: float(v) for k, v in data["mean"].items()}
        obj.var = {k: float(v) for k, v in data["var"].items()}
        if set(obj.mean) != set(obj.var):
            raise ValueError("stored world model mean/var states mismatch")
        obj._history = [dict(e) for e in data.get("history", [])]
        if not obj.verify_history():
            raise ValueError("stored world model history hash chain invalid")
        return obj
