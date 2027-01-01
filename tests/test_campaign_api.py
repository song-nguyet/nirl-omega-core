"""Durable batch campaign history + API + report integration tests."""
from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.campaign import run_campaign
from nirl_omega.ledger import generate_seed
from nirl_omega.report import build_report, render_markdown

TOKEN = "campaigns-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
SPEC = [{"name": "photonic_interference", "seeds": [0]}]


def test_campaign_persists_and_is_visible_via_api_and_report(tmp_path):
    db = str(tmp_path / "runtime.db")
    lp = tmp_path / "ledger.jsonl"
    summary = run_campaign(spec=SPEC, ledger_path=lp,
                           signing_seed=generate_seed(),
                           campaign_name="durable-batch", db_path=db)
    assert summary["persisted"] is True
    cid = summary["campaign_id"]
    c = TestClient(create_app(token=TOKEN, fabric_db_path=db))
    r = c.get("/api/v1/campaigns", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 1
    item = body["campaigns"][0]
    assert item["campaign_id"] == cid
    assert item["campaign_name"] == "durable-batch"
    assert item["experiments"] == 1
    assert item["reproducibility"]["reproduced"] == 1
    r = c.get(f"/api/v1/campaigns/{cid}", headers=AUTH)
    assert r.status_code == 200
    full = r.json()
    assert full["results"][0]["name"] == "photonic_interference"
    assert full["ledger"]["valid"] is True
    assert c.get("/api/v1/campaigns/nope", headers=AUTH).status_code == 404
    assert c.get("/api/v1/campaigns").status_code == 401
    # report runtime includes campaign count
    rep = build_report(ledger_path=lp, db_path=db)
    assert rep["runtime"]["campaigns"] == 1
    md = render_markdown(rep)
    assert "Campaigns: 1" in md


def test_campaign_without_db_not_persisted_and_api_empty(tmp_path):
    lp = tmp_path / "ledger.jsonl"
    summary = run_campaign(spec=SPEC, ledger_path=lp,
                           signing_seed=generate_seed())
    assert summary["persisted"] is False
    c = TestClient(create_app(token=TOKEN))
    r = c.get("/api/v1/campaigns", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["count"] == 0
    assert r.json()["note"]
    assert c.get(f"/api/v1/campaigns/{summary['campaign_id']}",
                 headers=AUTH).status_code == 404
