"""Extended Kalman Filter (EKF) with full covariance and hash-chained
provenance history.

Scope: first-order linearization of user-supplied callables f (dynamics) and
h (measurement) via their Jacobians F_jacobian/H_jacobian; linear-Gaussian
approximation, Joseph form update. It is a state estimator, NOT a general
predictive world simulator.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid

import numpy as np


class ExtendedKalmanFilter:
    def __init__(self, states: list[str], mean, covariance,
                 provenance: str, name: str = "ekf",
                 model_id: str | None = None):
        if not states or len(set(states)) != len(states):
            raise ValueError("states must be a non-empty unique list")
        if not provenance:
            raise ValueError("provenance required")
        self.model_id = model_id or f"EKF-{uuid.uuid4().hex[:12]}"
        self.name = name
        self.states = list(states)
        n = len(self.states)
        self.mean = self._vector(mean, n, "mean")
        self.cov = self._matrix(covariance, n, n, "covariance",
                                positive_definite=True)
        self._history: list[dict] = []
        self._record("init", {"mean": self.mean.tolist(),
                              "covariance": self.cov.tolist(),
                              "provenance": provenance})

    # ------------------------------------------------------------ validation
    @staticmethod
    def _vector(value, size: int, label: str) -> np.ndarray:
        arr = np.asarray(value, dtype=float)
        if arr.shape != (size,):
            raise ValueError(f"{label} must have length {size}")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"{label} must be finite")
        return arr.copy()

    @staticmethod
    def _matrix(value, rows: int, cols: int, label: str,
                positive_definite: bool = False,
                symmetric: bool = True) -> np.ndarray:
        arr = np.asarray(value, dtype=float)
        if arr.shape != (rows, cols):
            raise ValueError(f"{label} must be {rows}x{cols}")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"{label} must be finite")
        if symmetric:
            if not np.allclose(arr, arr.T, atol=1e-9):
                raise ValueError(f"{label} must be symmetric")
            eig = np.linalg.eigvalsh(arr)
            if positive_definite and float(np.min(eig)) <= 0:
                raise ValueError(f"{label} must be positive definite")
            if not positive_definite and float(np.min(eig)) < -1e-9:
                raise ValueError(f"{label} must be positive semidefinite")
        return arr.copy()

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

    # ------------------------------------------------------------ filter ops
    def predict(self, f, F_jacobian, Q=None, provenance: str = "") -> dict:
        if not provenance:
            raise ValueError("provenance required")
        if not callable(f) or not callable(F_jacobian):
            raise TypeError("f and F_jacobian must be callable")
        n = len(self.states)
        state = self.mean.copy()
        pred = self._vector(f(state), n, "f(mean)")
        Fm = self._matrix(F_jacobian(state), n, n, "F_jacobian",
                          symmetric=False)
        Qm = (np.zeros((n, n)) if Q is None else self._matrix(Q, n, n, "Q"))
        new_cov = Fm @ self.cov @ Fm.T + Qm
        new_cov = (new_cov + new_cov.T) / 2.0
        self.mean, self.cov = pred, new_cov
        self._record("predict", {"predicted_mean": self.mean.tolist(),
                                 "F": Fm.tolist(), "Q": Qm.tolist(),
                                 "new_covariance": self.cov.tolist(),
                                 "provenance": provenance})
        return self.snapshot()

    def observe(self, h, H_jacobian, z, R, provenance: str = "") -> dict:
        if not provenance:
            raise ValueError("provenance required")
        if not callable(h) or not callable(H_jacobian):
            raise TypeError("h and H_jacobian must be callable")
        n = len(self.states)
        state = self.mean.copy()
        Hm = np.asarray(H_jacobian(state), dtype=float)
        if Hm.ndim != 2 or Hm.shape[1] != n or Hm.shape[0] < 1:
            raise ValueError(f"H_jacobian must be m x {n} with m >= 1")
        if not np.all(np.isfinite(Hm)):
            raise ValueError("H_jacobian must be finite")
        m = Hm.shape[0]
        hz = self._vector(h(state), m, "h(mean)")
        zm = self._vector(z, m, "z")
        Rm = self._matrix(R, m, m, "R", positive_definite=True)
        S = Hm @ self.cov @ Hm.T + Rm
        try:
            K = self.cov @ Hm.T @ np.linalg.inv(S)
        except np.linalg.LinAlgError as exc:
            raise ValueError(f"innovation covariance not invertible: {exc}") from exc
        innovation = zm - hz
        self.mean = self.mean + K @ innovation
        I = np.eye(n)
        IKH = I - K @ Hm
        new_cov = IKH @ self.cov @ IKH.T + K @ Rm @ K.T  # Joseph form
        new_cov = (new_cov + new_cov.T) / 2.0
        if float(np.linalg.eigvalsh(new_cov).min()) < -1e-9:
            raise ValueError("posterior covariance became non-PSD")
        self.cov = new_cov
        self._record("observe", {"H": Hm.tolist(), "h_mean": hz.tolist(),
                                 "z": zm.tolist(), "R": Rm.tolist(),
                                 "new_mean": self.mean.tolist(),
                                 "new_covariance": self.cov.tolist(),
                                 "provenance": provenance})
        return self.snapshot()

    # ------------------------------------------------------------ read ops
    def uncertainty(self) -> dict[str, float]:
        diag = np.clip(np.diag(self.cov), 0.0, None)
        return {s: math.sqrt(float(diag[i])) for i, s in enumerate(self.states)}

    def snapshot(self) -> dict:
        return {
            "model_id": self.model_id, "name": self.name,
            "states": list(self.states),
            "mean": {s: float(self.mean[i]) for i, s in enumerate(self.states)},
            "covariance": self.cov.tolist(),
            "uncertainty": self.uncertainty(),
            "history_entries": len(self._history),
            "history_valid": self.verify_history(),
            "note": ("EKF linearizes nonlinear models (first-order "
                     "linearization, Gaussian approximation, Joseph form); "
                     "not a general predictive world simulator"),
        }

    # ------------------------------------------------------------ persistence
    def to_state(self) -> dict:
        return {"model_id": self.model_id, "name": self.name,
                "states": list(self.states),
                "mean": self.mean.tolist(), "covariance": self.cov.tolist(),
                "history": [dict(e) for e in self._history]}

    @classmethod
    def from_state(cls, data: dict) -> ExtendedKalmanFilter:
        obj = cls.__new__(cls)
        states = data["states"]
        if not states or len(set(states)) != len(states):
            raise ValueError("stored EKF states invalid")
        obj.model_id = data["model_id"]
        obj.name = data["name"]
        obj.states = list(states)
        n = len(states)
        obj.mean = cls._vector(data["mean"], n, "mean")
        obj.cov = cls._matrix(data["covariance"], n, n, "covariance",
                              positive_definite=True)
        obj._history = [dict(e) for e in data.get("history", [])]
        if not obj.verify_history():
            raise ValueError("stored EKF history hash chain invalid")
        return obj
