"""Runtime SQLite backup/restore/info CLI tests."""
import json

from nirl_omega.cli import main
from nirl_omega.durable import DurableStore


def _make_db(path):
    s = DurableStore(path)
    s.upsert_node("n1", "claim", "entropy", "paper:x")
    s.add_edge("n1", "n1", "supports", "paper:x")
    s.upsert_memory("r1", "negative_result", "null effect", "alice")
    s.save_state("workflow", "p1", {"step": 1})
    s.save_state("workflow", "p2", {"step": 2})
    s.save_state("world_model", "w1", {"name": "wm"})
    s.close()


def test_runtime_info_and_backup(tmp_path, capsys):
    db = tmp_path / "runtime.db"
    _make_db(db)
    assert main(["runtime-info", "--db", str(db)]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["integrity"]["ok"] is True
    assert info["schema_version"] == 2
    assert info["nodes"] == 1 and info["edges"] == 1
    assert info["memory"] == 1
    assert info["states"] == {"workflow": 2, "world_model": 1}
    backup = tmp_path / "backup.db"
    assert main(["runtime-backup", "--db", str(db), "--out", str(backup)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert backup.is_file() and out["bytes"] > 0 and len(out["sha256"]) == 64
    assert out["integrity"]["ok"] is True
    # refuse overwrite of existing backup
    assert main(["runtime-backup", "--db", str(db), "--out", str(backup)]) == 1
    capsys.readouterr()
    # missing db -> fail
    assert main(["runtime-backup", "--db", str(tmp_path / "nope.db"),
                 "--out", str(tmp_path / "x.db")]) == 1
    capsys.readouterr()
    assert main(["runtime-info", "--db", str(tmp_path / "nope.db")]) == 1
    capsys.readouterr()


def test_runtime_restore_and_fail_closed(tmp_path, capsys):
    db = tmp_path / "runtime.db"
    _make_db(db)
    backup = tmp_path / "backup.db"
    assert main(["runtime-backup", "--db", str(db), "--out", str(backup)]) == 0
    capsys.readouterr()
    restored = tmp_path / "restored.db"
    assert main(["runtime-restore", "--backup", str(backup),
                 "--db", str(restored)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["integrity"]["ok"] is True and out["schema_version"] == 2
    s = DurableStore(restored)
    assert s.get_node("n1")["text"] == "entropy"
    assert s.all_memory()[0]["record_id"] == "r1"
    assert len(s.all_state("workflow")) == 2
    s.close()
    # refuse overwriting existing destination
    assert main(["runtime-restore", "--backup", str(backup),
                 "--db", str(restored)]) == 1
    capsys.readouterr()
    # corrupt backup fails closed
    bad = tmp_path / "bad.db"
    bad.write_text("not a sqlite database")
    assert main(["runtime-restore", "--backup", str(bad),
                 "--db", str(tmp_path / "new.db")]) == 1
    capsys.readouterr()
    # missing backup fails closed
    assert main(["runtime-restore", "--backup", str(tmp_path / "missing.db"),
                 "--db", str(tmp_path / "new2.db")]) == 1
    capsys.readouterr()
