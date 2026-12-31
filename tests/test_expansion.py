"""Expansion 3.2.0 tests: new engines, external HTTP anchor sink, expanded API,
CLI verify/engines, numpy-2 compatibility."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar

import numpy as np
import pytest
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.infinity import ENGINE_META, ENGINES
from nirl_omega.infinity import engines as E
from nirl_omega.ledger import (
    HttpAnchorSink,
    Ledger,
    LedgerError,
    generate_seed,
    public_key_of,
)

TOKEN = "expansion-test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}
REVIEWER = {**AUTH, "X-NIRL-Role": "reviewer"}

REC = {"claim_id": "c", "status": "PASS", "evidence_level": "E1",
       "raw_result": {"v": 1}}


# ---------------------------------------------------------------- engines
def test_six_new_engines_registered():
    assert len(ENGINES) == 26 and len(ENGINE_META) == 26
    for name in ("bootstrap_ci", "multiple_testing", "ols_regression",
                 "graph_metrics", "bayesian_update", "changepoint"):
        assert name in ENGINES and ENGINE_META[name]["status"] == "tested"


def test_new_engines_measured():
    rng = np.random.default_rng(1)
    s = rng.normal(5, 1, 300)
    ci = E.bootstrap_ci(s, n_boot=300, seed=0)
    assert ci["ci_low"] < ci["mean"] < ci["ci_high"]
    ci2 = E.bootstrap_ci(s, n_boot=300, seed=0)
    assert (ci2["mean"], ci2["ci_low"], ci2["ci_high"]) == (
        ci["mean"], ci["ci_low"], ci["ci_high"])  # seeded determinism

    mt = E.multiple_testing([0.001, 0.01, 0.5], alpha=0.05)
    assert mt["rejected"] == [True, True, False]
    assert mt["q_values"][2] == pytest.approx(0.5, abs=1e-12)

    ols = E.ols_regression([1, 2, 3, 4], [3, 5, 7, 9])
    assert ols["slope"] == pytest.approx(2.0)
    assert ols["intercept"] == pytest.approx(1.0)
    assert ols["r2"] == pytest.approx(1.0)
    with pytest.raises(ValueError):
        E.ols_regression([1, 1, 1], [1, 2, 3])

    gm = E.graph_metrics([["a", "b"], ["b", "c"], ["c", "a"]],
                         nodes=["a", "b", "c", "d"])
    assert gm["nodes"] == 4 and gm["edges"] == 3
    assert gm["components"] == 2 and gm["isolated"] == ["d"]
    assert gm["out_degree"]["a"] == 1

    b = E.bayesian_update(7, 10, prior_a=1.0, prior_b=1.0)
    assert b["posterior_alpha"] == pytest.approx(8.0)
    assert b["posterior_beta"] == pytest.approx(4.0)
    assert b["posterior_mean"] == pytest.approx(8 / 12)

    cp = E.changepoint([0.0] * 20 + [1.0] * 20)
    assert cp["index"] == 20
    assert cp["mean_left"] == pytest.approx(0.0)
    assert cp["mean_right"] == pytest.approx(1.0)


# ---------------------------------------------------------------- anchor
class _AnchorHandler(BaseHTTPRequestHandler):
    stored: ClassVar[list] = []
    auth_seen: ClassVar[list] = []

    def log_message(self, *args):  # silence test server
        return

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n)
        _AnchorHandler.auth_seen.append(self.headers.get("Authorization"))
        cp = json.loads(body)
        _AnchorHandler.stored.append(cp)
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(cp).encode())

    def do_GET(self):
        if self.path.rstrip("/").endswith("/latest") and _AnchorHandler.stored:
            payload = json.dumps(_AnchorHandler.stored[-1]).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)
        else:
            self.send_response(404)
            self.end_headers()


def test_http_anchor_sink_publish_fetch_and_verify(tmp_path):
    _AnchorHandler.stored = []
    _AnchorHandler.auth_seen = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _AnchorHandler)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        seed = generate_seed()
        led = Ledger(tmp_path / "l.jsonl", signing_seed=seed)
        for i in range(3):
            led.append({**REC, "claim_id": f"c{i}", "raw_result": {"v": i}})
        sink = HttpAnchorSink(f"http://127.0.0.1:{port}/anchor",
                              token="test-anchor-token")
        cp = led.publish_anchor(sink)
        assert _AnchorHandler.auth_seen == ["Bearer test-anchor-token"]
        latest = sink.fetch_latest()
        assert latest["head_hash"] == cp["head_hash"]
        assert latest["records"] == 3
        res = led.verify_against_checkpoint(
            latest, expected_public_key=public_key_of(seed))
        assert res["valid"] is True, res["errors"]
    finally:
        srv.shutdown()
        srv.server_close()


def test_http_anchor_sink_refuses_insecure_remote_url():
    with pytest.raises(LedgerError):
        HttpAnchorSink("http://example.com/anchor")
    # https and loopback http are accepted
    assert HttpAnchorSink("https://anchor.example.org/ledger").url.endswith("/ledger")
    assert HttpAnchorSink("http://127.0.0.1:9/anchor").url.endswith("/anchor")


# ---------------------------------------------------------------- API
def test_api_engines_list_and_run():
    c = TestClient(create_app(token=TOKEN))
    r = c.get("/api/v1/infinity/engines", headers=AUTH)
    assert r.status_code == 200 and r.json()["count"] == 26
    r = c.post("/api/v1/infinity/engines/run", headers=RESEARCHER,
               json={"name": "falsification",
                     "params": {"predicted": 1.0, "observed": 2.0, "tolerance": 0.1}})
    assert r.status_code == 200
    assert r.json()["result"]["verdict"] == "FALSIFIED"
    assert c.post("/api/v1/infinity/engines/run", headers=RESEARCHER,
                  json={"name": "does_not_exist"}).status_code == 404
    assert c.post("/api/v1/infinity/engines/run", headers=RESEARCHER,
                  json={"name": "falsification", "params": {"bogus": 1}}).status_code == 422
    # viewer cannot trigger compute
    assert c.post("/api/v1/infinity/engines/run", headers=AUTH,
                  json={"name": "simulation", "params": {"steps": 10}}).status_code == 403


def test_api_workflow_lifecycle_and_governance():
    c = TestClient(create_app(token=TOKEN))
    r = c.post("/api/v1/infinity/workflow", headers=RESEARCHER,
               json={"title": "dark energy test", "proposer": "alice"})
    assert r.status_code == 201
    pid = r.json()["project_id"]
    r = c.get(f"/api/v1/infinity/workflow/{pid}", headers=AUTH)
    assert r.status_code == 200 and r.json()["step_index"] == 0
    r = c.post(f"/api/v1/infinity/workflow/{pid}/advance", headers=RESEARCHER,
               json={"note": "scope fixed"})
    assert r.status_code == 200 and r.json()["step"] == "question_registration"
    assert c.get("/api/v1/infinity/workflow/nope", headers=AUTH).status_code == 404
    # human_review step without note is refused
    assert c.post("/api/v1/infinity/governance/gate", headers=RESEARCHER,
                  json={"domain_risk": "biological"}).json()["status"] == "BLOCKED"
    assert c.post("/api/v1/infinity/governance/gate", headers=RESEARCHER,
                  json={"domain_risk": "biological", "human_approved": True}
                  ).json()["status"] == "ALLOWED_WITH_APPROVAL"


def test_api_fabric_and_memory_persist(tmp_path):
    db = str(tmp_path / "fabric.db")
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    r = c.post("/api/v1/fabric/nodes", headers=RESEARCHER,
               json={"node_id": "n1", "kind": "claim",
                     "text": "quantum entanglement correlation", "provenance": "paper:x"})
    assert r.status_code == 201
    r = c.post("/api/v1/fabric/nodes", headers=RESEARCHER,
               json={"node_id": "n2", "kind": "claim",
                     "text": "climate ocean temperature", "provenance": "dataset:y"})
    assert r.status_code == 201
    r = c.post("/api/v1/fabric/edges", headers=RESEARCHER,
               json={"src": "n1", "dst": "n2", "relation": "causes",
                     "provenance": "correlation only"})
    assert r.status_code == 422
    r = c.post("/api/v1/fabric/edges", headers=RESEARCHER,
               json={"src": "n1", "dst": "n2", "relation": "relates_to",
                     "provenance": "analysis"})
    assert r.status_code == 201
    r = c.get("/api/v1/fabric/search", headers=AUTH,
              params={"q": "quantum entanglement"})
    assert r.status_code == 200
    assert r.json()["results"][0]["node_id"] == "n1"

    r = c.post("/api/v1/memory/records", headers=RESEARCHER,
               json={"record_id": "r1", "category": "unverified_hypothesis",
                     "text": "X causes Y", "attribution": "alice"})
    assert r.status_code == 201
    body = {"evidence_ref": "ev:1", "reviewer": "bob", "proposer": "alice"}
    assert c.post("/api/v1/memory/records/r1/promote", headers=RESEARCHER,
                  json=body).status_code == 403
    r = c.post("/api/v1/memory/records/r1/promote", headers=REVIEWER, json=body)
    assert r.status_code == 200 and r.json()["status"] == "PROMOTED"
    r = c.get("/api/v1/memory/records", headers=AUTH, params={"term": "causes"})
    assert r.status_code == 200 and r.json()["records"][0]["record_id"] == "r1"

    # restart with same db path: nodes and memory survive
    c2 = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    r = c2.get("/api/v1/fabric/search", headers=AUTH,
               params={"q": "quantum entanglement"})
    assert r.json()["results"][0]["node_id"] == "n1"
    r = c2.get("/api/v1/memory/records", headers=AUTH, params={"term": "causes"})
    assert r.json()["records"][0]["category"] == "verified"


def test_api_ledger_verify_signed_and_tampered(tmp_path):
    lp = tmp_path / "l.jsonl"
    seed = generate_seed()
    led = Ledger(lp, signing_seed=seed)
    led.append(REC)
    c = TestClient(create_app(token=TOKEN, ledger_path=str(lp)))
    r = c.get("/api/v1/ledger/verify", headers=AUTH)
    assert r.status_code == 200 and r.json()["valid"] is True
    assert r.json()["records"] == 1
    # tamper
    rec = json.loads(lp.read_text().splitlines()[0])
    rec["raw_result"] = {"v": 999}
    lp.write_text(json.dumps(rec) + "\n")
    r = c.get("/api/v1/ledger/verify", headers=AUTH)
    assert r.status_code == 200 and r.json()["valid"] is False
    # missing ledger is an explicit 404
    c2 = TestClient(create_app(token=TOKEN, ledger_path=str(tmp_path / "nope.jsonl")))
    assert c2.get("/api/v1/ledger/verify", headers=AUTH).status_code == 404


# ---------------------------------------------------------------- CLI
def test_cli_verify_and_engines(tmp_path, capsys):
    from nirl_omega.cli import main
    lp = tmp_path / "l.jsonl"
    led = Ledger(lp, signing_seed=generate_seed())
    led.append(REC)
    assert main(["verify", "--ledger", str(lp)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["valid"] is True and out["records"] == 1
    rec = json.loads(lp.read_text().splitlines()[0])
    rec["raw_result"] = {"v": 7}
    lp.write_text(json.dumps(rec) + "\n")
    assert main(["verify", "--ledger", str(lp)]) == 1
    capsys.readouterr()
    assert main(["engines"]) == 0
    engines = json.loads(capsys.readouterr().out)
    assert len(engines) == 26


# ---------------------------------------------------------------- numpy 2
def test_friedmann_age_uses_numpy2_safe_trapezoid():
    from nirl_omega.labs import cosmology_friedmann
    r = cosmology_friedmann()
    assert r["status"] == "PASS"
    assert 13.5 < r["result"]["age_gyr"] < 14.1


# ---------------------------------------------------------------- anchor CLI
def test_cli_anchor_publishes_checkpoint(tmp_path, capsys, monkeypatch):
    _AnchorHandler.stored = []
    _AnchorHandler.auth_seen = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _AnchorHandler)
    port = srv.server_address[1]
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        from nirl_omega.cli import main
        from nirl_omega.ledger import save_seed_file
        seed = generate_seed()
        seed_path = save_seed_file(tmp_path / "seed.hex", seed)
        lp = tmp_path / "l.jsonl"
        led = Ledger(lp, signing_seed=seed)
        led.append(REC)
        led.append({**REC, "claim_id": "c2", "raw_result": {"v": 2}})
        monkeypatch.setenv("NIRL_ANCHOR_TOKEN", "env-anchor-token")
        rc = main(["anchor", "--ledger", str(lp), "--seed", str(seed_path),
                   "--url", f"http://127.0.0.1:{port}/anchor"])
        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert out["head_hash"] == led.head_hash() and out["records"] == 2
        assert _AnchorHandler.auth_seen == ["Bearer env-anchor-token"]
        assert _AnchorHandler.stored[-1]["head_hash"] == led.head_hash()
        # missing seed file fails closed with exit code 1
        rc = main(["anchor", "--ledger", str(lp), "--seed", str(tmp_path / "no.hex"),
                   "--url", f"http://127.0.0.1:{port}/anchor"])
        assert rc == 1
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------- dashboard
def test_dashboard_builds_from_real_data(tmp_path):
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "build_dashboard", root / "scripts" / "build_dashboard.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    (tmp_path / "evidence" / "ledger").mkdir(parents=True)
    led = Ledger(tmp_path / "evidence" / "ledger" / "ledger.jsonl",
                 signing_seed=generate_seed())
    led.append(REC)
    info = mod.build_dashboard(tmp_path)
    assert info["institutes"] == 31
    assert info["engines"] == 26
    assert info["evidence_records"] == 1
    assert info["ledger_valid"] is True
    page = (tmp_path / "frontend" / "dashboard" / "index.html").read_text()
    assert "Engines: 26" in page and "Ledger valid: True" in page
    assert "Ledger head:" in page
