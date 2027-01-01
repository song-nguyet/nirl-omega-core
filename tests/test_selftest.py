"""Self-test CLI tests: quick deterministic checks with honest NOT_RUN for
optional artifacts and FAIL + exit 1 on tampered artifacts."""
import json

from nirl_omega.cli import main
from nirl_omega.durable import DurableStore
from nirl_omega.ledger import Ledger, generate_seed
from nirl_omega.security import AuditLog


def _checks(out):
    return {c["name"]: c for c in out["checks"]}


def test_selftest_minimal_passes_with_not_run_optionals(tmp_path, capsys):
    assert main(["selftest", "--ledger", str(tmp_path / "none.jsonl")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "PASS"
    checks = _checks(out)
    assert checks["institutes"]["status"] == "PASS"
    assert checks["registries"]["status"] == "PASS"
    assert checks["protocols"]["status"] == "PASS"
    assert checks["experiments"]["status"] == "PASS"
    assert checks["engines"]["status"] == "PASS"
    assert checks["deterministic_lab"]["status"] == "PASS"
    assert checks["ledger"]["status"] == "NOT_RUN"
    assert checks["runtime"]["status"] == "NOT_RUN"
    assert checks["audit"]["status"] == "NOT_RUN"


def test_selftest_with_artifacts_and_tamper_fail(tmp_path, capsys):
    lp = tmp_path / "ledger.jsonl"
    Ledger(lp, signing_seed=generate_seed()).append(
        {"claim_id": "c", "status": "PASS", "evidence_level": "E1",
         "raw_result": {"v": 1}})
    db = tmp_path / "runtime.db"
    s = DurableStore(db)
    s.upsert_node("n1", "claim", "x", "p")
    s.close()
    ap = tmp_path / "audit.jsonl"
    AuditLog(path=ap).record("alice", "a", "ok")
    assert main(["selftest", "--ledger", str(lp), "--db", str(db),
                 "--audit-log", str(ap)]) == 0
    out = json.loads(capsys.readouterr().out)
    checks = _checks(out)
    assert out["status"] == "PASS"
    assert checks["ledger"]["status"] == "PASS"
    assert checks["runtime"]["status"] == "PASS"
    assert checks["audit"]["status"] == "PASS"
    # tampered ledger -> FAIL exit 1
    rec = json.loads(lp.read_text().splitlines()[0])
    rec["raw_result"] = {"v": 99}
    lp.write_text(json.dumps(rec) + "\n")
    assert main(["selftest", "--ledger", str(lp)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "FAIL"
    assert _checks(out)["ledger"]["status"] == "FAIL"
    # tampered audit log -> FAIL exit 1
    lines = ap.read_text().splitlines()
    ev = json.loads(lines[0])
    ev["actor"] = "mallory"
    lines[0] = json.dumps(ev)
    ap.write_text("\n".join(lines) + "\n")
    assert main(["selftest", "--ledger", str(tmp_path / "none.jsonl"),
                 "--audit-log", str(ap)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert _checks(out)["audit"]["status"] == "FAIL"
