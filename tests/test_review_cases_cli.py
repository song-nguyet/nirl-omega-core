"""Review-case CLI tests: create, add evidence, approve with sequential
E0-E4 gates and durable namespace persistence."""
import json

from nirl_omega.cli import main


def test_review_cases_cli_flow(tmp_path, capsys):
    db = str(tmp_path / "reviews.db")
    assert main(["review-case-add", "--db", db, "--claim-id", "claim-1",
                 "--title", "Effect X", "--author", "alice",
                 "--affiliation", "Lab A", "--agent", "agent-1"]) == 0
    case = json.loads(capsys.readouterr().out)
    cid = case["case_id"]
    assert cid.startswith("rev-") and case["current_level"] is None
    # duplicate case fails
    assert main(["review-case-add", "--db", db, "--claim-id", "claim-1",
                 "--title", "dup", "--author", "alice"]) == 1
    capsys.readouterr()
    assert main(["review-cases-list", "--db", db]) == 0
    listing = json.loads(capsys.readouterr().out)
    assert listing["count"] == 1
    assert main(["review-case-show", "--db", db, "--id", cid]) == 0
    assert json.loads(capsys.readouterr().out)["title"] == "Effect X"
    assert main(["review-case-show", "--db", db, "--id", "nope"]) == 1
    capsys.readouterr()
    # approving before evidence fails
    assert main(["review-case-approve", "--db", db, "--id", cid,
                 "--level", "E0", "--reviewer", "bob",
                 "--affiliation", "Lab B", "--coi", "no conflicts"]) == 1
    capsys.readouterr()
    # unknown evidence kind fails
    assert main(["review-case-evidence", "--db", db, "--id", cid,
                 "--kind", "bogus", "--reference", "ref:1"]) == 1
    capsys.readouterr()
    for kind in ("claim_statement", "falsification_condition"):
        assert main(["review-case-evidence", "--db", db, "--id", cid,
                     "--kind", kind, "--reference", f"ref:{kind}",
                     "--submitted-by", "alice"]) == 0
        capsys.readouterr()
    # skip level E1 fails (only E0 approvable)
    assert main(["review-case-approve", "--db", db, "--id", cid,
                 "--level", "E1", "--reviewer", "bob",
                 "--affiliation", "Lab B", "--coi", "none"]) == 1
    capsys.readouterr()
    assert main(["review-case-approve", "--db", db, "--id", cid,
                 "--level", "E0", "--reviewer", "bob",
                 "--affiliation", "Lab B", "--coi", "none"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["record"]["level"] == "E0"
    assert out["case"]["current_level"] == "E0"
    # persisted: show after reload
    assert main(["review-case-show", "--db", db, "--id", cid]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["current_level"] == "E0"
    assert len(shown["evidence"]) == 2 and len(shown["approvals"]) == 1
    # missing case errors
    assert main(["review-case-evidence", "--db", db, "--id", "nope",
                 "--kind", "claim_statement", "--reference", "r"]) == 1
    capsys.readouterr()
    assert main(["review-case-approve", "--db", db, "--id", "nope",
                 "--level", "E0", "--reviewer", "bob",
                 "--coi", "none"]) == 1
    capsys.readouterr()
