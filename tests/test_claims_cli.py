"""Claim registry CLI tests: add/list/show/set-status with evidence gates and
durable SQLite runtime_state persistence."""
import json

from nirl_omega.cli import main


def test_claims_cli_roundtrip_and_gates(tmp_path, capsys):
    db = str(tmp_path / "claims.db")
    assert main(["claims-add", "--db", db, "--claim-id", "c1",
                 "--statement", "Claims need evidence",
                 "--provenance", "paper:audit", "--source-repo",
                 "neuralese-sdk", "--commit-sha", "abc",
                 "--proposer", "alice"]) == 0
    claim = json.loads(capsys.readouterr().out)
    assert claim["claim_id"] == "c1" and claim["status"] == "NOT_RUN"
    # duplicate claim fails
    assert main(["claims-add", "--db", db, "--claim-id", "c1",
                 "--statement", "dup", "--provenance", "p"]) == 1
    capsys.readouterr()
    assert main(["claims-list", "--db", db]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["count"] == 1
    assert listing["summary"]["by_status"] == {"NOT_RUN": 1}
    assert main(["claims-show", "--db", db, "--id", "c1"]) == 0
    assert json.loads(capsys.readouterr().out)["provenance"] == "paper:audit"
    assert main(["claims-show", "--db", db, "--id", "nope"]) == 1
    capsys.readouterr()
    # self-review blocked
    assert main(["claims-set-status", "--db", db, "--id", "c1",
                 "--status", "CONFIRMED", "--evidence-ref", "ledger:1",
                 "--reviewer", "alice", "--coi", "none"]) == 1
    capsys.readouterr()
    # missing evidence / COI blocked
    assert main(["claims-set-status", "--db", db, "--id", "c1",
                 "--status", "CONFIRMED", "--reviewer", "bob",
                 "--coi", "none"]) == 1
    capsys.readouterr()
    assert main(["claims-set-status", "--db", db, "--id", "c1",
                 "--status", "CONFIRMED", "--evidence-ref", "ledger:1",
                 "--reviewer", "bob", "--coi", ""]) == 1
    capsys.readouterr()
    # valid transition with multiple evidence refs
    assert main(["claims-set-status", "--db", db, "--id", "c1",
                 "--status", "CONFIRMED", "--evidence-ref", "ledger:1",
                 "--evidence-ref", "ledger:2", "--reviewer", "bob",
                 "--coi", "no conflicts"]) == 0
    updated = json.loads(capsys.readouterr().out)
    assert updated["status"] == "CONFIRMED"
    assert updated["history"][-1]["reviewer"] == "bob"
    assert updated["history"][-1]["evidence_refs"] == ["ledger:1", "ledger:2"]
    # persisted: list shows CONFIRMED
    assert main(["claims-list", "--db", db]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["claims"][0]["status"] == "CONFIRMED"
    # invalid status rejected
    assert main(["claims-set-status", "--db", db, "--id", "c1",
                 "--status", "MAYBE", "--evidence-ref", "l", "--reviewer",
                 "bob", "--coi", "x"]) == 1
    capsys.readouterr()
