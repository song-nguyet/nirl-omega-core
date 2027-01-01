"""Quick deterministic self-test suite for the core package.

Checks registries/protocols/engines/experiment registry, runs one fast
deterministic lab twice to verify repeatable hash, and verifies optional
artifacts (ledger, runtime SQLite db, audit log) fail-closed when present.
Optional artifacts that are not supplied/absent are reported NOT_RUN.
"""
from __future__ import annotations

from pathlib import Path

from .durable import DurableStore
from .infinity import ENGINE_META, ENGINES, validate_registries
from .infinity.protocols import verify_protocols
from .institutes import validate_institutes
from .ledger import Ledger
from .reproduce import EXPERIMENTS, run_experiment
from .security import AuditLog


def run_selftest(ledger_path=None, db_path=None, audit_log_path=None) -> dict:
    checks: list[dict] = []

    def add(name, status, detail=""):
        checks.append({"name": name, "status": status, "detail": detail})

    inst = validate_institutes()
    add("institutes", "PASS" if inst.get("valid") else "FAIL",
        f"count={inst.get('count')}")

    reg = validate_registries()
    ok = (reg["layers"] == 15 and reg["institutes"] == 60
          and reg["scales"] == 12 and reg["foundations"] == 10
          and reg["institutes_tested"] == 17
          and reg["institutes_proposed"] == 43)
    add("registries", "PASS" if ok else "FAIL",
        f"layers={reg['layers']} institutes={reg['institutes']}")

    prot = verify_protocols()
    add("protocols", "PASS" if prot.get("valid") and prot.get("count") == 60
        else "FAIL", f"count={prot.get('count')}")

    add("experiments", "PASS" if len(EXPERIMENTS) == 13 else "FAIL",
        f"count={len(EXPERIMENTS)}")

    try:
        engine = ENGINES["falsification"]
        fals = engine(predicted=1.0, observed=2.0,  # type: ignore[operator]
                      tolerance=0.1)
        eng_ok = len(ENGINE_META) == 30 and fals.get("verdict") == "FALSIFIED"
        add("engines", "PASS" if eng_ok else "FAIL",
            f"count={len(ENGINE_META)}")
    except Exception as exc:  # noqa: BLE001 - selftest records failure
        add("engines", "FAIL", str(exc))

    try:
        r1 = run_experiment("photonic_interference", seed=0)
        r2 = run_experiment("photonic_interference", seed=0)
        same = r1["result_sha256"] == r2["result_sha256"]
        add("deterministic_lab",
            "PASS" if same and r1["status"] == "PASS" else "FAIL",
            f"result_sha256={r1['result_sha256'][:16]}")
    except Exception as exc:  # noqa: BLE001 - selftest records failure
        add("deterministic_lab", "FAIL", str(exc))

    # optional ledger
    if not ledger_path or not Path(ledger_path).is_file():
        add("ledger", "NOT_RUN", "ledger file not provided/found")
    else:
        try:
            result = Ledger(ledger_path).verify()
            add("ledger", "PASS" if result.get("valid") else "FAIL",
                f"records={result.get('records')} "
                f"errors={(result.get('errors') or [])[:3]}")
        except Exception as exc:  # noqa: BLE001 - selftest records failure
            add("ledger", "FAIL", str(exc))

    # optional runtime db
    if not db_path or not Path(db_path).is_file():
        add("runtime", "NOT_RUN", "runtime db not provided/found")
    else:
        try:
            store = DurableStore(db_path)
            try:
                check = store.integrity_check()
            finally:
                store.close()
            add("runtime", "PASS" if check.get("ok") else "FAIL",
                f"schema={check.get('schema_version')}")
        except Exception as exc:  # noqa: BLE001 - selftest records failure
            add("runtime", "FAIL", str(exc))

    # optional audit log
    if not audit_log_path or not Path(audit_log_path).is_file():
        add("audit", "NOT_RUN", "audit log not provided/found")
    else:
        try:
            log = AuditLog(path=audit_log_path)
            result = log.verify_chain()
            add("audit", "PASS" if result.get("valid") else "FAIL",
                f"events={result.get('events')}")
        except ValueError as exc:
            add("audit", "FAIL", str(exc))

    failed = [c["name"] for c in checks if c["status"] == "FAIL"]
    return {"status": "FAIL" if failed else "PASS",
            "failed": failed, "checks": checks}
