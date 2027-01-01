"""Durable Knowledge Fabric / Scientific Memory storage (G0-4).

SQLite (stdlib) persistent store with:
- versioned schema migrations recorded in schema_migrations
- WAL journaling, integrity_check
- optimistic-concurrency conflict resolution (expected_version)
- full version history (every mutation appends a history row; nothing is
  silently overwritten)
- provenance required on every record
- backup via the SQLite backup API + restore with integrity verification
- JSON export/import with SHA-256 checksum

Honest scope: single-node SQLite. Not a distributed/graph database.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import time
from pathlib import Path

SCHEMA_VERSION = 2
_MIGRATIONS = [(1, """
CREATE TABLE IF NOT EXISTS fabric_nodes (
    node_id TEXT PRIMARY KEY, kind TEXT NOT NULL, text TEXT NOT NULL,
    provenance TEXT NOT NULL, uncertainty TEXT DEFAULT 'unspecified',
    version INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS fabric_edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT, src TEXT NOT NULL, dst TEXT NOT NULL,
    relation TEXT NOT NULL, provenance TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS memory_records (
    record_id TEXT PRIMARY KEY, category TEXT NOT NULL, text TEXT NOT NULL,
    attribution TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, entity TEXT NOT NULL,
    entity_id TEXT NOT NULL, version INTEGER NOT NULL, event TEXT NOT NULL,
    payload TEXT NOT NULL, actor TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_history_entity ON history(entity, entity_id);
CREATE INDEX IF NOT EXISTS idx_edges_src ON fabric_edges(src);
"""), (2, """
CREATE TABLE IF NOT EXISTS runtime_state (
    namespace TEXT NOT NULL, item_id TEXT NOT NULL, payload TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL,
    PRIMARY KEY (namespace, item_id));
CREATE INDEX IF NOT EXISTS idx_runtime_state_ns ON runtime_state(namespace);
""")]


class ConflictError(ValueError):
    """Optimistic-concurrency conflict: record changed since it was read."""


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class DurableStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: the API creates stores at app startup and
        # serves sync endpoints from worker threads. SQLite serializes access
        # internally; writes go through single short transactions.
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def _migrate(self):
        self.conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations "
                          "(version INTEGER PRIMARY KEY, applied_at TEXT)")
        applied = {r[0] for r in self.conn.execute(
            "SELECT version FROM schema_migrations")}
        for version, sql in _MIGRATIONS:
            if version not in applied:
                self.conn.executescript(sql)
                self.conn.execute(
                    "INSERT INTO schema_migrations VALUES (?,?)", (version, _now()))
        self.conn.commit()

    def close(self):
        self.conn.close()

    def integrity_check(self) -> dict:
        row = self.conn.execute("PRAGMA integrity_check").fetchone()
        return {"ok": row[0] == "ok", "result": row[0],
                "schema_version": SCHEMA_VERSION}

    def _history(self, entity, entity_id, version, event, payload, actor=""):
        self.conn.execute(
            "INSERT INTO history(entity,entity_id,version,event,payload,actor,"
            "created_at) VALUES (?,?,?,?,?,?,?)",
            (entity, entity_id, version, event,
             json.dumps(payload, ensure_ascii=False), actor, _now()))

    # ---------------------------------------------------------- fabric nodes
    def upsert_node(self, node_id, kind, text, provenance,
                    uncertainty="unspecified", expected_version=None) -> dict:
        if not provenance:
            raise ValueError("provenance required")
        row = self.conn.execute("SELECT version FROM fabric_nodes WHERE node_id=?",
                                (node_id,)).fetchone()
        if row is None:
            if expected_version not in (None, 0):
                raise ConflictError(f"node {node_id} does not exist but "
                                    f"expected_version={expected_version}")
            version = 1
            self.conn.execute(
                "INSERT INTO fabric_nodes VALUES (?,?,?,?,?,?,?)",
                (node_id, kind, text, provenance, uncertainty, version, _now()))
            event = "created"
        else:
            current = row[0]
            if expected_version is not None and expected_version != current:
                raise ConflictError(
                    f"node {node_id} at version {current}, caller expected "
                    f"{expected_version}; re-read and retry (no silent overwrite)")
            version = current + 1
            self.conn.execute(
                "UPDATE fabric_nodes SET kind=?,text=?,provenance=?,"
                "uncertainty=?,version=?,updated_at=? WHERE node_id=?",
                (kind, text, provenance, uncertainty, version, _now(), node_id))
            event = "updated"
        self._history("fabric_node", node_id, version, event,
                      {"kind": kind, "text": text, "provenance": provenance})
        self.conn.commit()
        return {"node_id": node_id, "version": version}

    def get_node(self, node_id) -> dict | None:
        row = self.conn.execute("SELECT * FROM fabric_nodes WHERE node_id=?",
                                (node_id,)).fetchone()
        return dict(row) if row else None

    def all_nodes(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM fabric_nodes ORDER BY node_id")]

    def add_edge(self, src, dst, relation, provenance) -> dict:
        if not provenance:
            raise ValueError("provenance required for every relation")
        if relation == "causes" and "design" not in provenance:
            raise ValueError("causes edge requires research design in provenance")
        cur = self.conn.execute(
            "INSERT INTO fabric_edges(src,dst,relation,provenance,created_at) "
            "VALUES (?,?,?,?,?)", (src, dst, relation, provenance, _now()))
        self._history("fabric_edge", f"{src}->{dst}", 1, "created",
                      {"relation": relation, "provenance": provenance})
        self.conn.commit()
        return {"id": cur.lastrowid, "src": src, "dst": dst, "relation": relation}

    def all_edges(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT src,dst,relation,provenance FROM fabric_edges ORDER BY id")]

    # -------------------------------------------------------- memory records
    def upsert_memory(self, record_id, category, text, attribution,
                      expected_version=None) -> dict:
        if not attribution:
            raise ValueError("attribution required")
        row = self.conn.execute(
            "SELECT version FROM memory_records WHERE record_id=?",
            (record_id,)).fetchone()
        if row is None:
            if expected_version not in (None, 0):
                raise ConflictError(f"record {record_id} does not exist but "
                                    f"expected_version={expected_version}")
            version = 1
            self.conn.execute("INSERT INTO memory_records VALUES (?,?,?,?,?,?)",
                              (record_id, category, text, attribution, version, _now()))
            event = "created"
        else:
            current = row[0]
            if expected_version is not None and expected_version != current:
                raise ConflictError(
                    f"record {record_id} at version {current}, caller expected "
                    f"{expected_version}; re-read and retry")
            version = current + 1
            self.conn.execute(
                "UPDATE memory_records SET category=?,text=?,attribution=?,"
                "version=?,updated_at=? WHERE record_id=?",
                (category, text, attribution, version, _now(), record_id))
            event = "updated"
        self._history("memory_record", record_id, version, event,
                      {"category": category, "text": text}, actor=attribution)
        self.conn.commit()
        return {"record_id": record_id, "version": version}

    def get_memory(self, record_id) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM memory_records WHERE record_id=?", (record_id,)).fetchone()
        return dict(row) if row else None

    def all_memory(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM memory_records ORDER BY record_id")]

    # -------------------------------------------------------- runtime state
    def save_state(self, namespace: str, item_id: str, payload: dict,
                   expected_version=None) -> dict:
        """Generic versioned JSON state for runtime objects (workflows,
        world models, observatory). Optimistic concurrency + history rows."""
        if not namespace or not item_id:
            raise ValueError("namespace and item_id required")
        if not isinstance(payload, dict):
            raise TypeError("payload must be a dict")
        text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        row = self.conn.execute(
            "SELECT version FROM runtime_state WHERE namespace=? AND item_id=?",
            (namespace, item_id)).fetchone()
        if row is None:
            if expected_version not in (None, 0):
                raise ConflictError(f"state {namespace}:{item_id} does not exist "
                                    f"but expected_version={expected_version}")
            version = 1
            self.conn.execute(
                "INSERT INTO runtime_state VALUES (?,?,?,?,?)",
                (namespace, item_id, text, version, _now()))
            event = "created"
        else:
            current = row[0]
            if expected_version is not None and expected_version != current:
                raise ConflictError(
                    f"state {namespace}:{item_id} at version {current}, caller "
                    f"expected {expected_version}; re-read and retry")
            version = current + 1
            self.conn.execute(
                "UPDATE runtime_state SET payload=?,version=?,updated_at=? "
                "WHERE namespace=? AND item_id=?",
                (text, version, _now(), namespace, item_id))
            event = "updated"
        self._history("runtime_state", f"{namespace}:{item_id}", version, event,
                      {"payload": payload})
        self.conn.commit()
        return {"namespace": namespace, "item_id": item_id, "version": version}

    def get_state(self, namespace: str, item_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT payload,version,updated_at FROM runtime_state "
            "WHERE namespace=? AND item_id=?", (namespace, item_id)).fetchone()
        if row is None:
            return None
        return {"namespace": namespace, "item_id": item_id,
                "version": row[1], "payload": json.loads(row[0]),
                "updated_at": row[2]}

    def all_state(self, namespace: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT item_id,payload,version,updated_at FROM runtime_state "
            "WHERE namespace=? ORDER BY item_id", (namespace,))
        return [{"namespace": namespace, "item_id": r[0],
                 "payload": json.loads(r[1]), "version": r[2],
                 "updated_at": r[3]} for r in rows]

    # ------------------------------------------------------------- history
    def history(self, entity: str, entity_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT version,event,payload,actor,created_at FROM history "
            "WHERE entity=? AND entity_id=? ORDER BY id", (entity, entity_id))
        return [{"version": r[0], "event": r[1], "payload": json.loads(r[2]),
                 "actor": r[3], "created_at": r[4]} for r in rows]

    # ------------------------------------------------------- backup/restore
    def backup(self, dest) -> dict:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(str(dest))
        try:
            self.conn.backup(target)
        finally:
            target.close()
        digest = hashlib.sha256(dest.read_bytes()).hexdigest()
        return {"backup": str(dest), "sha256": digest, "bytes": dest.stat().st_size}

    @classmethod
    def restore(cls, backup_path, dest_path) -> DurableStore:
        src = Path(backup_path)
        probe = sqlite3.connect(str(src))
        try:
            ok = probe.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            probe.close()
        if ok != "ok":
            raise ValueError(f"backup integrity_check failed: {ok}")
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        store = cls(dest)
        check = store.integrity_check()
        if not check["ok"]:
            raise ValueError(f"restored store integrity_check failed: {check}")
        return store

    # --------------------------------------------------------- export/import
    def all_runtime_state(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT namespace,item_id,payload,version,updated_at "
            "FROM runtime_state ORDER BY namespace, item_id")
        return [{"namespace": r[0], "item_id": r[1],
                 "payload": json.loads(r[2]), "version": r[3],
                 "updated_at": r[4]} for r in rows]

    def export_json(self) -> dict:
        payload = {"schema_version": SCHEMA_VERSION, "exported_at": _now(),
                   "nodes": self.all_nodes(), "edges": self.all_edges(),
                   "memory": self.all_memory(),
                   "runtime_state": self.all_runtime_state()}
        payload["checksum"] = hashlib.sha256(json.dumps(
            {k: payload[k] for k in ("nodes", "edges", "memory",
                                     "runtime_state")},
            sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        return payload

    def import_json(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            raise TypeError("export payload must be an object")
        for k in ("nodes", "edges", "memory"):
            if not isinstance(payload.get(k), list):
                raise TypeError(f"export payload missing list {k!r}")
        rt = payload.get("runtime_state", [])
        if not isinstance(rt, list):
            raise TypeError("export payload runtime_state must be a list")
        base = {"nodes": payload["nodes"], "edges": payload["edges"],
                "memory": payload["memory"], "runtime_state": rt}
        expect = hashlib.sha256(json.dumps(
            base, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        legacy = hashlib.sha256(json.dumps(
            {k: payload[k] for k in ("nodes", "edges", "memory")},
            sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if payload.get("checksum") not in (expect, legacy):
            raise ValueError("export checksum mismatch; refusing import")
        for n in payload["nodes"]:
            self.upsert_node(n["node_id"], n["kind"], n["text"], n["provenance"],
                             n.get("uncertainty", "unspecified"))
        for e in payload["edges"]:
            self.add_edge(e["src"], e["dst"], e["relation"], e["provenance"])
        for m in payload["memory"]:
            self.upsert_memory(m["record_id"], m["category"], m["text"],
                               m["attribution"])
        for row in rt:
            if (not isinstance(row, dict) or not row.get("namespace")
                    or not row.get("item_id")
                    or not isinstance(row.get("payload"), dict)):
                raise ValueError("invalid runtime_state export row")
            self.save_state(row["namespace"], row["item_id"], row["payload"])
        return {"nodes": len(payload["nodes"]), "edges": len(payload["edges"]),
                "memory": len(payload["memory"]),
                "runtime_state": len(rt)}
