"""G1/G2 evidence bundle contract tests: signed versioned JSONL export,
verification (schema/signature/chain/trusted keys), and idempotent import."""
import json

import pytest

from nirl_omega.bundle import (
    BUNDLE_SCHEMA_VERSION,
    export_bundle,
    import_bundle,
    read_bundle,
    verify_bundle,
    write_bundle,
)
from nirl_omega.ledger import Ledger, generate_seed, public_key_of

REC = {"claim_id": "c", "status": "PASS", "evidence_level": "E1",
       "raw_result": {"v": 1}, "limitations": "synthetic test record"}


def _ledger(tmp_path, n=3):
    seed = generate_seed()
    led = Ledger(tmp_path / "src.jsonl", signing_seed=seed)
    for i in range(n):
        led.append({**REC, "claim_id": f"c{i}", "raw_result": {"v": i}})
    return led, seed


def test_export_verify_roundtrip_and_chain(tmp_path):
    led, seed = _ledger(tmp_path, 3)
    records = export_bundle(led.records(), signing_seed=seed, producer="nirl-lab")
    assert len(records) == 3
    assert all(r["schema_version"] == BUNDLE_SCHEMA_VERSION for r in records)
    assert all(r["producer"] == "nirl-lab" for r in records)
    assert [r["sequence"] for r in records] == [0, 1, 2]
    assert len({r["bundle_id"] for r in records}) == 1
    assert records[0]["prev_hash"] == "0" * 64
    assert records[1]["prev_hash"] == records[0]["bundle_record_hash"]
    res = verify_bundle(records, expected_public_key=public_key_of(seed))
    assert res["valid"] is True, res["errors"]
    assert res["records"] == 3 and res["bundle_id"] == records[0]["bundle_id"]
    assert res["head_hash"] == records[-1]["bundle_record_hash"]
    assert res["key_fingerprints"] == [records[0]["key_fingerprint"]]
    # file roundtrip preserves exact content
    p = tmp_path / "bundle.jsonl"
    write_bundle(p, records)
    assert read_bundle(p) == records


def test_verify_rejects_tamper_reorder_unsigned_and_bad_schema(tmp_path):
    led, seed = _ledger(tmp_path, 3)
    records = export_bundle(led.records(), signing_seed=seed)
    pk = public_key_of(seed)

    tampered = [dict(r) for r in records]
    tampered[1] = {**tampered[1],
                   "evidence": {**tampered[1]["evidence"], "raw_result": {"v": 999}}}
    res = verify_bundle(tampered)
    assert res["valid"] is False
    assert any("evidence_sha256" in e or "signature" in e or "hash" in e
               for e in res["errors"])

    reordered = [records[1], records[0], records[2]]
    assert verify_bundle(reordered)["valid"] is False

    truncated = records[:2]
    res = verify_bundle(truncated)
    assert res["valid"] is True  # internal consistency; truncation needs external anchor
    assert res["records"] == 2

    missing_sig = [{k: v for k, v in r.items() if k != "signature"}
                   for r in records]
    res = verify_bundle(missing_sig)
    assert res["valid"] is False
    assert any("unsigned" in e or "signature" in e for e in res["errors"])

    bad_version = [{**r, "schema_version": "2.0"} for r in records]
    res = verify_bundle(bad_version)
    assert res["valid"] is False
    assert any("schema_version" in e for e in res["errors"])

    # whitelist schema: unknown major rejected, 1.x accepted
    minor = [{**r, "schema_version": "1.1", "signature": r["signature"]}
             for r in records]
    # changing schema changes signed hash -> must be re-exported; verify fails
    assert verify_bundle(minor)["valid"] is False
    # trust pinning: wrong expected key rejected
    res = verify_bundle(records, expected_public_key=public_key_of(generate_seed()))
    assert res["valid"] is False
    assert any("unexpected" in e or "not trusted" in e or "key" in e.lower()
               for e in res["errors"])
    assert verify_bundle(records, trusted_public_keys=[pk])["valid"] is True
    assert verify_bundle(records, trusted_public_keys=[public_key_of(generate_seed())]
                         )["valid"] is False

    # inconsistent bundle_id across lines rejected
    mixed = [records[0], {**records[1], "bundle_id": "bdl-other"}, records[2]]
    assert verify_bundle(mixed)["valid"] is False


def test_import_into_strict_ledger_is_idempotent(tmp_path):
    src, seed = _ledger(tmp_path, 3)
    records = export_bundle(src.records(), signing_seed=seed)
    dst_seed = generate_seed()
    dst = Ledger(tmp_path / "dst.jsonl", signing_seed=dst_seed)
    res = import_bundle(records, dst)
    assert res["valid"] is True and res["imported"] == 3 and res["skipped"] == 0
    # destination ledger is strict-verifiable with its own key
    ver = dst.verify(expected_public_key=public_key_of(dst_seed))
    assert ver["valid"] is True and ver["records"] == 3
    imported = dst.records()
    assert imported[0]["claim_id"] == "c0"
    assert imported[0]["source_bundle_id"] == records[0]["bundle_id"]
    assert imported[0]["source_bundle_record_hash"] == records[0]["bundle_record_hash"]
    # second import skips already-imported records
    res2 = import_bundle(records, dst)
    assert res2["valid"] is True and res2["imported"] == 0 and res2["skipped"] == 3
    assert len(dst) == 3
    # invalid bundle imports nothing and fails closed
    bad = [dict(r) for r in records]
    bad[0] = {**bad[0], "evidence": {**bad[0]["evidence"], "claim_id": "evil"}}
    dst2 = Ledger(tmp_path / "dst2.jsonl", signing_seed=generate_seed())
    res3 = import_bundle(bad, dst2)
    assert res3["valid"] is False and res3["imported"] == 0
    assert len(dst2) == 0


def test_export_validates_inputs(tmp_path):
    led, seed = _ledger(tmp_path, 1)
    with pytest.raises(ValueError):
        export_bundle(led.records(), signing_seed=b"short")
    with pytest.raises(ValueError):
        export_bundle([], signing_seed=seed)  # empty bundle refused
    with pytest.raises(ValueError):
        read_bundle(tmp_path / "missing.jsonl")


def test_cli_bundle_roundtrip(tmp_path, capsys):
    from nirl_omega.cli import main
    from nirl_omega.ledger import save_seed_file
    src, seed = _ledger(tmp_path, 2)
    seed_path = save_seed_file(tmp_path / "seed.hex", seed)
    bundle = tmp_path / "out.jsonl"
    assert main(["bundle-export", "--ledger", str(src.path),
                 "--seed", str(seed_path), "--out", str(bundle),
                 "--producer", "cli-test"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["records"] == 2 and out["bundle_id"]
    pk_hex = public_key_of(seed).hex()
    assert main(["bundle-verify", "--bundle", str(bundle),
                 "--public-key", pk_hex]) == 0
    ver = json.loads(capsys.readouterr().out)
    assert ver["valid"] is True and ver["records"] == 2
    dst_path = tmp_path / "dst.jsonl"
    dst_seed_path = save_seed_file(tmp_path / "dst_seed.hex", generate_seed())
    assert main(["bundle-import", "--bundle", str(bundle),
                 "--ledger", str(dst_path), "--seed", str(dst_seed_path),
                 "--public-key", pk_hex]) == 0
    imp = json.loads(capsys.readouterr().out)
    assert imp["imported"] == 2 and imp["valid"] is True
    assert len(Ledger(dst_path).records()) == 2
    # tampered bundle fails verify with exit 1
    lines = bundle.read_text().splitlines()
    rec = json.loads(lines[0])
    rec["evidence"]["raw_result"] = {"v": 12345}
    lines[0] = json.dumps(rec)
    bundle.write_text("\n".join(lines) + "\n")
    assert main(["bundle-verify", "--bundle", str(bundle),
                 "--public-key", pk_hex]) == 1


def test_api_bundle_verify(tmp_path):
    from fastapi.testclient import TestClient

    from nirl_omega.api import create_app
    led, seed = _ledger(tmp_path, 2)
    records = export_bundle(led.records(), signing_seed=seed)
    c = TestClient(create_app(token="t"))
    headers = {"Authorization": "Bearer t"}
    r = c.post("/api/v1/bundles/verify", headers=headers,
               json={"records": records, "public_key_hex": public_key_of(seed).hex()})
    assert r.status_code == 200 and r.json()["valid"] is True
    assert r.json()["records"] == 2
    wrong = c.post("/api/v1/bundles/verify", headers=headers,
                   json={"records": records,
                         "public_key_hex": public_key_of(generate_seed()).hex()})
    assert wrong.status_code == 200 and wrong.json()["valid"] is False
    tampered = [dict(r) for r in records]
    tampered[0] = {**tampered[0],
                   "evidence": {**tampered[0]["evidence"], "raw_result": {"v": 404}}}
    bad = c.post("/api/v1/bundles/verify", headers=headers, json={"records": tampered})
    assert bad.status_code == 200 and bad.json()["valid"] is False
    assert c.post("/api/v1/bundles/verify", json={"records": records}).status_code == 401
