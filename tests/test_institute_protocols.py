"""60 logical institutes protocol registry tests: protocol scaffolding,
honesty status split, deterministic hashes, CLI and API."""
import json

import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.infinity.protocols import (
    PROTOCOLS,
    get_protocol,
    verify_protocols,
)

TOKEN = "protocols-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def test_protocol_registry_counts_hashes_and_honesty():
    assert len(PROTOCOLS) == 60
    ver = verify_protocols()
    assert ver["valid"] is True and ver["count"] == 60
    assert ver["tested"] == 17 and ver["proposed"] == 43
    assert ver["divisions"] == 6
    for p in PROTOCOLS:
        assert p["falsification_requirement"]
        assert p["methodology"] and p["acceptance_criteria"]
        assert p["evidence_levels"] == ["E0", "E1", "E2", "E3", "E4"]
        assert len(p["protocol_hash"]) == 64
        if p["status"] == "tested":
            assert p["execution"]["local_protocol"] == "tested"
        else:
            assert p["execution"]["local_protocol"] == "NOT_RUN"
            assert "proposed" in p["execution"]["note"]
    # every protocol hash is deterministic and tamper is detected
    tampered = [dict(p) for p in PROTOCOLS]
    tampered[0] = {**tampered[0], "falsification_requirement": "tampered"}
    bad = verify_protocols(tampered)
    assert bad["valid"] is False and bad["errors"]


def test_protocol_lookup_and_risk_domains():
    p = get_protocol("INST-01")
    assert p["institute_id"] == "INST-01" and p["name"] == "Quantum Physics"
    with pytest.raises(KeyError):
        get_protocol("INST-999")
    by_name = {p["name"]: p for p in PROTOCOLS}
    assert by_name["Synthetic Biology"]["risk_domain"] == "biological"
    assert by_name["Quantum Computing"]["risk_domain"] == "physical"
    assert by_name["Artificial Intelligence"]["risk_domain"] == "dual_use"
    assert by_name["Cognitive Science"]["risk_domain"] == "human_subjects"
    assert by_name["Cosmology"]["risk_domain"] == "standard"
    assert by_name["Cosmology"]["risk_policy"] == "standard governance"
    assert by_name["Synthetic Biology"]["risk_policy"]


def test_protocols_api_and_cli(capsys):
    c = TestClient(create_app(token=TOKEN))
    r = c.get("/api/v1/infinity/institutes", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 60 and body["validation"]["valid"] is True
    assert len(body["institutes"]) == 60
    assert body["institutes"][0]["institute_id"] == "INST-01"
    r = c.get("/api/v1/infinity/institutes/INST-01", headers=AUTH)
    assert r.status_code == 200 and r.json()["name"] == "Quantum Physics"
    assert c.get("/api/v1/infinity/institutes/INST-999",
                 headers=AUTH).status_code == 404
    assert c.get("/api/v1/infinity/institutes").status_code == 401

    from nirl_omega.cli import main
    assert main(["institutes60"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["count"] == 60 and out["validation"]["valid"] is True
    assert main(["institutes60", "--id", "INST-01"]) == 0
    one = json.loads(capsys.readouterr().out)
    assert one["institute_id"] == "INST-01"
    assert main(["institutes60", "--id", "INST-999"]) == 1
