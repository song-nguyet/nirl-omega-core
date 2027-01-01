"""Research report generator tests: integrated audit report from real ledger,
durable runtime, reproducibility reruns, Markdown rendering, CLI and API."""
import json

from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.ledger import Ledger, generate_seed
from nirl_omega.report import build_report, render_markdown
from nirl_omega.reproduce import record_experiment

TOKEN = "report-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
RESEARCHER = {**AUTH, "X-NIRL-Role": "researcher"}


def _report_ledger(tmp_path):
    led = Ledger(tmp_path / "ledger.jsonl", signing_seed=generate_seed())
    record_experiment("photonic_interference", 0, led)
    led.append({
        "claim_id": "BAD-REPRO", "status": "PASS", "evidence_level": "E1",
        "raw_result": {"experiment": "photonic_interference", "seed": 0,
                       "result_sha256": "0" * 64},
        "limitations": ["intentional mismatch for report test"],
    })
    return led


def test_build_report_with_reproducibility_audit(tmp_path):
    led = _report_ledger(tmp_path)
    rep = build_report(ledger_path=led.path, root=tmp_path)
    assert rep["metadata"]["repo"] == "nirl-omega-core"
    assert rep["metadata"]["installed_version"]
    assert rep["institutes"]["valid"] is True and rep["institutes"]["count"] == 31
    assert rep["registries"]["layers"] == 15
    assert rep["registries"]["institutes"] == 60
    assert rep["registries"]["institutes_proposed"] == 43
    assert rep["registries"]["engines"] == 30
    led_sec = rep["ledger"]
    assert led_sec["exists"] is True
    assert led_sec["verify"]["valid"] is True
    assert led_sec["records"] == 2
    assert led_sec["by_status"]["PASS"] == 2
    assert led_sec["by_level"]["E1"] == 2
    repro = led_sec["reproducibility"]
    assert repro["checked"] == 2
    assert repro["reproduced"] == 1
    assert repro["failed"] == 1
    assert repro["not_run"] == 0
    verdicts = {r["verdict"] for r in repro["results"]}
    assert verdicts == {"REPRODUCED", "NOT_REPRODUCED"}
    assert rep["runtime"]["present"] is False
    assert any("E4" in x for x in rep["limitations"])

    md = render_markdown(rep)
    assert "# NIRL" in md and "## Ledger" in md and "## Reproducibility" in md
    assert "Ledger valid: True" in md
    assert "NOT_REPRODUCED" in md
    assert "60 logical institutes" in md
    assert "43 proposed" in md
    assert "E4" in md


def test_report_includes_durable_runtime(tmp_path):
    db = str(tmp_path / "runtime.db")
    lp = tmp_path / "ledger.jsonl"
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db, ledger_path=str(lp)))
    led = Ledger(lp, signing_seed=generate_seed())
    record_experiment("cosmology_friedmann", 0, led)
    r = c.post("/api/v1/infinity/workflow", headers=RESEARCHER,
               json={"title": "report test", "proposer": "alice"})
    pid = r.json()["project_id"]
    c.post(f"/api/v1/infinity/workflow/{pid}/advance", headers=RESEARCHER,
           json={"note": "start"})
    c.post("/api/v1/fabric/nodes", headers=RESEARCHER,
           json={"node_id": "n1", "kind": "claim", "text": "entropy",
                 "provenance": "paper:x"})
    c.post("/api/v1/fabric/edges", headers=RESEARCHER,
           json={"src": "n1", "dst": "n1", "relation": "supports",
                 "provenance": "paper:x"})
    c.post("/api/v1/memory/records", headers=RESEARCHER,
           json={"record_id": "r1", "category": "negative_result",
                 "text": "null effect", "attribution": "alice"})
    wm = c.post("/api/v1/infinity/world-model", headers=RESEARCHER,
                json={"name": "wm", "states": [
                    {"name": "x", "mean": 0.0, "variance": 1.0,
                     "provenance": "p"}]}).json()["model_id"]
    c.post(f"/api/v1/infinity/world-model/{wm}/observe", headers=RESEARCHER,
           json={"name": "x", "value": 2.0, "observation_variance": 1.0,
                 "provenance": "s"})
    c.post("/api/v1/infinity/observatory/indicators", headers=RESEARCHER,
           json={"indicator_id": "gdp", "name": "GDP", "unit": "USD",
                 "provenance": "src"})
    c.post("/api/v1/infinity/observatory/indicators/gdp/observations",
           headers=RESEARCHER,
           json={"year": 2000, "value": 10, "source": "src"})

    rep = build_report(ledger_path=lp, db_path=db, root=tmp_path)
    rt = rep["runtime"]
    assert rt["present"] is True
    assert rt["fabric_nodes"] == 1 and rt["fabric_edges"] == 1
    assert rt["memory_records"] == 1
    assert rt["workflows"] == 1 and rt["workflows_valid"] == 1
    assert rt["world_models"] == 1 and rt["world_models_valid"] == 1
    assert rt["observatory"]["indicators"] == 1
    assert rt["observatory"]["observations"] == 1
    md = render_markdown(rep)
    assert "Fabric nodes: 1" in md and "Workflows: 1" in md
    assert "Observatory indicators: 1" in md

    # API endpoint with the same signed ledger + persisted runtime
    c2 = TestClient(create_app(token=TOKEN, ledger_path=str(lp), fabric_db_path=db))
    r = c2.get("/api/v1/report", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["ledger"]["verify"]["valid"] is True
    assert body["ledger"]["records"] == 1
    assert body["runtime"]["present"] is True
    assert body["runtime"]["workflows"] == 1
    assert c2.get("/api/v1/report").status_code == 401


def test_cli_report_writes_markdown(tmp_path, capsys):
    from nirl_omega.cli import main
    led = _report_ledger(tmp_path)
    md_path = tmp_path / "report.md"
    rc = main(["report", "--ledger", str(led.path), "--out", str(md_path)])
    assert rc == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["status"] == "WROTE" and summary["ledger_valid"] is True
    assert summary["records"] == 2 and summary["reproduced"] == 1
    assert md_path.is_file()
    text = md_path.read_text()
    assert "Ledger valid: True" in text and "NOT_REPRODUCED" in text
    # without --out, JSON report is printed
    assert main(["report", "--ledger", str(led.path)]) == 0
    full = json.loads(capsys.readouterr().out)
    assert full["ledger"]["records"] == 2
