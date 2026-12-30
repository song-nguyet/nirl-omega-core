"""G0-4 durable Knowledge Fabric / Scientific Memory tests."""
import pytest

from nirl_omega.durable import ConflictError, DurableStore
from nirl_omega.infinity.systems import KnowledgeFabric, ScientificMemory


def test_fabric_persists_across_restart(tmp_path):
    db = tmp_path / "fabric.db"
    kf = KnowledgeFabric(db_path=db)
    kf.add_node("n1", "theory", "lambda cdm cosmology", "prov:paper-1")
    kf.add_node("n2", "observation", "h0 tension measurement", "prov:survey")
    kf.add_edge("n1", "n2", "contradicts", "prov:analysis")
    kf2 = KnowledgeFabric(db_path=db)  # simulated restart
    assert set(kf2.nodes) == {"n1", "n2"}
    assert kf2.contradictions()[0]["relation"] == "contradicts"
    assert kf2.search("cosmology")[0]["node_id"] == "n1"


def test_memory_persists_and_promotion_durable(tmp_path):
    db = tmp_path / "mem.db"
    m = ScientificMemory(db_path=db)
    m.add("r1", "unverified_hypothesis", "claim x", "alice")
    assert m.promote_to_verified("r1", "ev-1", "bob", "alice")["status"] == "PROMOTED"
    m2 = ScientificMemory(db_path=db)
    assert m2.records["r1"]["category"] == "verified"
    assert m2.records["r1"]["version"] == 2
    assert m2.records["r1"]["history"]  # history queryable after restart


def test_conflict_resolution_no_silent_overwrite(tmp_path):
    store = DurableStore(tmp_path / "s.db")
    store.upsert_node("n1", "theory", "v1", "prov")
    store.upsert_node("n1", "theory", "v2", "prov", expected_version=1)
    with pytest.raises(ConflictError):
        store.upsert_node("n1", "theory", "stale write", "prov", expected_version=1)
    assert store.get_node("n1")["text"] == "v2"
    hist = store.history("fabric_node", "n1")
    assert [h["version"] for h in hist] == [1, 2]


def test_backup_restore_and_integrity(tmp_path):
    store = DurableStore(tmp_path / "s.db")
    store.upsert_memory("r1", "negative_result", "null result", "alice")
    assert store.integrity_check()["ok"]
    info = store.backup(tmp_path / "backup.db")
    assert info["bytes"] > 0 and len(info["sha256"]) == 64
    restored = DurableStore.restore(tmp_path / "backup.db", tmp_path / "r.db")
    assert restored.get_memory("r1")["text"] == "null result"
    assert restored.integrity_check()["ok"]


def test_export_import_checksum(tmp_path):
    a = DurableStore(tmp_path / "a.db")
    a.upsert_node("n1", "concept", "entropy", "prov")
    payload = a.export_json()
    b = DurableStore(tmp_path / "b.db")
    assert b.import_json(payload)["nodes"] == 1
    payload["nodes"][0]["text"] = "tampered"
    with pytest.raises(ValueError):
        DurableStore(tmp_path / "c.db").import_json(payload)


def test_provenance_required_durable(tmp_path):
    store = DurableStore(tmp_path / "s.db")
    with pytest.raises(ValueError):
        store.upsert_node("n1", "theory", "x", "")
    with pytest.raises(ValueError):
        store.add_edge("a", "b", "causes", "correlation only")
