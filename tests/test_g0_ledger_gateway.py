"""G0-3 strict signed ledger + G0-5 fail-closed gateway tests."""
import json
import os
import sys

import pytest

from nirl_omega.gateway import ExecutionGateway, WorkloadRequest
from nirl_omega.ledger import (
    FileAnchorSink,
    Ledger,
    LedgerError,
    generate_seed,
    load_seed_file,
    public_key_of,
    save_seed_file,
)

REC = {"claim_id": "c", "status": "PASS", "evidence_level": "E1",
       "raw_result": {"v": 1}}


def _signed(tmp_path, n=3):
    seed = generate_seed()
    led = Ledger(tmp_path / "l.jsonl", signing_seed=seed)
    for i in range(n):
        led.append({**REC, "claim_id": f"c{i}", "raw_result": {"v": i}})
    return led, seed


# ------------------------------------------------------------------ G0-3
def test_strict_append_without_key_refused(tmp_path):
    with pytest.raises(LedgerError):
        Ledger(tmp_path / "l.jsonl").append(REC)


def test_unsigned_only_explicit_test_mode_and_marked(tmp_path):
    with pytest.raises(LedgerError):
        Ledger(tmp_path / "l.jsonl", strict=True, allow_unsigned=True)
    led = Ledger(tmp_path / "l.jsonl", strict=False, allow_unsigned=True)
    rec = led.append(REC)
    assert rec["signing_mode"] == "unsigned-test" and "signature" not in rec
    assert Ledger(tmp_path / "l.jsonl").verify()["valid"] is False  # strict
    assert led.verify()["valid"] is True  # non-strict explicit


def test_valid_signature_and_pinned_key(tmp_path):
    led, seed = _signed(tmp_path)
    assert led.verify(expected_public_key=public_key_of(seed))["valid"]
    wrong = public_key_of(generate_seed())
    assert led.verify(expected_public_key=wrong)["valid"] is False


def test_edited_record_detected(tmp_path):
    led, _ = _signed(tmp_path)
    lines = led.path.read_text().splitlines()
    rec = json.loads(lines[1]); rec["raw_result"] = {"v": 999}
    lines[1] = json.dumps(rec)
    led.path.write_text("\n".join(lines) + "\n")
    assert Ledger(led.path).verify()["valid"] is False


def test_deleted_and_replaced_and_reordered_detected(tmp_path):
    led, seed = _signed(tmp_path)
    lines = led.path.read_text().splitlines()
    led.path.write_text("\n".join([lines[0], lines[2]]) + "\n")  # delete
    assert Ledger(led.path).verify()["valid"] is False
    led.path.write_text("\n".join([lines[1], lines[0], lines[2]]) + "\n")
    assert Ledger(led.path).verify()["valid"] is False  # reorder
    # Replace whole ledger with attacker-signed chain: pinned key catches it
    evil = Ledger(tmp_path / "evil.jsonl", signing_seed=generate_seed())
    for i in range(3):
        evil.append({**REC, "claim_id": f"c{i}", "raw_result": {"v": i}})
    assert evil.verify(expected_public_key=public_key_of(seed))["valid"] is False


def test_bad_signature_detected(tmp_path):
    led, _ = _signed(tmp_path, n=1)
    rec = json.loads(led.path.read_text())
    rec["signature"] = "00" * 64
    led.path.write_text(json.dumps(rec) + "\n")
    assert Ledger(led.path).verify()["valid"] is False


def test_checkpoint_anchor_detects_truncation(tmp_path):
    led, seed = _signed(tmp_path)
    sink = FileAnchorSink(tmp_path / "anchor.jsonl")
    cp = led.publish_anchor(sink)
    assert sink.fetch_latest()["head_hash"] == cp["head_hash"]
    lines = led.path.read_text().splitlines()
    led.path.write_text(lines[0] + "\n")  # truncate tail
    res = Ledger(led.path).verify_against_checkpoint(
        cp, expected_public_key=public_key_of(seed))
    assert res["valid"] is False and any("truncated" in e for e in res["errors"])


def test_seed_file_permissions_fail_closed(tmp_path):
    seed = generate_seed()
    path = save_seed_file(tmp_path / "seed.hex", seed)
    assert load_seed_file(path) == seed
    with pytest.raises(LedgerError):
        save_seed_file(path, seed)  # no silent overwrite
    if os.name == "posix":
        os.chmod(path, 0o644)
        with pytest.raises(LedgerError):
            load_seed_file(path)


# ------------------------------------------------------------------ G0-5
def _script(tmp_path, body):
    p = tmp_path / "s.py"; p.write_text(body); return str(p)


def test_untrusted_refused_without_sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(ExecutionGateway, "_sandbox_probe_cache", False)
    script = _script(tmp_path, "print('ran')\n")
    r = ExecutionGateway().execute(WorkloadRequest(
        argv=[sys.executable, script], dry_run=False))  # untrusted default
    assert r.status == "REFUSED" and not r.executed and r.stdout == ""
    assert "fail-closed" in r.provenance["reason"]


def test_require_isolation_refused_without_sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(ExecutionGateway, "_sandbox_probe_cache", False)
    script = _script(tmp_path, "print('ran')\n")
    r = ExecutionGateway().execute(WorkloadRequest(
        argv=[sys.executable, script], dry_run=False, trust_level="trusted",
        require_isolation=True))
    assert r.status == "REFUSED" and not r.executed


def test_trusted_process_mode_explicit(tmp_path, monkeypatch):
    monkeypatch.setattr(ExecutionGateway, "_sandbox_probe_cache", False)
    script = _script(tmp_path, "print('trusted-ok')\n")
    r = ExecutionGateway().execute(WorkloadRequest(
        argv=[sys.executable, script], dry_run=False, trust_level="trusted"))
    assert r.status == "COMPLETED" and "trusted-ok" in r.stdout
    assert "NOT enforced" in r.provenance["network_enforcement"]
    assert "NOT a complete sandbox" in r.provenance["isolation"]


@pytest.mark.skipif(not ExecutionGateway.sandbox_available(),
                    reason="bubblewrap sandbox unavailable on this host")
def test_sandbox_enforces_network_fs_and_uid(tmp_path):
    script = _script(tmp_path,
                     "import os, socket\n"
                     "print('uid', os.getuid())\n"
                     "s = socket.socket(); s.settimeout(2)\n"
                     "print('net', s.connect_ex(('1.1.1.1', 53)))\n"
                     "print('home', os.path.exists(os.path.expanduser('~/.ssh')))\n"
                     "open('out.txt', 'w').write('ok')\n")
    r = ExecutionGateway().execute(WorkloadRequest(
        argv=[sys.executable, script], dry_run=False, cwd=str(tmp_path)))
    assert r.status == "COMPLETED", r.stderr
    assert "uid 65534" in r.stdout
    assert "net 0" not in r.stdout  # network really blocked
    assert "home False" in r.stdout  # home not visible
    assert (tmp_path / "out.txt").read_text() == "ok"  # cwd writable
    assert "enforced" in r.provenance["network_enforcement"]


def test_dry_run_still_default_and_never_executes(tmp_path):
    marker = tmp_path / "ran.txt"
    script = _script(tmp_path, f"open({str(marker)!r}, 'w').write('x')\n")
    r = ExecutionGateway().execute(WorkloadRequest(argv=[sys.executable, script]))
    assert r.status == "DRY_RUN" and not marker.exists()


# ------------------------------------------- legacy migration checkpoint
def _legacy_ledger(tmp_path, n=3):
    """Pre-G0-3 style ledger: unsigned records, no signing_mode marker."""
    from nirl_omega.ledger import canonical, sha256_hex
    path = tmp_path / "evidence" / "ledger" / "ledger.jsonl"
    path.parent.mkdir(parents=True)
    prev = "0" * 64
    lines = []
    for i in range(n):
        rec = {"claim_id": f"legacy{i}", "status": "PASS",
               "evidence_level": "E1", "raw_result": {"v": i},
               "prev_hash": prev}
        rec["record_hash"] = sha256_hex(canonical(rec))
        prev = rec["record_hash"]
        lines.append(json.dumps(rec))
    path.write_text("\n".join(lines) + "\n")
    return path


def test_migration_checkpoint_covers_legacy_unsigned(tmp_path):
    from nirl_omega.ledger import create_migration_checkpoint
    path = _legacy_ledger(tmp_path)
    assert Ledger(path).verify()["valid"] is False  # strict, no checkpoint
    seed = generate_seed()
    cp = create_migration_checkpoint(path, seed, "test migration")
    cp_dir = tmp_path / "evidence" / "checkpoints"
    cp_dir.mkdir(parents=True)
    (cp_dir / "migration-test.json").write_text(json.dumps(cp))
    res = Ledger(path).verify()  # auto-discovery
    assert res["valid"] and res["legacy_covered_records"] == 3
    assert Ledger(path).verify(
        expected_public_key=public_key_of(seed))["valid"]
    wrong = public_key_of(generate_seed())
    assert Ledger(path).verify(expected_public_key=wrong)["valid"] is False


def test_migration_checkpoint_detects_tampered_legacy(tmp_path):
    from nirl_omega.ledger import canonical, create_migration_checkpoint, sha256_hex
    path = _legacy_ledger(tmp_path)
    cp = create_migration_checkpoint(path, generate_seed(), "test migration")
    recs = [json.loads(l) for l in path.read_text().splitlines()]
    recs[1]["raw_result"] = {"v": 999}  # attacker edits + recomputes chain
    prev = recs[0]["record_hash"]
    for rec in recs[1:]:
        rec["prev_hash"] = prev
        body = {k: v for k, v in rec.items() if k != "record_hash"}
        rec["record_hash"] = sha256_hex(canonical(body))
        prev = rec["record_hash"]
    path.write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    res = Ledger(path).verify(migration_checkpoint=cp)
    assert res["valid"] is False
    assert any("unsigned" in e for e in res["errors"])


def test_migration_checkpoint_bad_signature_and_beyond_coverage(tmp_path):
    from nirl_omega.ledger import create_migration_checkpoint
    path = _legacy_ledger(tmp_path, n=2)
    cp = create_migration_checkpoint(path, generate_seed(), "test migration")
    forged = dict(cp, provenance="forged")
    assert Ledger(path).verify(migration_checkpoint=forged)["valid"] is False
    # unsigned record appended after migration is NOT covered
    led = Ledger(path, strict=False, allow_unsigned=True)
    led.append(REC)  # signing_mode=unsigned-test
    res = Ledger(path).verify(migration_checkpoint=cp)
    assert res["valid"] is False
    assert any("unsigned-test" in e for e in res["errors"])
