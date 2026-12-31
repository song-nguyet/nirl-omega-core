"""Batch research campaign tests: multiple labs/seeds -> signed E1 ledger,
reproducibility audit, bundle + report, CLI, validation."""
import json

import pytest

from nirl_omega.bundle import read_bundle, verify_bundle
from nirl_omega.campaign import run_campaign
from nirl_omega.ledger import Ledger, generate_seed, public_key_of, save_seed_file

BUNDLE = None  # placeholder to keep imports explicit


def _spec():
    return [
        {"name": "photonic_interference", "seeds": [0, 1]},
        {"name": "cosmology_friedmann", "seeds": [0]},
    ]


def test_campaign_records_signed_evidence_bundle_and_report(tmp_path):
    seed = generate_seed()
    ledger_path = tmp_path / "ledger.jsonl"
    bundle_path = tmp_path / "bundle.jsonl"
    report_path = tmp_path / "report.md"
    summary = run_campaign(
        spec=_spec(), ledger_path=ledger_path, signing_seed=seed,
        bundle_path=bundle_path, report_path=report_path,
        campaign_name="batch-1")
    assert summary["campaign_name"] == "batch-1"
    assert summary["experiments"] == 3
    assert summary["records_recorded"] == 3
    assert summary["passed"] == 3 and summary["failed"] == 0
    assert summary["reproducibility"] == {
        "reproduced": 3, "not_reproduced": 0, "not_run": 0}
    assert summary["ledger"]["valid"] is True and summary["ledger"]["records"] == 3
    assert summary["bundle"]["valid"] is True
    assert summary["report"]["ledger_valid"] is True
    assert summary["e4"] == "NOT_RUN"
    assert len(summary["results"]) == 3
    assert summary["results"][0]["name"] == "photonic_interference"
    assert summary["results"][0]["seed"] == 0
    assert len(summary["results"][0]["result_sha256"]) == 64
    assert summary["results"][0]["record_hash"]

    led = Ledger(ledger_path)
    ver = led.verify(expected_public_key=public_key_of(seed))
    assert ver["valid"] is True and ver["records"] == 3
    bundle = read_bundle(bundle_path)
    assert len(bundle) == 3
    assert verify_bundle(bundle, expected_public_key=public_key_of(seed))["valid"]
    assert report_path.is_file()
    md = report_path.read_text()
    assert "Ledger valid: True" in md
    assert "REPRODUCED: 3" in md


def test_campaign_without_optional_outputs_and_validation(tmp_path):
    seed = generate_seed()
    lp = tmp_path / "ledger.jsonl"
    summary = run_campaign(spec=[{"name": "photonic_interference", "seeds": [2]}],
                           ledger_path=lp, signing_seed=seed)
    assert summary["bundle"] is None and summary["report_markdown"] is None
    assert summary["records_recorded"] == 1
    assert summary["reproducibility"]["reproduced"] == 1
    bad_specs = [
        [],
        [{"name": "nope", "seeds": [0]}],
        [{"name": "photonic_interference", "seeds": []}],
        [{"name": "photonic_interference", "seeds": [-1]}],
        [{"name": "photonic_interference", "seeds": [True]}],
        [{"name": "photonic_interference", "seeds": "x"}],
        "not-a-list",
    ]
    for spec in bad_specs:
        with pytest.raises((TypeError, ValueError)):
            run_campaign(spec=spec, ledger_path=tmp_path / "bad.jsonl",
                         signing_seed=seed)
    assert not (tmp_path / "bad.jsonl").exists()


def test_cli_campaign(tmp_path, capsys):
    from nirl_omega.cli import main
    seed = generate_seed()
    seed_path = save_seed_file(tmp_path / "seed.hex", seed)
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(_spec()))
    lp = tmp_path / "ledger.jsonl"
    bundle = tmp_path / "bundle.jsonl"
    report = tmp_path / "report.md"
    rc = main(["campaign", "--spec", str(spec_path),
               "--ledger", str(lp), "--seed-file", str(seed_path),
               "--bundle", str(bundle), "--report", str(report),
               "--name", "cli-campaign"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["campaign_name"] == "cli-campaign"
    assert out["records_recorded"] == 3
    assert out["reproducibility"]["reproduced"] == 3
    assert lp.is_file() and bundle.is_file() and report.is_file()
    # invalid spec / missing seed file -> exit 1
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps([{"name": "nope", "seeds": [0]}]))
    assert main(["campaign", "--spec", str(bad), "--ledger", str(lp),
                 "--seed-file", str(seed_path)]) == 1
    assert main(["campaign", "--spec", str(spec_path),
                 "--ledger", str(lp)]) == 1
