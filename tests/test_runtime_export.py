"""Runtime JSON export/import tests: full DurableStore export includes
runtime_state, checksum verified, CLI fail-closed behavior."""
import hashlib
import json

from nirl_omega.cli import main
from nirl_omega.durable import DurableStore


def _make_db(path):
    s = DurableStore(path)
    s.upsert_node("n1", "claim", "entropy", "paper:x")
    s.add_edge("n1", "n1", "supports", "paper:x")
    s.upsert_memory("r1", "negative_result", "null effect", "alice")
    s.save_state("workflow", "p1", {"step": 1})
    s.save_state("campaign", "c1", {"campaign_id": "c1", "passed": 1})
    s.close()


def test_export_import_roundtrip_via_cli(tmp_path, capsys):
    db = tmp_path / "runtime.db"
    _make_db(db)
    out = tmp_path / "export.json"
    assert main(["runtime-export", "--db", str(db), "--out", str(out)]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["status"] == "EXPORTED"
    assert info["nodes"] == 1 and info["edges"] == 1 and info["memory"] == 1
    assert info["runtime_state"] == 2
    assert len(info["checksum"]) == 64
    payload = json.loads(out.read_text())
    assert len(payload["runtime_state"]) == 2
    assert {r["namespace"] for r in payload["runtime_state"]} == {
        "workflow", "campaign"}

    restored = tmp_path / "restored.db"
    assert main(["runtime-import", "--input", str(out),
                 "--db", str(restored)]) == 0
    info2 = json.loads(capsys.readouterr().out)
    assert info2["status"] == "IMPORTED"
    assert info2["nodes"] == 1 and info2["runtime_state"] == 2
    s = DurableStore(restored)
    assert s.get_node("n1")["text"] == "entropy"
    assert s.all_memory()[0]["record_id"] == "r1"
    assert len(s.all_state("workflow")) == 1
    assert s.all_state("workflow")[0]["payload"] == {"step": 1}
    assert s.all_state("campaign")[0]["payload"]["passed"] == 1
    s.close()


def test_cli_export_import_fail_closed(tmp_path, capsys):
    db = tmp_path / "runtime.db"
    _make_db(db)
    out = tmp_path / "export.json"
    assert main(["runtime-export", "--db", str(db), "--out", str(out)]) == 0
    capsys.readouterr()
    # refuse overwrite of existing export file
    assert main(["runtime-export", "--db", str(db), "--out", str(out)]) == 1
    capsys.readouterr()
    assert main(["runtime-export", "--db", str(tmp_path / "nope.db"),
                 "--out", str(tmp_path / "x.json")]) == 1
    capsys.readouterr()
    # refuse overwrite destination db
    assert main(["runtime-import", "--input", str(out),
                 "--db", str(db)]) == 1
    capsys.readouterr()
    # tampered export fails checksum and leaves no destination db
    payload = json.loads(out.read_text())
    payload["nodes"][0]["text"] = "tampered"
    bad = tmp_path / "tampered.json"
    bad.write_text(json.dumps(payload))
    dest = tmp_path / "new.db"
    assert main(["runtime-import", "--input", str(bad),
                 "--db", str(dest)]) == 1
    capsys.readouterr()
    assert not dest.exists()
    # missing input
    assert main(["runtime-import", "--input", str(tmp_path / "missing.json"),
                 "--db", str(tmp_path / "new2.db")]) == 1
    # legacy export payload (no runtime_state key) still verifies if checksum matches old fields
    legacy = {k: payload[k] for k in ("nodes", "edges", "memory")}
    legacy["checksum"] = hashlib.sha256(json.dumps(
        {k: legacy[k] for k in ("nodes", "edges", "memory")},
        sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    # nodes tainted above -> legacy checksum recomputed over tainted nodes is valid
    legacy_path = tmp_path / "legacy.json"
    legacy_path.write_text(json.dumps(legacy))
    assert main(["runtime-import", "--input", str(legacy_path),
                 "--db", str(tmp_path / "legacy.db")]) == 0
