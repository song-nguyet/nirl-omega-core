"""Signed audit-log checkpoint tests: Ed25519 checkpoint, truncation/
replacement detection, CLI audit-checkpoint + audit-verify --checkpoint."""
import json

from nirl_omega.cli import main
from nirl_omega.ledger import generate_seed, public_key_of, save_seed_file
from nirl_omega.security import AuditLog


def test_audit_checkpoint_and_tamper_detection(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path=path)
    log.record("alice", "a1", "ok")
    log.record("bob", "a2", "ok")
    seed = generate_seed()
    cp = log.checkpoint(seed)
    assert cp["type"] == "nirl-audit-checkpoint"
    assert cp["events"] == 2
    assert cp["head_hash"] == log.events()[-1]["event_hash"]
    assert len(cp["signature"]) == 128
    assert cp["public_key"] == public_key_of(seed).hex()
    res = log.verify_against_checkpoint(cp, expected_public_key=public_key_of(seed))
    assert res["valid"] is True and res["events"] == 2
    # wrong pin key rejected
    assert log.verify_against_checkpoint(
        cp, expected_public_key=public_key_of(generate_seed()))["valid"] is False
    # bad checkpoint signature rejected
    bad_cp = json.loads(json.dumps(cp))
    bad_cp["signature"] = "00" * 64
    res = log.verify_against_checkpoint(bad_cp)
    assert res["valid"] is False and any("signature" in e for e in res["errors"])
    # truncate log -> checkpoint detects truncation
    lines = path.read_text().splitlines()
    path.write_text(lines[0] + "\n")
    truncated = AuditLog(path=path)
    res = truncated.verify_against_checkpoint(cp)
    assert res["valid"] is False
    assert any("truncated" in e for e in res["errors"])
    # rewritten chain with same length but different events -> replacement
    evil = AuditLog(path=path)
    evil.record("mallory", "a1", "ok")
    evil.record("mallory", "a2", "ok")
    replaced = AuditLog(path=path)
    assert replaced.verify_chain()["valid"] is True
    res = replaced.verify_against_checkpoint(cp)
    assert res["valid"] is False
    assert any("replaced" in e or "head" in e for e in res["errors"])


def test_audit_checkpoint_cli(tmp_path, capsys):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path=path)
    log.record("alice", "a1", "ok")
    log.record("bob", "a2", "ok")
    seed = generate_seed()
    seed_path = save_seed_file(tmp_path / "seed.hex", seed)
    cp_path = tmp_path / "audit-checkpoint.json"
    assert main(["audit-checkpoint", "--log", str(path),
                 "--seed-file", str(seed_path), "--out", str(cp_path)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["events"] == 2 and cp_path.is_file()
    pk_hex = public_key_of(seed).hex()
    assert main(["audit-verify", "--log", str(path),
                 "--checkpoint", str(cp_path),
                 "--public-key", pk_hex]) == 0
    ver = json.loads(capsys.readouterr().out)
    assert ver["valid"] is True
    chain = ver["chain"]
    assert chain["valid"] is True
    assert ver["checkpoint"]["valid"] is True
    # wrong public key -> exit 1
    other_pk = public_key_of(generate_seed()).hex()
    assert main(["audit-verify", "--log", str(path),
                 "--checkpoint", str(cp_path),
                 "--public-key", other_pk]) == 1
    capsys.readouterr()
    # tamper log -> checkpoint verify fails
    lines = path.read_text().splitlines()
    ev = json.loads(lines[0])
    ev["actor"] = "mallory"
    lines[0] = json.dumps(ev)
    path.write_text("\n".join(lines) + "\n")
    assert main(["audit-verify", "--log", str(path),
                 "--checkpoint", str(cp_path)]) == 1
    capsys.readouterr()
    # refuse overwrite of checkpoint file
    path2 = tmp_path / "audit2.jsonl"
    AuditLog(path=path2).record("x", "y", "ok")
    assert main(["audit-checkpoint", "--log", str(path2),
                 "--seed-file", str(seed_path), "--out", str(cp_path)]) == 1
    capsys.readouterr()
