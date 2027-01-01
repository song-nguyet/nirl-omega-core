"""NIRL Omega storage: SQLite (stdlib sqlite3) with versioned migrations,
real backup/restore (file copy + integrity check), integrity checks,
retention policy config, and simple role-based access control.

Honest scope: single-node SQLite is the implemented store. PostgreSQL,
object storage, graph DB and vector DB adapters are interface stubs that
return NOT_RUN/planned — they do not silently pretend to work.
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import time
import uuid
from pathlib import Path

from .security import check_permission

SCHEMA_VERSION = 2

# Versioned migrations: applied in order, each recorded in schema_migrations.
_MIGRATIONS: list[tuple[int, str]] = [
    (1, """
    CREATE TABLE IF NOT EXISTS projects (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, institute_id TEXT,
        description TEXT DEFAULT '', status TEXT DEFAULT 'active',
        created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS hypotheses (
        id TEXT PRIMARY KEY, project_id TEXT REFERENCES projects(id),
        statement TEXT NOT NULL, falsification_condition TEXT NOT NULL,
        proposer TEXT DEFAULT '', epistemic TEXT DEFAULT 'speculation',
        certified INTEGER DEFAULT 0, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS experiments (
        id TEXT PRIMARY KEY, hypothesis_id TEXT REFERENCES hypotheses(id),
        name TEXT NOT NULL, status TEXT DEFAULT 'planned',
        random_seed INTEGER, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS evidence (
        id TEXT PRIMARY KEY, experiment_id TEXT REFERENCES experiments(id),
        evidence_level TEXT NOT NULL, status TEXT NOT NULL,
        raw_result TEXT, record_hash TEXT, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS reviews (
        id TEXT PRIMARY KEY, hypothesis_id TEXT REFERENCES hypotheses(id),
        reviewer TEXT NOT NULL, verdict TEXT NOT NULL,
        affiliated INTEGER DEFAULT 0, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS audit_events (
        id TEXT PRIMARY KEY, actor TEXT NOT NULL, action TEXT NOT NULL,
        resource TEXT DEFAULT '', outcome TEXT DEFAULT 'ok',
        detail TEXT DEFAULT '{}', created_at TEXT NOT NULL);
    """),
    (2, """
    CREATE INDEX IF NOT EXISTS idx_hypotheses_project ON hypotheses(project_id);
    CREATE INDEX IF NOT EXISTS idx_experiments_hypothesis ON experiments(hypothesis_id);
    CREATE INDEX IF NOT EXISTS idx_evidence_experiment ON evidence(experiment_id);
    CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_events(created_at);
    ALTER TABLE projects ADD COLUMN updated_at TEXT;
    """),
]

TABLES = ("projects", "hypotheses", "experiments", "evidence", "reviews",
          "audit_events")

# Retention policy: config only — purge() enforces it when explicitly called;
# nothing is auto-deleted. Evidence is never purged (append-only rule).
RETENTION_POLICY: dict[str, int | str] = {
    "audit_events_days": 365,
    "evidence": "retain_forever (append-only; corrections are new records)",
    "projects": "retain (archive via status, no hard delete)",
    "backups_keep": 7,
    "auto_purge": False,
}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Database:
    """SQLite-backed store. `role` gates writes via security.RBAC."""

    def __init__(self, path: str | Path = ":memory:", role: str = "admin"):
        self.path = str(path)
        self.role = role
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if self.path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        self.migrate()

    # -- schema / migrations -------------------------------------------------
    def migrate(self) -> dict:
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)")
        applied = {r[0] for r in self.conn.execute(
            "SELECT version FROM schema_migrations")}
        newly = []
        for version, sql in _MIGRATIONS:
            if version not in applied:
                self.conn.executescript(sql)
                self.conn.execute(
                    "INSERT INTO schema_migrations VALUES (?, ?)",
                    (version, _now()))
                newly.append(version)
        self.conn.commit()
        return {"schema_version": self.schema_version(), "applied_now": newly}

    def schema_version(self) -> int:
        row = self.conn.execute(
            "SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
        return int(row[0])

    # -- access control ------------------------------------------------------
    def _require(self, permission: str) -> None:
        if not check_permission(self.role, permission):
            raise PermissionError(
                f"role {self.role!r} lacks permission {permission!r}")

    # -- generic CRUD (parameterised; table names whitelisted) ---------------
    def _insert(self, table: str, row: dict, permission: str) -> dict:
        self._require(permission)
        if table not in TABLES:
            raise ValueError(f"unknown table {table!r}")
        row = dict(row)
        row.setdefault("id", uuid.uuid4().hex[:16])
        row.setdefault("created_at", _now())
        allowed = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}  # table whitelisted above
        unknown = set(row) - allowed
        if unknown:
            raise ValueError(f"unknown columns for {table}: {sorted(unknown)}")
        cols = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        self.conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})",  # nosec B608 - table/columns whitelisted, values parameterised
                          tuple(row.values()))
        self.conn.commit()
        self._audit(f"create:{table}", row["id"])
        return row

    def _list(self, table: str, limit: int = 100, offset: int = 0) -> list[dict]:
        if table not in TABLES:
            raise ValueError(f"unknown table {table!r}")
        rows = self.conn.execute(
            f"SELECT * FROM {table} ORDER BY created_at, id LIMIT ? OFFSET ?",  # nosec B608 - table/columns whitelisted, values parameterised
            (max(1, min(limit, 1000)), max(0, int(offset)))).fetchall()
        return [dict(r) for r in rows]

    def _get(self, table: str, row_id: str) -> dict | None:
        if table not in TABLES:
            raise ValueError(f"unknown table {table!r}")
        row = self.conn.execute(
            f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()  # nosec B608 - table/columns whitelisted, values parameterised
        return dict(row) if row else None

    def _audit(self, action: str, resource: str, outcome: str = "ok") -> None:
        self.conn.execute(
            "INSERT INTO audit_events VALUES (?,?,?,?,?,?,?)",
            (uuid.uuid4().hex[:16], self.role, action, resource, outcome,
             "{}", _now()))
        self.conn.commit()

    # -- domain operations ---------------------------------------------------
    def create_project(self, name: str, institute_id: str | None = None,
                       description: str = "", project_id: str | None = None) -> dict:
        row = {"name": name, "institute_id": institute_id,
               "description": description, "status": "active"}
        if project_id:
            row["id"] = project_id
        return self._insert("projects", row, "create_project")

    def list_projects(self, limit: int = 100, offset: int = 0) -> list[dict]:
        return self._list("projects", limit, offset)

    def get_project(self, project_id: str) -> dict | None:
        return self._get("projects", project_id)

    def create_hypothesis(self, statement: str, falsification_condition: str,
                          project_id: str | None = None, proposer: str = "",
                          hypothesis_id: str | None = None) -> dict:
        if not falsification_condition:
            raise ValueError("every claim must have a falsification condition")
        row = {"project_id": project_id, "statement": statement,
               "falsification_condition": falsification_condition,
               "proposer": proposer, "epistemic": "speculation", "certified": 0}
        if hypothesis_id:
            row["id"] = hypothesis_id
        return self._insert("hypotheses", row, "create_hypothesis")

    def list_hypotheses(self, limit: int = 100, offset: int = 0) -> list[dict]:
        return self._list("hypotheses", limit, offset)

    def create_experiment(self, name: str, hypothesis_id: str | None = None,
                          random_seed: int | None = None,
                          experiment_id: str | None = None) -> dict:
        row = {"hypothesis_id": hypothesis_id, "name": name,
               "status": "planned", "random_seed": random_seed}
        if experiment_id:
            row["id"] = experiment_id
        return self._insert("experiments", row, "create_experiment")

    def list_experiments(self, limit: int = 100, offset: int = 0) -> list[dict]:
        return self._list("experiments", limit, offset)

    def add_evidence(self, evidence_level: str, status: str,
                     experiment_id: str | None = None,
                     raw_result=None, record_hash: str | None = None,
                     evidence_id: str | None = None) -> dict:
        if evidence_level not in ("E0", "E1", "E2", "E3", "E4"):
            raise ValueError("evidence_level must be E0..E4")
        if status == "PASS" and not raw_result:
            raise ValueError("PASS requires an actually-run raw_result")
        row = {"experiment_id": experiment_id, "evidence_level": evidence_level,
               "status": status,
               "raw_result": json.dumps(raw_result) if raw_result is not None else None,
               "record_hash": record_hash}
        if evidence_id:
            row["id"] = evidence_id
        return self._insert("evidence", row, "submit_evidence")

    def list_evidence(self, limit: int = 100, offset: int = 0) -> list[dict]:
        return self._list("evidence", limit, offset)

    def add_review(self, hypothesis_id: str, reviewer: str, verdict: str,
                   affiliated: bool = False, review_id: str | None = None) -> dict:
        row = {"hypothesis_id": hypothesis_id, "reviewer": reviewer,
               "verdict": verdict, "affiliated": int(affiliated)}
        if review_id:
            row["id"] = review_id
        return self._insert("reviews", row, "review")

    def list_reviews(self, limit: int = 100, offset: int = 0) -> list[dict]:
        return self._list("reviews", limit, offset)

    def list_audit_events(self, limit: int = 100, offset: int = 0) -> list[dict]:
        return self._list("audit_events", limit, offset)

    def counts(self) -> dict:
        return {t: self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # nosec B608 - table/columns whitelisted, values parameterised
                for t in TABLES}

    # -- integrity / backup / restore ---------------------------------------
    def integrity_check(self) -> dict:
        pragma = self.conn.execute("PRAGMA integrity_check").fetchone()[0]
        fk = self.conn.execute("PRAGMA foreign_key_check").fetchall()
        return {"integrity_check": pragma, "ok": pragma == "ok" and not fk,
                "foreign_key_violations": [list(r) for r in fk],
                "schema_version": self.schema_version(),
                "counts": self.counts()}

    def backup(self, dest: str | Path) -> dict:
        """Real backup: SQLite online-backup API to a file + integrity check
        of the copy. Works for file and :memory: databases alike."""
        self._require("backup")
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(str(dest))
        try:
            self.conn.backup(target)
        finally:
            target.close()
        check = _check_file(dest)
        self._audit("backup", str(dest), "ok" if check["ok"] else "failed")
        return {"backup_path": str(dest), "bytes": dest.stat().st_size,
                "integrity": check, "schema_version": self.schema_version()}

    def restore(self, src: str | Path) -> dict:
        """Restore from a backup file after verifying its integrity.
        Refuses to restore a corrupt file. File-copy based."""
        self._require("restore")
        src = Path(src)
        if not src.exists():
            raise FileNotFoundError(f"backup not found: {src}")
        check = _check_file(src)
        if not check["ok"]:
            raise ValueError(f"refusing to restore corrupt backup: {check}")
        if self.path == ":memory:":
            source = sqlite3.connect(str(src))
            try:
                source.backup(self.conn)
            finally:
                source.close()
        else:
            self.conn.close()
            shutil.copyfile(src, self.path)
            # stale WAL/SHM from the old DB must not shadow the restored file
            for suffix in ("-wal", "-shm"):
                Path(self.path + suffix).unlink(missing_ok=True)
            self.conn = sqlite3.connect(self.path, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys = ON")
            self.conn.execute("PRAGMA journal_mode = WAL")
        self.migrate()
        result = self.integrity_check()
        self._audit("restore", str(src), "ok" if result["ok"] else "failed")
        return {"restored_from": str(src), "integrity": result}

    def purge_expired_audit_events(self, older_than_days: int | None = None) -> dict:
        """Explicit retention enforcement (audit events only; evidence and
        projects are never purged per RETENTION_POLICY)."""
        self._require("admin")
        days = older_than_days or RETENTION_POLICY["audit_events_days"]
        cur = self.conn.execute(
            "DELETE FROM audit_events WHERE created_at < "
            "strftime('%Y-%m-%dT%H:%M:%SZ', 'now', ?)", (f"-{int(days)} days",))
        self.conn.commit()
        return {"purged_audit_events": cur.rowcount, "older_than_days": days}

    def close(self) -> None:
        self.conn.close()


def _check_file(path: Path) -> dict:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        pragma = conn.execute("PRAGMA integrity_check").fetchone()[0]
        tables = [r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    finally:
        conn.close()
    return {"integrity_check": pragma, "ok": pragma == "ok", "tables": tables}


# --------------------------------------------------------------------------
# Planned adapters — honest NOT_RUN stubs (interface shape only)
# --------------------------------------------------------------------------

class _PlannedAdapter:
    name = "planned"
    def status(self) -> dict:
        return {"adapter": self.name, "status": "NOT_RUN",
                "reason": "interface defined; no server/credentials configured; "
                          "SQLite (database.Database) is the implemented store"}
    def connect(self, *args, **kwargs) -> dict:
        return self.status()


class PostgresAdapter(_PlannedAdapter):
    name = "postgresql"

class ObjectStorageAdapter(_PlannedAdapter):
    name = "object_storage"

class GraphStoreAdapter(_PlannedAdapter):
    name = "graph_store"

class VectorStoreAdapter(_PlannedAdapter):
    name = "vector_store"


def storage_adapters() -> dict:
    return {a.name: a.status() for a in
            (PostgresAdapter(), ObjectStorageAdapter(),
             GraphStoreAdapter(), VectorStoreAdapter())}
