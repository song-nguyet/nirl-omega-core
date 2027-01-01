"""Anchored ledger verification tests: verify_against_sink, CLI anchor-verify
(file + HTTP), API /ledger/verify-checkpoint."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import ClassVar

from fastapi.testclient import TestClient

from nirl_omega.api import create_app
from nirl_omega.ledger import FileAnchorSink, Ledger, generate_seed, public_key_of

TOKEN = "anchor-verify-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
REC = {"claim_id": "c", "status": "PASS", "evidence_level": "E1",
       "raw_result": {"v": 1}}


def _ledger(tmp_path, n=2):
    seed = generate_seed()
    lp = tmp_path / "ledger.jsonl"
    led = Ledger(lp, signing_seed=seed)
    for i in range(n):
        led.append({**REC, "claim_id": f"c{i}", "raw_result": {"v": i}})
    return led, lp, seed


class _LatestHandler(BaseHTTPRequestHandler):
    payload: ClassVar[dict] = {}
    seen_auth: ClassVar[list] = []

    def log_message(self, *args):
        return

    def do_GET(self):
        _LatestHandler.seen_auth.append(self.headers.get("Authorization"))
        body = json.dumps(_LatestHandler.payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


def test_verify_against_sink_and_cli_file(tmp_path, capsys):
    led, lp, seed = _ledger(tmp_path)
    pk = public_key_of(seed)
    sink = FileAnchorSink(tmp_path / "anchor.jsonl")
    led.publish_anchor(sink)
    res = led.verify_against_sink(sink, expected_public_key=pk)
    assert res["valid"] is True and res["checkpoint_records"] == 2

    from nirl_omega.cli import main
    assert main(["anchor-verify", "--ledger", str(lp),
                 "--file", str(sink.path), "--public-key", pk.hex()]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["valid"] is True
    # wrong key -> exit 1
    other = public_key_of(generate_seed())
    assert main(["anchor-verify", "--ledger", str(lp),
                 "--file", str(sink.path), "--public-key", other.hex()]) == 1
    assert json.loads(capsys.readouterr().out)["valid"] is False
    # truncate ledger -> checkpoint detects missing tail
    lines = lp.read_text().splitlines()
    lp.write_text(lines[0] + "\n")
    assert main(["anchor-verify", "--ledger", str(lp),
                 "--file", str(sink.path)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["valid"] is False
    assert any("truncated" in e for e in out["errors"])
    # no checkpoint at sink -> fail
    empty = FileAnchorSink(tmp_path / "empty.jsonl")
    assert led.verify_against_sink(empty)["valid"] is False
    # CLI requires exactly one source
    assert main(["anchor-verify", "--ledger", str(lp)]) == 1
    assert main(["anchor-verify", "--ledger", str(lp), "--file",
                 str(sink.path), "--url", "https://anchor.example.org/x"]) == 1
    capsys.readouterr()


def test_anchor_verify_cli_http(tmp_path, capsys, monkeypatch):
    _LatestHandler.payload = {}
    _LatestHandler.seen_auth = []
    led, lp, seed = _ledger(tmp_path)
    cp = led.checkpoint()
    _LatestHandler.payload = cp
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _LatestHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        monkeypatch.setenv("NIRL_ANCHOR_TOKEN", "anchor-token")
        from nirl_omega.cli import main
        url = f"http://127.0.0.1:{port}/anchor"
        assert main(["anchor-verify", "--ledger", str(lp), "--url", url,
                     "--public-key", public_key_of(seed).hex()]) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["valid"] is True
        assert _LatestHandler.seen_auth == ["Bearer anchor-token"]
        # tamper ledger content -> invalid
        rec = json.loads(lp.read_text().splitlines()[0])
        rec["raw_result"] = {"v": 99}
        lp.write_text(json.dumps(rec) + "\n" +
                      "\n".join(lp.read_text().splitlines()[1:]) + "\n")
        assert main(["anchor-verify", "--ledger", str(lp), "--url", url]) == 1
        assert json.loads(capsys.readouterr().out)["valid"] is False
    finally:
        srv.shutdown()
        srv.server_close()


def test_api_ledger_verify_checkpoint(tmp_path):
    led, lp, seed = _ledger(tmp_path, 2)
    cp = led.checkpoint()
    pk_hex = public_key_of(seed).hex()
    c = TestClient(create_app(token=TOKEN, ledger_path=str(lp)))
    r = c.post("/api/v1/ledger/verify-checkpoint", headers=AUTH,
               json={"checkpoint": cp, "public_key_hex": pk_hex})
    assert r.status_code == 200 and r.json()["valid"] is True
    assert c.post("/api/v1/ledger/verify-checkpoint", headers=AUTH,
                  json={"checkpoint": cp,
                        "public_key_hex": public_key_of(generate_seed()).hex()}
                  ).json()["valid"] is False
    assert c.post("/api/v1/ledger/verify-checkpoint",
                  json={"checkpoint": cp}).status_code == 401
    assert c.post("/api/v1/ledger/verify-checkpoint", headers=AUTH,
                  json={"checkpoint": cp,
                        "public_key_hex": "zz"}).status_code == 422
    # tampered checkpoint signature -> invalid / error handled
    bad_cp = json.loads(json.dumps(cp))
    bad_cp["signature"] = "00" * 64
    r = c.post("/api/v1/ledger/verify-checkpoint", headers=AUTH,
               json={"checkpoint": bad_cp})
    assert r.status_code == 200 and r.json()["valid"] is False
    # truncate ledger: anchored checkpoint catches it
    lines = lp.read_text().splitlines()
    lp.write_text(lines[0] + "\n")
    r = c.post("/api/v1/ledger/verify-checkpoint", headers=AUTH,
               json={"checkpoint": cp, "public_key_hex": pk_hex})
    assert r.status_code == 200 and r.json()["valid"] is False
    assert any("truncated" in e for e in r.json()["errors"])
    # missing ledger file -> 404
    c2 = TestClient(create_app(token=TOKEN,
                               ledger_path=str(tmp_path / "missing.jsonl")))
    assert c2.post("/api/v1/ledger/verify-checkpoint", headers=AUTH,
                   json={"checkpoint": cp}).status_code == 404
