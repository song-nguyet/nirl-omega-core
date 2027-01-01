"""End-to-end research pipeline tests: workflow (stops before independent
verification), signed E1 lab evidence, fabric, memory, optional bundle and
report; persistence and CLI roundtrip."""
import json

from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.bundle import read_bundle, verify_bundle
from nirl_omega.ledger import Ledger, generate_seed, public_key_of, save_seed_file
from nirl_omega.pipeline import run_research_pipeline

TOKEN = "pipeline-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def test_pipeline_end_to_end_with_bundle_and_report(tmp_path):
    seed = generate_seed()
    ledger_path = tmp_path / "ledger.jsonl"
    db_path = tmp_path / "runtime.db"
    bundle_path = tmp_path / "bundle.jsonl"
    report_path = tmp_path / "report.md"
    summary = run_research_pipeline(
        title="LambdaCDM age consistency check",
        proposer="alice",
        experiment="cosmology_friedmann",
        experiment_seed=0,
        ledger_path=ledger_path,
        signing_seed=seed,
        db_path=db_path,
        bundle_path=bundle_path,
        report_path=report_path,
    )
    assert summary["steps_completed"] == 16
    assert summary["step_index"] == 16
    assert summary["next_step"] == "independent_verification"
    assert summary["status"] == "AWAITING_INDEPENDENT_VERIFICATION"
    assert summary["independent_verification"] == "NOT_RUN"
    assert summary["e4"] == "NOT_RUN"
    assert summary["experiment"]["name"] == "cosmology_friedmann"
    assert summary["experiment"]["status"] == "PASS"
    assert len(summary["experiment"]["result_sha256"]) == 64
    assert summary["ledger"]["valid"] is True
    assert summary["ledger"]["records"] == 1
    assert summary["fabric"]["nodes"] == 3
    assert summary["fabric"]["edges"] == 2
    assert summary["memory"]["category"] == "unverified_hypothesis"
    assert summary["memory"]["promoted"] is False
    assert summary["bundle"]["valid"] is True
    assert summary["report"]["ledger_valid"] is True
    assert summary["report"]["reproduced"] == 1
    assert summary["report_markdown"] == str(report_path)
    review = summary["review_case"]
    assert review["case_id"].startswith("rev-")
    assert review["current_level"] is None
    assert review["approved"] is False
    assert review["missing_for_e1"] == []
    assert {"claim_statement", "falsification_condition",
            "simulation_record", "baseline_record"} <= set(review["evidence_kinds"])
    claim = summary["claim"]
    assert claim["claim_id"].startswith("CLAIM-")
    assert claim["status"] == "NOT_RUN"
    assert claim["history_len"] == 0

    # ledger persists and verifies with the pinned key
    led = Ledger(ledger_path)
    ver = led.verify(expected_public_key=public_key_of(seed))
    assert ver["valid"] is True and ver["records"] == 1
    rec = led.records()[0]
    assert rec["evidence_level"] == "E1" and rec["claim_id"].startswith("LAB-")
    # bundle verifies with exporter key
    bundle = read_bundle(bundle_path)
    assert len(bundle) == 1
    assert verify_bundle(bundle, expected_public_key=public_key_of(seed))["valid"]
    # markdown report written and audit includes reproducibility
    md = report_path.read_text()
    assert "Ledger valid: True" in md and "REPRODUCED: 1" in md
    assert "AWAITING" not in md  # report is honest about state, separate summary

    # persisted workflow/fabric/memory visible through the API after restart
    c = TestClient(create_app(token=TOKEN, fabric_db_path=str(db_path),
                              ledger_path=str(ledger_path)))
    pid = summary["project_id"]
    r = c.get(f"/api/v1/infinity/workflow/{pid}", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["step_index"] == 16 and r.json()["history_valid"] is True
    r = c.get("/api/v1/fabric/search", headers=AUTH,
              params={"q": "LambdaCDM age consistency"})
    assert r.status_code == 200 and r.json()["results"]
    r = c.get("/api/v1/memory/records", headers=AUTH,
              params={"term": "LambdaCDM"})
    assert r.status_code == 200 and r.json()["records"][0]["category"] == (
        "unverified_hypothesis")
    r = c.get(f"/api/v1/review-cases/{review['case_id']}", headers=AUTH)
    assert r.status_code == 200
    case = r.json()
    assert case["current_level"] is None
    assert case["approvals"] == []
    assert {"claim_statement", "falsification_condition",
            "simulation_record", "baseline_record"} <= {
        e["kind"] for e in case["evidence"]}
    r = c.get(f"/api/v1/claims/{claim['claim_id']}", headers=AUTH)
    assert r.status_code == 200
    got_claim = r.json()
    assert got_claim["status"] == "NOT_RUN" and got_claim["history"] == []
    assert got_claim["provenance"].startswith("pipeline:")


def test_pipeline_without_optional_outputs(tmp_path):
    seed = generate_seed()
    ledger_path = tmp_path / "ledger.jsonl"
    summary = run_research_pipeline(
        title="Photonic check", proposer="bob",
        experiment="photonic_interference", experiment_seed=0,
        ledger_path=ledger_path, signing_seed=seed)
    assert summary["bundle"] is None and summary["report_markdown"] is None
    assert summary["report"]["reproduced"] == 1
    assert summary["ledger"]["valid"] is True
    import pytest
    with pytest.raises(ValueError):
        run_research_pipeline(
            title="Bad experiment", proposer="bob",
            experiment="no_such_lab", experiment_seed=0,
            ledger_path=ledger_path, signing_seed=seed)


def test_cli_pipeline(tmp_path, capsys):
    from nirl_omega.cli import main
    seed = generate_seed()
    seed_path = save_seed_file(tmp_path / "seed.hex", seed)
    lp = tmp_path / "ledger.jsonl"
    db = tmp_path / "runtime.db"
    bundle = tmp_path / "bundle.jsonl"
    md = tmp_path / "report.md"
    rc = main(["pipeline", "--title", "CLI pipeline test", "--proposer", "alice",
               "--experiment", "cosmology_friedmann", "--experiment-seed", "0",
               "--ledger", str(lp), "--seed-file", str(seed_path),
               "--db", str(db), "--bundle", str(bundle), "--report", str(md)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "AWAITING_INDEPENDENT_VERIFICATION"
    assert out["steps_completed"] == 16
    assert lp.is_file() and db.is_file() and bundle.is_file() and md.is_file()
    # error path: missing seed-file -> exit 1
    assert main(["pipeline", "--title", "x", "--proposer", "y",
                 "--experiment", "cosmology_friedmann",
                 "--ledger", str(tmp_path / "l2.jsonl")]) == 1
