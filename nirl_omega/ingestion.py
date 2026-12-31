"""Federation ingestion cache: store fetched connector records with
hash-sealed integrity (record_sha256 + entry_sha256), verify them, and
replay them offline without pretending it is a fresh network fetch.

Persistence uses DurableStore runtime_state namespace ``ingestion`` when a
db_path is given; otherwise the store is in-memory only.
"""
from __future__ import annotations

import copy
import time
import uuid

from . import federation
from .durable import DurableStore
from .ledger import canonical, sha256_hex

NAMESPACE = "ingestion"
_REQUIRED = ("ingest_id", "connector", "ingested_at", "record",
             "record_sha256", "entry_sha256")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class IngestionStore:
    def __init__(self, db_path=None):
        self.store = DurableStore(db_path) if db_path else None
        self._entries: dict[str, dict] = {}

    # ------------------------------------------------------------ internals
    @staticmethod
    def _entry_hash(entry: dict) -> str:
        body = {k: v for k, v in entry.items() if k != "entry_sha256"}
        return sha256_hex(canonical(body))

    def _all_raw(self) -> list[dict]:
        if self.store is not None:
            rows = self.store.all_state(NAMESPACE)
            return [copy.deepcopy(r["payload"]) for r in rows]
        return [copy.deepcopy(e) for e in self._entries.values()]

    def _save(self, entry: dict) -> None:
        if self.store is not None:
            self.store.save_state(NAMESPACE, entry["ingest_id"], entry)
        else:
            self._entries[entry["ingest_id"]] = copy.deepcopy(entry)

    # ------------------------------------------------------------ write ops
    def store_record(self, record: dict) -> dict:
        if not isinstance(record, dict):
            raise TypeError("record must be a dict")
        connector = record.get("connector")
        if not isinstance(connector, str) or not connector:
            raise ValueError("record requires a non-empty connector")
        if not isinstance(record.get("status"), str) or not record.get("status"):
            raise ValueError("record requires a non-empty status")
        rec = copy.deepcopy(record)
        entry = {
            "ingest_id": f"ing-{uuid.uuid4().hex[:16]}",
            "connector": connector,
            "ingested_at": _now(),
            "record": rec,
            "record_sha256": sha256_hex(canonical(rec)),
        }
        entry["entry_sha256"] = self._entry_hash(entry)
        self._save(entry)
        return copy.deepcopy(entry)

    def ingest(self, connector: str) -> dict:
        if connector not in federation.CONNECTORS:
            raise KeyError(f"unknown connector {connector!r}")
        record = federation.fetch_sample(connector)
        return self.store_record(record)

    # ------------------------------------------------------------- read ops
    def list_entries(self, connector: str | None = None) -> list[dict]:
        entries = self._all_raw()
        if connector is not None:
            entries = [e for e in entries if e.get("connector") == connector]
        entries.sort(key=lambda e: (str(e.get("ingested_at", "")),
                                    str(e.get("ingest_id", ""))))
        return entries

    def get_entry(self, ingest_id: str) -> dict:
        for e in self.list_entries():
            if e.get("ingest_id") == ingest_id:
                return copy.deepcopy(e)
        raise KeyError(f"unknown ingest entry {ingest_id!r}")

    # ------------------------------------------------------- integrity ops
    def verify_entry(self, entry: dict) -> dict:
        errors: list[str] = []
        if not isinstance(entry, dict):
            return {"valid": False, "errors": ["entry is not an object"],
                    "ingest_id": None}
        for key in _REQUIRED:
            if key not in entry:
                errors.append(f"missing field {key}")
        rec = entry.get("record")
        if not isinstance(rec, dict):
            errors.append("record must be an object")
        else:
            if sha256_hex(canonical(rec)) != entry.get("record_sha256"):
                errors.append("record_sha256 mismatch (record altered)")
        if entry.get("entry_sha256") != self._entry_hash(entry):
            errors.append("entry_sha256 mismatch (envelope altered)")
        return {"valid": not errors, "errors": errors,
                "ingest_id": entry.get("ingest_id"),
                "record_sha256": entry.get("record_sha256"),
                "entry_sha256": entry.get("entry_sha256")}

    def verify_all(self, connector: str | None = None) -> dict:
        entries = self.list_entries(connector=connector)
        errors: list[str] = []
        for e in entries:
            ver = self.verify_entry(e)
            if not ver["valid"]:
                errors.extend(f"{e.get('ingest_id')}: {err}"
                              for err in ver["errors"])
        return {"valid": not errors, "entries": len(entries), "errors": errors}

    def replay_offline(self, entry: dict) -> dict:
        ver = self.verify_entry(entry)
        if not ver["valid"]:
            raise ValueError("ingest entry failed verification: " +
                             "; ".join(ver["errors"][:3]))
        return {
            "ingest_id": entry["ingest_id"],
            "connector": entry["connector"],
            "ingested_at": entry.get("ingested_at"),
            "record": copy.deepcopy(entry["record"]),
            "record_sha256": entry["record_sha256"],
            "integrity_verified": True,
            "replayed_offline": True,
            "note": ("original fetched record replayed from local cache; "
                     "NOT a fresh network fetch"),
        }
