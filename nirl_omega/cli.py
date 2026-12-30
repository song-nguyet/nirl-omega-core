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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
