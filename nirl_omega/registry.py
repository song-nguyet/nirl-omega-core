"""Research Registry: stable IDs, searchable entities, append-only audit.

Tracks institutes, projects, researchers, agents, hypotheses, experiments,
datasets, models, evidence, reviews and releases. IDs are deterministic
hashes of (entity_type, name) unless an explicit ID is supplied, so the same
entity re-registered under the same name collides loudly instead of silently
duplicating. Every mutation appends to an audit history that is only ever
handed out as copies; there is no API to edit or delete audit entries.
"""
from __future__ import annotations

import copy
import hashlib
import time

from .institutes import INSTITUTES

ENTITY_TYPES = ("institute", "project", "researcher", "agent", "hypothesis",
                "experiment", "dataset", "model", "evidence", "review",
                "release")

_PREFIX = {t: t[:4] for t in ENTITY_TYPES}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def stable_id(entity_type: str, name: str) -> str:
    digest = hashlib.sha256(f"{entity_type}|{name}".encode()).hexdigest()[:12]
    return f"{_PREFIX[entity_type]}-{digest}"


class ResearchRegistry:
    def __init__(self) -> None:
        self._entities: dict[str, dict] = {}
        self._audit: list[dict] = []

    # -- audit -----------------------------------------------------------
    def _record(self, action: str, entity_id: str, actor: str, detail: str) -> None:
        self._audit.append({
            "seq": len(self._audit) + 1, "action": action,
            "entity_id": entity_id, "actor": actor, "detail": detail,
            "recorded_at": _now(),
        })

    def audit_history(self, entity_id: str | None = None) -> list[dict]:
        """Append-only audit trail (copies; mutating them changes nothing)."""
        entries = self._audit if entity_id is None else \
            [e for e in self._audit if e["entity_id"] == entity_id]
        return copy.deepcopy(entries)

    # -- entities ----------------------------------------------------------
    def register(self, entity_type: str, name: str,
                 metadata: dict | None = None, entity_id: str | None = None,
                 actor: str = "") -> dict:
        if entity_type not in ENTITY_TYPES:
            raise ValueError(f"unknown entity_type {entity_type!r}; "
                             f"known: {list(ENTITY_TYPES)}")
        if not str(name or "").strip():
            raise ValueError("name is required")
        eid = entity_id or stable_id(entity_type, name)
        if eid in self._entities:
            raise ValueError(f"duplicate entity id {eid}")
        entity = {"entity_id": eid, "entity_type": entity_type, "name": name,
                  "metadata": copy.deepcopy(metadata or {}),
                  "status": "registered", "registered_at": _now()}
        self._entities[eid] = entity
        self._record("register", eid, actor, f"{entity_type}: {name}")
        return copy.deepcopy(entity)

    def get(self, entity_id: str) -> dict:
        try:
            return copy.deepcopy(self._entities[entity_id])
        except KeyError:
            raise KeyError(f"unknown entity {entity_id}") from None

    def update_status(self, entity_id: str, status: str, actor: str = "",
                      detail: str = "") -> dict:
        if entity_id not in self._entities:
            raise KeyError(f"unknown entity {entity_id}")
        if not str(status or "").strip():
            raise ValueError("status is required")
        self._entities[entity_id]["status"] = status
        self._record("update_status", entity_id, actor,
                     detail or f"status -> {status}")
        return self.get(entity_id)

    def list_by_type(self, entity_type: str) -> list[dict]:
        if entity_type not in ENTITY_TYPES:
            raise ValueError(f"unknown entity_type {entity_type!r}")
        return [copy.deepcopy(e) for e in self._entities.values()
                if e["entity_type"] == entity_type]

    def search(self, query: str, entity_type: str | None = None) -> list[dict]:
        """Case-insensitive substring search over id, type, name, status
        and metadata values."""
        if entity_type is not None and entity_type not in ENTITY_TYPES:
            raise ValueError(f"unknown entity_type {entity_type!r}")
        q = str(query or "").strip().lower()
        results = []
        for entity in self._entities.values():
            if entity_type and entity["entity_type"] != entity_type:
                continue
            haystack = " ".join([
                entity["entity_id"], entity["entity_type"], entity["name"],
                entity["status"],
                " ".join(str(v) for v in entity["metadata"].values()),
            ]).lower()
            if not q or q in haystack:
                results.append(copy.deepcopy(entity))
        return results

    def summary(self) -> dict:
        return {"total": len(self._entities),
                "by_type": {t: len(self.list_by_type(t)) for t in ENTITY_TYPES},
                "audit_entries": len(self._audit)}

    def register_institutes(self, actor: str = "") -> list[dict]:
        """Seed the registry with the institute plugins from institutes.py,
        keeping their canonical ids."""
        seeded = []
        for inst in INSTITUTES:
            if inst["id"] in self._entities:
                continue
            seeded.append(self.register(
                "institute", inst["name"], entity_id=inst["id"], actor=actor,
                metadata={"scope": inst["scope"],
                          "execution_capability": inst["execution_capability"],
                          "target_scale": inst["target_scale"]}))
        return seeded
