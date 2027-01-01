"""NIRL World Model v1: full-covariance linear-Gaussian Kalman filter with
hash-chained provenance history.

Scope: exact linear-Gaussian filtering with full covariance (unlike the
v0 diagonal tracker): predict with F/Q, observe with H/R using the Joseph
form for numerical stability. Assumes linear dynamics and Gaussian noise; it
is a state estimator, NOT a general predictive world simulator. Every
mutation requires provenance and is appended to a SHA-256 hash chain.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid

import numpy as np


class KalmanFilter:
    def __init__(self, states: list[str], mean: list[float],
                 covariance: list[list[float]], provenance: str,
                 name: str = "kalman", model_id: str | None = None):
        if not states or len(set(states)) != len(states):
            raise ValueError("states must be a non-empty unique list")
        if not provenance:
            raise ValueError("provenance required")
        self.model_id = model_id or f"KFM-{uuid.uuid4().hex[:12]}"
        self.name = name
        self.states = list(states)
        n = len(self.states)
        self.mean = self._vector(mean, n, "mean")
        self.cov = self._matrix(covariance, n, n, "covariance", positive_definite=True)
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
            if positive_definite:
                if float(np.min(eig)) <= 0:
                    raise ValueError(f"{label} must be positive definite")
            elif float(np.min(eig)) < -1e-9:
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
    def predict(self, F, Q=None, provenance: str = "") -> dict:
        if not provenance:
            raise ValueError("provenance required")
        n = len(self.states)
        Fm = self._matrix(F, n, n, "F", symmetric=False)
        Qm = (np.zeros((n, n)) if Q is None
              else self._matrix(Q, n, n, "Q"))
        new_mean = Fm @ self.mean
        new_cov = Fm @ self.cov @ Fm.T + Qm
        new_cov = (new_cov + new_cov.T) / 2.0
        self.mean, self.cov = new_mean, new_cov
        self._record("predict", {"F": Fm.tolist(), "Q": Qm.tolist(),
                                 "new_mean": self.mean.tolist(),
                                 "new_covariance": self.cov.tolist(),
                                 "provenance": provenance})
        return self.snapshot()

    def observe(self, H, z, R, provenance: str = "") -> dict:
        if not provenance:
            raise ValueError("provenance required")
        n = len(self.states)
        Hm = np.asarray(H, dtype=float)
        if Hm.ndim != 2 or Hm.shape[1] != n or Hm.shape[0] < 1:
            raise ValueError(f"H must be m x {n} with m >= 1")
        m = Hm.shape[0]
        zm = self._vector(z, m, "z")
        Rm = self._matrix(R, m, m, "R", positive_definite=True)
        S = Hm @ self.cov @ Hm.T + Rm
        try:
            K = self.cov @ Hm.T @ np.linalg.inv(S)
        except np.linalg.LinAlgError as exc:
            raise ValueError(f"innovation covariance not invertible: {exc}") from exc
        innovation = zm - Hm @ self.mean
        self.mean = self.mean + K @ innovation
        I = np.eye(n)
        IKH = I - K @ Hm
        new_cov = IKH @ self.cov @ IKH.T + K @ Rm @ K.T  # Joseph form
        new_cov = (new_cov + new_cov.T) / 2.0
        if np.linalg.eigvalsh(new_cov).min() < -1e-9:
            raise ValueError("posterior covariance became non-PSD")
        self.cov = new_cov
        self._record("observe", {"H": Hm.tolist(), "z": zm.tolist(),
                                 "R": Rm.tolist(),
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
            "note": ("full-covariance linear-Gaussian Kalman filter (Joseph "
                     "form); linear/Gaussian assumptions; not a general "
                     "predictive world simulator"),
        }

    # ------------------------------------------------------------ persistence
    def to_state(self) -> dict:
        return {"model_id": self.model_id, "name": self.name,
                "states": list(self.states),
                "mean": self.mean.tolist(), "covariance": self.cov.tolist(),
                "history": [dict(e) for e in self._history]}

    @classmethod
    def from_state(cls, data: dict) -> KalmanFilter:
        obj = cls.__new__(cls)
        states = data["states"]
        if not states or len(set(states)) != len(states):
            raise ValueError("stored kalman states invalid")
        obj.model_id = data["model_id"]
        obj.name = data["name"]
        obj.states = list(states)
        n = len(states)
        obj.mean = cls._vector(data["mean"], n, "mean")
        obj.cov = cls._matrix(data["covariance"], n, n, "covariance",
                              positive_definite=True)
        obj._history = [dict(e) for e in data.get("history", [])]
        if not obj.verify_history():
            raise ValueError("stored kalman history hash chain invalid")
        return obj

def smooth_trajectory(mean, covariance, steps) -> dict:
    """Rauch-Tung-Striebel linear-Gaussian smoother over a step sequence.

    Each step: predict x_t = F x_{t-1} + w (Q), observe z_t = H x_t + v (R),
    filter forward then smooth backward from all observations. Scope: linear
    dynamics + Gaussian noise, full covariance; state estimator, NOT a
    general predictive world simulator. Missing/invalid data raises ValueError.
    """
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list")
    m0_list = list(mean) if isinstance(mean, (list, tuple, np.ndarray)) else []
    if not m0_list:
        raise ValueError("mean must be a non-empty vector")
    n = len(m0_list)
    m = KalmanFilter._vector(mean, n, "mean")
    P = KalmanFilter._matrix(covariance, n, n, "covariance",
                             positive_definite=True)
    T = len(steps)
    filtered_m = [m.copy()]
    filtered_P = [P.copy()]
    pred_m = [np.zeros(n) for _ in range(T + 1)]
    pred_P = [np.zeros((n, n)) for _ in range(T + 1)]
    Fs = [np.eye(n) for _ in range(T + 1)]
    I = np.eye(n)
    for t, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            raise TypeError(f"step {t} must be an object")
        for key in ("F", "Q", "H", "z", "R"):
            if key not in step:
                raise ValueError(f"step {t} missing {key}")
        F = KalmanFilter._matrix(step["F"], n, n, f"step {t} F",
                                 symmetric=False)
        Q = KalmanFilter._matrix(step["Q"], n, n, f"step {t} Q")
        Hm = np.asarray(step["H"], dtype=float)
        if Hm.ndim != 2 or Hm.shape[1] != n or Hm.shape[0] < 1:
            raise ValueError(f"step {t} H must be m x {n} with m >= 1")
        if not np.all(np.isfinite(Hm)):
            raise ValueError(f"step {t} H must be finite")
        mm = Hm.shape[0]
        zm = KalmanFilter._vector(step["z"], mm, f"step {t} z")
        Rm = KalmanFilter._matrix(step["R"], mm, mm, f"step {t} R",
                                  positive_definite=True)
        m_pred = F @ filtered_m[-1]
        P_pred = F @ filtered_P[-1] @ F.T + Q
        P_pred = (P_pred + P_pred.T) / 2.0
        pred_m[t] = m_pred
        pred_P[t] = P_pred
        Fs[t] = F
        S = Hm @ P_pred @ Hm.T + Rm
        try:
            K = P_pred @ Hm.T @ np.linalg.inv(S)
        except np.linalg.LinAlgError as exc:
            raise ValueError(f"step {t}: innovation covariance not invertible") from exc
        innovation = zm - Hm @ m_pred
        m_filt = m_pred + K @ innovation
        IKH = I - K @ Hm
        P_filt = IKH @ P_pred @ IKH.T + K @ Rm @ K.T
        P_filt = (P_filt + P_filt.T) / 2.0
        if float(np.linalg.eigvalsh(P_filt).min()) < -1e-9:
            raise ValueError(f"step {t}: posterior covariance became non-PSD")
        filtered_m.append(m_filt)
        filtered_P.append(P_filt)

    smoothed_m = [np.zeros(n) for _ in range(T + 1)]
    smoothed_P = [np.zeros((n, n)) for _ in range(T + 1)]
    smoothed_m[T] = filtered_m[T]
    smoothed_P[T] = filtered_P[T]
    for t in range(T - 1, -1, -1):
        F_next = Fs[t + 1]
        C = filtered_P[t] @ F_next.T @ np.linalg.pinv(pred_P[t + 1])
        smoothed_m[t] = filtered_m[t] + C @ (smoothed_m[t + 1] - pred_m[t + 1])
        P_s = (filtered_P[t]
               + C @ (smoothed_P[t + 1] - pred_P[t + 1]) @ C.T)
        smoothed_P[t] = (P_s + P_s.T) / 2.0

    def point(t, m_vec, P_mat):
        diag = np.clip(np.diag(P_mat), 0.0, None)
        return {"t": t, "mean": [float(v) for v in m_vec],
                "covariance": P_mat.tolist(),
                "uncertainty": [float(math.sqrt(v)) for v in diag]}

    return {
        "n_steps": T,
        "filtered": [point(t, filtered_m[t], filtered_P[t])
                     for t in range(T + 1)],
        "smoothed": [point(t, smoothed_m[t], smoothed_P[t])
                     for t in range(T + 1)],
        "note": ("RTS linear-Gaussian smoother; linear/Gaussian assumptions; "
                 "descriptive state estimate, not a predictive world simulator"),
    }
