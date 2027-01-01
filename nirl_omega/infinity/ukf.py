"""Unscented Kalman Filter (UKF) with deterministic sigma points and
hash-chained provenance history.

Scope: unscented transform for nonlinear f/h (no Jacobians required), full
covariance, Joseph-free standard UKF covariance update with PSD checks.
It is a state estimator, NOT a general predictive world simulator.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid

import numpy as np


class UnscentedKalmanFilter:
    def __init__(self, states: list[str], mean, covariance, provenance: str,
                 name: str = "ukf", model_id: str | None = None,
                 alpha: float = 0.1, beta: float = 2.0,
                 kappa: float = 0.0):
        if not states or len(set(states)) != len(states):
            raise ValueError("states must be a non-empty unique list")
        if not provenance:
            raise ValueError("provenance required")
        self.model_id = model_id or f"UKF-{uuid.uuid4().hex[:12]}"
        self.name = name
        self.states = list(states)
        n = len(self.states)
        self.mean = self._vector(mean, n, "mean")
        self.cov = self._matrix(covariance, n, n, "covariance",
                                positive_definite=True)
        self._init_weights(alpha, beta, kappa)
        self._history: list[dict] = []
        self._record("init", {"mean": self.mean.tolist(),
                              "covariance": self.cov.tolist(),
                              "provenance": provenance})

    # ------------------------------------------------------------ params
    def _init_weights(self, alpha, beta, kappa) -> None:
        for value, label in ((alpha, "alpha"), (beta, "beta"), (kappa, "kappa")):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{label} must be a number")
            if not math.isfinite(float(value)):
                raise ValueError(f"{label} must be finite")
        if alpha <= 0:
            raise ValueError("alpha must be in (0, 1]")
        if beta < 0:
            raise ValueError("beta must be >= 0")
        n = len(self.states)
        lam = alpha ** 2 * (n + kappa) - n
        scale = math.sqrt(n + lam)
        if scale == 0 or not math.isfinite(scale):
            raise ValueError("unscented scaling parameter is zero/invalid")
        self.alpha, self.beta, self.kappa = float(alpha), float(beta), float(kappa)
        self._lambda = lam
        self._scale = scale
        wm = np.full(2 * n + 1, 0.5 / (n + lam))
        wc = np.full(2 * n + 1, 0.5 / (n + lam))
        wm[0] = lam / (n + lam)
        wc[0] = wm[0] + (1 - alpha ** 2 + beta)
        self._wm, self._wc = wm, wc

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

    # ------------------------------------------------------------ sigma
    def _sigma_points(self, mean: np.ndarray, cov: np.ndarray) -> np.ndarray:
        try:
            L = np.linalg.cholesky(cov)
        except np.linalg.LinAlgError as exc:
            raise ValueError("covariance not positive definite for Cholesky") from exc
        pts = [mean]
        for i in range(len(mean)):
            col = L[:, i] * self._scale
            pts.append(mean + col)
            pts.append(mean - col)
        return np.asarray(pts)

    # ------------------------------------------------------------ filter ops
    def predict(self, f, Q=None, provenance: str = "") -> dict:
        if not provenance:
            raise ValueError("provenance required")
        if not callable(f):
            raise TypeError("f must be callable")
        n = len(self.states)
        Qm = (np.zeros((n, n)) if Q is None else self._matrix(Q, n, n, "Q"))
        pts = self._sigma_points(self.mean, self.cov)
        propagated = np.asarray([self._vector(f(p), n, "f(sigma)") for p in pts])
        new_mean = self._wm @ propagated
        new_cov = np.zeros((n, n))
        for i in range(propagated.shape[0]):
            d = propagated[i] - new_mean
            new_cov += self._wc[i] * np.outer(d, d)
        new_cov = new_cov + Qm
        new_cov = (new_cov + new_cov.T) / 2.0
        if float(np.linalg.eigvalsh(new_cov).min()) < -1e-7:
            raise ValueError("predicted covariance became non-PSD")
        self.mean, self.cov = new_mean, new_cov
        self._record("predict", {"Q": Qm.tolist(),
                                 "predicted_mean": self.mean.tolist(),
                                 "new_covariance": self.cov.tolist(),
                                 "provenance": provenance})
        return self.snapshot()

    def observe(self, h, z, R, provenance: str = "") -> dict:
        if not provenance:
            raise ValueError("provenance required")
        if not callable(h):
            raise TypeError("h must be callable")
        n = len(self.states)
        pts = self._sigma_points(self.mean, self.cov)
        raw = [np.asarray(h(p), dtype=float) for p in pts]
        if raw[0].ndim != 1 or raw[0].size < 1 or not np.all(np.isfinite(raw[0])):
            raise ValueError("h must return a finite non-empty 1-D measurement")
        m = raw[0].size
        for out in raw:
            if out.shape != (m,) or not np.all(np.isfinite(out)):
                raise ValueError("h returned inconsistent/non-finite measurement")
        Z = np.asarray(raw)
        zm = self._vector(z, m, "z")
        Rm = self._matrix(R, m, m, "R", positive_definite=True)
        z_mean = self._wm @ Z
        S = np.zeros((m, m))
        Pxz = np.zeros((n, m))
        for i in range(Z.shape[0]):
            dz = Z[i] - z_mean
            dx = pts[i] - self.mean
            S += self._wc[i] * np.outer(dz, dz)
            Pxz += self._wc[i] * np.outer(dx, dz)
        S = S + Rm
        S = (S + S.T) / 2.0
        try:
            K = Pxz @ np.linalg.inv(S)
        except np.linalg.LinAlgError as exc:
            raise ValueError(f"innovation covariance not invertible: {exc}") from exc
        self.mean = self.mean + K @ (zm - z_mean)
        new_cov = self.cov - K @ S @ K.T
        new_cov = (new_cov + new_cov.T) / 2.0
        if float(np.linalg.eigvalsh(new_cov).min()) < -1e-7:
            raise ValueError("posterior covariance became non-PSD")
        self.cov = new_cov
        self._record("observe", {"z": zm.tolist(), "R": Rm.tolist(),
                                 "z_mean": z_mean.tolist(),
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
            "parameters": {"alpha": self.alpha, "beta": self.beta,
                           "kappa": self.kappa},
            "history_entries": len(self._history),
            "history_valid": self.verify_history(),
            "note": ("UKF uses deterministic sigma points (unscented "
                     "transform, no Jacobian linearization); state estimator, "
                     "not a predictive world simulator"),
        }

    # ------------------------------------------------------------ persistence
    def to_state(self) -> dict:
        return {"model_id": self.model_id, "name": self.name,
                "states": list(self.states),
                "mean": self.mean.tolist(), "covariance": self.cov.tolist(),
                "alpha": self.alpha, "beta": self.beta, "kappa": self.kappa,
                "history": [dict(e) for e in self._history]}

    @classmethod
    def from_state(cls, data: dict) -> UnscentedKalmanFilter:
        obj = cls.__new__(cls)
        states = data["states"]
        if not states or len(set(states)) != len(states):
            raise ValueError("stored UKF states invalid")
        obj.model_id = data["model_id"]
        obj.name = data["name"]
        obj.states = list(states)
        n = len(states)
        obj.mean = cls._vector(data["mean"], n, "mean")
        obj.cov = cls._matrix(data["covariance"], n, n, "covariance",
                              positive_definite=True)
        obj._history = [dict(e) for e in data.get("history", [])]
        obj._init_weights(data.get("alpha", 0.1), data.get("beta", 2.0),
                          data.get("kappa", 0.0))
        if not obj.verify_history():
            raise ValueError("stored UKF history hash chain invalid")
        return obj
