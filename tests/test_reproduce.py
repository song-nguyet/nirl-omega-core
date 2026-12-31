"""Reproducibility runner tests: deterministic lab experiments, signed E1
evidence records, rerun verification, CLI and API."""
import json

import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.ledger import Ledger, generate_seed, public_key_of, save_seed_file
from nirl_omega.reproduce import (
    EXPERIMENTS,
    record_experiment,
    reproduce,
    reproduce_record,
    run_experiment,
)

TOKEN = "reproduce-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}


def test_experiment_registry_run_deterministic():
    assert len(EXPERIMENTS) == 13
    r1 = run_experiment("cosmology_friedmann", seed=0)
    r2 = run_experiment("cosmology_friedmann", seed=0)
    assert r1["result_sha256"] == r2["result_sha256"]
    assert r1["result"]["status"] == "PASS"
    assert r1["experiment"] == "cosmology_friedmann" and r1["seed"] == 0
    assert reproduce("cosmology_friedmann", 0, r1["result_sha256"])["verdict"] == "REPRODUCED"
    bad = reproduce("cosmology_friedmann", 0, "0" * 64)
    assert bad["verdict"] == "NOT_REPRODUCED"
    assert bad["actual_sha256"] == r1["result_sha256"]
    with pytest.raises(ValueError):
        run_experiment("does_not_exist")
    with pytest.raises(ValueError):
        reproduce("cosmology_friedmann", 0, "not-a-sha")
    # seeded simulation changes result hash
    assert (run_experiment("quantum_chsh", seed=1)["result_sha256"]
            != run_experiment("quantum_chsh", seed=2)["result_sha256"])


def test_record_and_reproduce_from_signed_ledger(tmp_path):
    seed = generate_seed()
    led = Ledger(tmp_path / "l.jsonl", signing_seed=seed)
    res = record_experiment("photonic_interference", 0, led)
    rec = res["record"]
    assert rec["evidence_level"] == "E1"
    assert rec["status"] == "PASS"
    assert rec["random_seed"] == 0
    assert rec["raw_result"]["experiment"] == "photonic_interference"
    assert rec["raw_result"]["result_sha256"] == res["result_sha256"]
    assert len(led) == 1
    assert led.verify(expected_public_key=public_key_of(seed))["valid"] is True
    stored = led.records()[0]
    rep = reproduce_record(stored)
    assert rep["verdict"] == "REPRODUCED"
    assert rep["experiment"] == "photonic_interference"
    assert rep["seed"] == 0
    tampered = json.loads(json.dumps(stored))
    tampered["raw_result"]["result_sha256"] = "0" * 64
    assert reproduce_record(tampered)["verdict"] == "NOT_REPRODUCED"
    # record without an experiment payload -> NOT_RUN, not fabricated
    assert reproduce_record({"raw_result": {}})["verdict"] == "NOT_RUN"


def test_cli_experiment_and_reproduce(tmp_path, capsys):
    from nirl_omega.cli import main
    assert main(["experiments"]) == 0
    names = json.loads(capsys.readouterr().out)
    assert len(names) == 13 and "cosmology_friedmann" in names

    assert main(["experiment", "cosmology_friedmann", "--seed", "0"]) == 0
    run = json.loads(capsys.readouterr().out)
    digest = run["result_sha256"]
    assert reproduce("cosmology_friedmann", 0, digest)["verdict"] == "REPRODUCED"

    assert main(["reproduce", "cosmology_friedmann", "--seed", "0",
                 "--expected", digest]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] == "REPRODUCED"
    assert main(["reproduce", "cosmology_friedmann", "--seed", "0",
                 "--expected", "0" * 64]) == 1
    assert json.loads(capsys.readouterr().out)["verdict"] == "NOT_REPRODUCED"

    seed_path = save_seed_file(tmp_path / "seed.hex", generate_seed())
    ledger_path = tmp_path / "ledger.jsonl"
    assert main(["experiment", "photonic_interference", "--seed", "0",
                 "--ledger", str(ledger_path), "--seed-file", str(seed_path)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["record"]["experiment_id"].startswith("exp-photonic_interference")
    led = Ledger(ledger_path)
    assert len(led) == 1 and led.verify()["valid"] is True


def test_api_experiments_run_and_reproduce():
    c = TestClient(create_app(token=TOKEN))
    r = c.get("/api/v1/labs/experiments", headers=AUTH)
    assert r.status_code == 200 and r.json()["count"] == 13
    r = c.post("/api/v1/labs/experiments/run", headers=RESEARCHER,
               json={"name": "cosmology_friedmann", "seed": 0})
    assert r.status_code == 200
    digest = r.json()["result_sha256"]
    r = c.post("/api/v1/labs/experiments/reproduce", headers=RESEARCHER,
               json={"name": "cosmology_friedmann", "seed": 0,
                     "expected_sha256": digest})
    assert r.status_code == 200 and r.json()["verdict"] == "REPRODUCED"
    assert c.post("/api/v1/labs/experiments/run", headers=RESEARCHER,
                  json={"name": "nope"}).status_code == 404
    assert c.post("/api/v1/labs/experiments/run", headers=RESEARCHER,
                  json={"name": "cosmology_friedmann", "seed": "bad"}).status_code == 422
    assert c.post("/api/v1/labs/experiments/run", headers=AUTH,
                  json={"name": "cosmology_friedmann", "seed": 0}).status_code == 403
    assert c.post("/api/v1/labs/experiments/reproduce", headers=RESEARCHER,
                  json={"name": "cosmology_friedmann", "seed": 0,
                        "expected_sha256": "0" * 64}).json()["verdict"] == "NOT_REPRODUCED"
