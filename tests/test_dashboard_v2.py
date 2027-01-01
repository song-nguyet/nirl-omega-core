"""Dashboard v2 tests: report-driven static render with protocols, audit,
reproducibility, runtime, ingestion, review cases, campaigns."""
import importlib.util
import json
from pathlib import Path

from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.campaign import run_campaign
from nirl_omega.ingestion import IngestionStore
from nirl_omega.ledger import Ledger, generate_seed

TOKEN = "dash-v2-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}


def _load_dashboard_module():
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "build_dashboard", root / "scripts" / "build_dashboard.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _populate(tmp_path):
    root = tmp_path
    (root / "evidence" / "ledger").mkdir(parents=True)
    lp = root / "evidence" / "ledger" / "ledger.jsonl"
    db = str(root / "runtime.db")
    audit = str(root / "audit.jsonl")
    seed = generate_seed()
    Ledger(lp, signing_seed=seed).append(
        {"claim_id": "dash", "status": "PASS", "evidence_level": "E1",
         "raw_result": {"v": 1}})
    IngestionStore(db_path=db).store_record(
        {"connector": "noaa", "status": "PASS", "source": "test",
         "license": "public domain", "payload_sha256": "c" * 64})
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db,
                              ledger_path=str(lp), audit_log_path=audit))
    r = c.post("/api/v1/infinity/workflow", headers=RESEARCHER,
               json={"title": "dash flow", "proposer": "alice"})
    pid = r.json()["project_id"]
    c.post(f"/api/v1/infinity/workflow/{pid}/advance", headers=RESEARCHER,
           json={"note": "start"})
    c.post("/api/v1/fabric/nodes", headers=RESEARCHER,
           json={"node_id": "n1", "kind": "claim", "text": "entropy",
                 "provenance": "paper:x"})
    c.post("/api/v1/memory/records", headers=RESEARCHER,
           json={"record_id": "r1", "category": "negative_result",
                 "text": "null effect", "attribution": "alice"})
    c.post("/api/v1/infinity/world-model", headers=RESEARCHER,
           json={"name": "wm", "states": [
               {"name": "x", "mean": 0.0, "variance": 1.0,
                "provenance": "p"}]})
    assert c.post("/api/v1/infinity/kalman", headers=RESEARCHER, json={
        "name": "kf", "states": ["x"], "mean": [0.0],
        "covariance": [[1.0]], "provenance": "p"}).status_code == 201
    c.post("/api/v1/review-cases", headers=RESEARCHER, json={
        "claim_id": "dash-claim", "title": "Dash claim", "author": "alice"})
    c.post("/api/v1/claims", headers=RESEARCHER, json={
        "claim_id": "dash-claim-1", "statement": "Dash claim statement",
        "provenance": "paper:test"})
    run_campaign(spec=[{"name": "photonic_interference", "seeds": [0]}],
                 ledger_path=lp, signing_seed=seed, db_path=db,
                 campaign_name="dash-campaign")
    return root, db, audit, lp


def test_dashboard_v2_includes_report_sections(tmp_path):
    mod = _load_dashboard_module()
    root, db, audit, _lp = _populate(tmp_path)
    info = mod.build_dashboard(root, db_path=db, audit_log_path=audit)
    assert info["institutes"] == 31
    assert info["engines"] == 30
    assert info["ledger_valid"] is True
    assert info["evidence_records"] == 2
    assert info["protocols_valid"] is True
    assert info["audit_present"] is True and info["audit_valid"] is True
    assert info["runtime_present"] is True
    assert info["reproduced"] == 1 and info["not_reproduced"] == 0
    assert info["fabric_nodes"] == 1 and info["workflows"] == 1
    assert info["world_models"] == 1 and info["review_cases"] == 1
    assert info["kalman_filters"] == 1
    assert info["ingestion_entries"] == 1 and info["campaigns"] == 1
    assert info["claims"] == 1
    page = (root / "frontend" / "dashboard" / "index.html").read_text()
    assert "Engines: 30" in page
    assert "Protocols valid: True" in page
    assert "Reproducibility: 1 reproduced / 0 not reproduced" in page
    assert "Audit log: present True valid True" in page
    assert "Ingestion entries: 1" in page
    assert "Review cases: 1" in page
    assert "Campaigns: 1" in page
    assert "Claims: 1" in page
    assert "Kalman filters: 1" in page
    assert "Limitations" in page
    assert "E4 independent reproduction" in page


def test_dashboard_v2_without_optional_paths(tmp_path):
    mod = _load_dashboard_module()
    (tmp_path / "evidence" / "ledger").mkdir(parents=True)
    Ledger(tmp_path / "evidence" / "ledger" / "ledger.jsonl",
           signing_seed=generate_seed()).append(
        {"claim_id": "c", "status": "PASS", "evidence_level": "E1",
         "raw_result": {"v": 1}})
    info = mod.build_dashboard(tmp_path)
    assert info["protocols_valid"] is True
    assert info["audit_present"] is False
    assert info["runtime_present"] is False
    page = (tmp_path / "frontend" / "dashboard" / "index.html").read_text()
    assert "Audit log: present False" in page
    assert "Runtime state not provided." in page


def test_cli_dashboard_with_options(tmp_path, capsys):
    from nirl_omega.cli import main
    root, db, audit, _lp = _populate(tmp_path)
    rc = main(["dashboard", "--root", str(root), "--db", db,
               "--audit-log", audit])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["runtime_present"] is True
    assert out["campaigns"] == 1
    assert (root / "frontend" / "dashboard" / "index.html").is_file()
