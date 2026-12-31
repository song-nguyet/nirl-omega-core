"""nirl-omega CLI."""
from __future__ import annotations

import argparse
import json


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="nirl-omega")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", help="federation queries + simulation labs -> signed evidence")
    sub.add_parser("institutes", help="validate the 31 institutes")
    sub.add_parser("compute", help="hardware/compute adapter honesty report")
    sub.add_parser("bench", help="run the benchmark framework, print JSON")
    sub.add_parser("dashboard", help="render frontend/dashboard/index.html")
    sub.add_parser("neuralese", help="fetch read-only Neuralese target SHAs")
    sub.add_parser("engines", help="list the Omega-Infinity engine registry")
    verify_p = sub.add_parser("verify", help="strictly verify the evidence ledger")
    verify_p.add_argument("--ledger", default="evidence/ledger/ledger.jsonl",
                          help="path to the evidence ledger JSONL file")
    args = ap.parse_args(argv)
    if args.cmd == "run":
        from .runner import main as run_main
        run_main()
    elif args.cmd == "institutes":
        from .institutes import validate_institutes
        print(json.dumps(validate_institutes(), indent=1))
    elif args.cmd == "compute":
        from .systems import compute_adapters
        print(json.dumps(compute_adapters(), indent=1))
    elif args.cmd == "bench":
        from .benchmarks import run_benchmarks
        print(json.dumps(run_benchmarks(), indent=1, default=str))
    elif args.cmd == "dashboard":
        import runpy
        runpy.run_path("scripts/build_dashboard.py", run_name="__main__")
    elif args.cmd == "neuralese":
        from .neuralese_integration import fetch_all
        print(json.dumps(fetch_all(), indent=1, default=str))
    elif args.cmd == "engines":
        from .infinity import ENGINE_META
        print(json.dumps(ENGINE_META, indent=1, default=str))
    elif args.cmd == "verify":
        from .ledger import Ledger
        result = Ledger(args.ledger).verify()
        print(json.dumps(result, indent=1, default=str))
        return 0 if result.get("valid") else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
