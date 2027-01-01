"""Ed25519 key management CLI tests: keygen never prints seed, refuses
overwrite, 0600 permissions; key-info fail-closed + optional ledger signer
matching."""
import json
import os

from nirl_omega.cli import main
from nirl_omega.ledger import Ledger, generate_seed, key_fingerprint, public_key_of

REC = {"claim_id": "c", "status": "PASS", "evidence_level": "E1",
       "raw_result": {"v": 1}}


def test_keygen_and_key_info_roundtrip(tmp_path, capsys):
    seed_path = tmp_path / "seed.hex"
    assert main(["keygen", "--out", str(seed_path)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["seed_file"] == str(seed_path)
    assert len(out["public_key"]) == 64 and len(out["key_fingerprint"]) == 16
    assert seed_path.is_file()
    if os.name == "posix":
        assert (seed_path.stat().st_mode & 0o777) == 0o600
    raw_seed = bytes.fromhex(seed_path.read_text().strip())
    assert out["public_key"] == public_key_of(raw_seed).hex()
    assert out["key_fingerprint"] == key_fingerprint(public_key_of(raw_seed))
    # seed value must not be printed to stdout/stderr
    assert raw_seed.hex() not in out["public_key"]
    # refuse overwrite
    assert main(["keygen", "--out", str(seed_path)]) == 1
    capsys.readouterr()
    # key-info returns same identity
    assert main(["key-info", "--seed-file", str(seed_path)]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["public_key"] == out["public_key"]
    assert info["key_fingerprint"] == out["key_fingerprint"]
    # missing seed fails closed
    assert main(["key-info", "--seed-file", str(tmp_path / "nope.hex")]) == 1
    capsys.readouterr()
    # insecure permissions fail closed (posix)
    if os.name == "posix":
        os.chmod(seed_path, 0o644)
        assert main(["key-info", "--seed-file", str(seed_path)]) == 1
        capsys.readouterr()


def test_key_info_with_ledger_matching(tmp_path, capsys):
    seed = generate_seed()
    seed_path = tmp_path / "seed.hex"
    from nirl_omega.ledger import save_seed_file
    save_seed_file(seed_path, seed)
    lp = tmp_path / "ledger.jsonl"
    led = Ledger(lp, signing_seed=seed)
    led.append(REC)
    led.append({**REC, "claim_id": "c2", "raw_result": {"v": 2}})
    assert main(["key-info", "--seed-file", str(seed_path),
                 "--ledger", str(lp)]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["ledger"]["records"] == 2
    assert info["ledger"]["matching_key"] == 2
    assert info["ledger"]["signers"] == [{
        "key_fingerprint": key_fingerprint(public_key_of(seed)),
        "public_key": public_key_of(seed).hex(), "records": 2}]
    # different key: matching 0, signers lists other fingerprint
    other_seed_path = tmp_path / "other.hex"
    assert main(["keygen", "--out", str(other_seed_path)]) == 0
    capsys.readouterr()
    assert main(["key-info", "--seed-file", str(other_seed_path),
                 "--ledger", str(lp)]) == 0
    info2 = json.loads(capsys.readouterr().out)
    assert info2["ledger"]["matching_key"] == 0
    assert info2["ledger"]["signers"][0]["records"] == 2
    # missing ledger file -> exit 1
    assert main(["key-info", "--seed-file", str(seed_path),
                 "--ledger", str(tmp_path / "missing.jsonl")]) == 1
