"""Federation ingestion cache tests: hash-sealed records, offline replay,
durable persistence, CLI and API."""
import copy
import json

import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.ingestion import IngestionStore

TOKEN = "ingestion-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
REC = {
    "connector": "noaa", "status": "PASS",
    "source": "local test source", "license": "public domain",
    "payload_sha256": "a" * 64, "payload_bytes": 123,
    "sample": {"temperature_c": 21.5},
}


def test_store_verify_replay_and_tamper_detection():
    store = IngestionStore()
    entry = store.store_record(REC)
    assert entry["connector"] == "noaa"
    assert entry["ingest_id"].startswith("ing-")
    assert len(entry["record_sha256"]) == 64
    assert len(entry["entry_sha256"]) == 64
    assert store.verify_entry(entry)["valid"] is True
    replay = store.replay_offline(entry)
    assert replay["replayed_offline"] is True
    assert replay["integrity_verified"] is True
    assert replay["record"] == REC
    assert "NOT a fresh" in replay["note"]
    # returned entry is a copy: caller mutation does not alter the store
    entry["record"]["status"] = "FAIL"
    assert store.list_entries()[0]["record"]["status"] == "PASS"
    # supplied tampered entry fails closed
    original = store.list_entries()[0]
    tampered = copy.deepcopy(original)
    tampered["record"]["status"] = "FAIL"
    ver = store.verify_entry(tampered)
    assert ver["valid"] is False and ver["errors"]
    with pytest.raises(ValueError):
        store.replay_offline(tampered)
    meta_tamper = copy.deepcopy(original)
    meta_tamper["connector"] = "cern"
    assert store.verify_entry(meta_tamper)["valid"] is False
    with pytest.raises(TypeError):
        store.store_record("not-a-record")
    with pytest.raises(ValueError):
        store.store_record({"status": "PASS"})
    with pytest.raises(KeyError):
        store.ingest("no_such_connector")
    with pytest.raises(KeyError):
        store.get_entry("ing-missing")


def test_store_persists_and_filters(tmp_path):
    db = str(tmp_path / "ingest.db")
    store = IngestionStore(db_path=db)
    e1 = store.store_record(REC)
    e2 = store.store_record({**REC, "connector": "cern", "status": "NOT_RUN"})
    store2 = IngestionStore(db_path=db)
    entries = store2.list_entries()
    assert {e["ingest_id"] for e in entries} == {e1["ingest_id"], e2["ingest_id"]}
    cern = store2.list_entries(connector="cern")
    assert len(cern) == 1 and cern[0]["connector"] == "cern"
    assert store2.list_entries(connector="uniprot") == []
    assert store2.get_entry(e1["ingest_id"])["record"] == REC
    summary = store2.verify_all()
    assert summary["valid"] is True and summary["entries"] == 2
    assert store2.replay_offline(e2)["record"]["status"] == "NOT_RUN"


def test_cli_ingestion_commands(tmp_path, capsys):
    from nirl_omega.cli import main
    db = str(tmp_path / "ingest.db")
    src = tmp_path / "sample.json"
    src.write_text(json.dumps(REC))
    assert main(["ingest", "--input", str(src), "--db", db]) == 0
    entry = json.loads(capsys.readouterr().out)
    eid = entry["ingest_id"]
    assert entry["connector"] == "noaa"
    assert main(["ingest-list", "--db", db]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["count"] == 1
    assert main(["ingest-verify", "--db", db]) == 0
    ver = json.loads(capsys.readouterr().out)
    assert ver["valid"] is True and ver["entries"] == 1
    assert main(["ingest-replay", "--db", db, "--id", eid]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["replayed_offline"] is True and rep["record"] == REC
    assert main(["ingest-replay", "--db", db, "--id", "ing-missing"]) == 1
    bad = tmp_path / "bad.json"
    bad.write_text("{bad json")
    assert main(["ingest", "--input", str(bad), "--db", db]) == 1


def test_api_ingestion_endpoints(tmp_path):
    db = str(tmp_path / "ingest.db")
    entry = IngestionStore(db_path=db).store_record(REC)
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    r = c.get("/api/v1/ingestion", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 1 and body["verification"]["valid"] is True
    eid = body["entries"][0]["ingest_id"]
    assert eid == entry["ingest_id"]
    r = c.get(f"/api/v1/ingestion/{eid}", headers=AUTH)
    assert r.status_code == 200 and r.json()["record"] == REC
    r = c.get(f"/api/v1/ingestion/{eid}/replay", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["replayed_offline"] is True and r.json()["record"] == REC
    assert c.get("/api/v1/ingestion/ing-missing", headers=AUTH).status_code == 404
    assert c.get("/api/v1/ingestion/ing-missing/replay",
                 headers=AUTH).status_code == 404
    assert c.get("/api/v1/ingestion").status_code == 401
