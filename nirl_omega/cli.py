"""nirl-omega CLI."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="nirl-omega")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run", help="federation queries + simulation labs -> signed evidence")
    sub.add_parser("institutes", help="validate the 31 institutes")
    sub.add_parser("compute", help="hardware/compute adapter honesty report")
    sub.add_parser("bench", help="run the benchmark framework, print JSON")
    dash = sub.add_parser("dashboard", help="render frontend/dashboard/index.html")
    dash.add_argument("--root", default=".")
    dash.add_argument("--db", default=None)
    dash.add_argument("--audit-log", default=None)
    dash.add_argument("--ledger", default=None)
    sub.add_parser("neuralese", help="fetch read-only Neuralese target SHAs")
    sub.add_parser("engines", help="list the Omega-Infinity engine registry")
    verify_p = sub.add_parser("verify", help="strictly verify the evidence ledger")
    verify_p.add_argument("--ledger", default="evidence/ledger/ledger.jsonl",
                          help="path to the evidence ledger JSONL file")
    anchor_p = sub.add_parser(
        "anchor", help="sign a ledger checkpoint and publish it to an HTTP anchor")
    anchor_p.add_argument("--ledger", default="evidence/ledger/ledger.jsonl",
                          help="path to the signed evidence ledger JSONL file")
    anchor_p.add_argument("--seed", required=True,
                          help="path to the 0600 Ed25519 signing seed file (outside repo)")
    anchor_p.add_argument("--url", required=True,
                          help="HTTPS anchor endpoint (loopback HTTP allowed for dev)")
    be = sub.add_parser("bundle-export",
                        help="export evidence ledger records as a signed bundle")
    be.add_argument("--ledger", default="evidence/ledger/ledger.jsonl")
    be.add_argument("--seed", required=True,
                    help="path to the 0600 Ed25519 exporter seed file")
    be.add_argument("--out", required=True, help="output JSONL bundle path")
    be.add_argument("--producer", default="nirl-omega-core")
    bv = sub.add_parser("bundle-verify",
                        help="verify a signed evidence bundle")
    bv.add_argument("--bundle", required=True)
    bv.add_argument("--public-key", default=None,
                    help="expected exporter public key (hex) to pin signer")
    bi = sub.add_parser("bundle-import",
                        help="verify a bundle and append it to a strict ledger")
    bi.add_argument("--bundle", required=True)
    bi.add_argument("--ledger", default="evidence/ledger/ledger.jsonl")
    bi.add_argument("--seed", required=True,
                    help="path to the 0600 Ed25519 signing seed of target ledger")
    bi.add_argument("--public-key", default=None,
                    help="expected exporter public key (hex) to pin signer")
    sub.add_parser("experiments", help="list deterministic lab experiments")
    ep = sub.add_parser("experiment", help="run one lab experiment (optionally record E1 evidence)")
    ep.add_argument("name")
    ep.add_argument("--seed", type=int, default=0)
    ep.add_argument("--ledger", default=None, help="ledger path to append signed evidence")
    ep.add_argument("--seed-file", default=None, help="0600 signing seed for --ledger")
    ep.add_argument("--claim-id", default=None)
    rp = sub.add_parser("reproduce", help="rerun an experiment and compare result hash")
    rp.add_argument("name")
    rp.add_argument("--seed", type=int, default=0)
    rp.add_argument("--expected", required=True, help="expected 64-char sha256 digest")
    rep = sub.add_parser("report", help="build integrated research report (JSON or Markdown)")
    rep.add_argument("--ledger", default="evidence/ledger/ledger.jsonl")
    rep.add_argument("--db", default=None, help="optional SQLite runtime/fabric db path")
    rep.add_argument("--out", default=None, help="write Markdown report to this path")
    rinfo = sub.add_parser("runtime-info", help="show runtime SQLite db info")
    rinfo.add_argument("--db", required=True)
    rb = sub.add_parser("runtime-backup", help="backup a runtime SQLite db (refuses overwrite)")
    rb.add_argument("--db", required=True)
    rb.add_argument("--out", required=True)
    rr = sub.add_parser("runtime-restore", help="restore a runtime db backup to a new path")
    rr.add_argument("--backup", required=True)
    rr.add_argument("--db", required=True)
    rexp = sub.add_parser("runtime-export",
                          help="export runtime db as checksummed JSON")
    rexp.add_argument("--db", required=True)
    rexp.add_argument("--out", required=True)
    rimp = sub.add_parser("runtime-import",
                          help="import checksummed JSON export into a new runtime db")
    rimp.add_argument("--input", required=True)
    rimp.add_argument("--db", required=True)
    kg = sub.add_parser("keygen", help="generate a 0600 Ed25519 evidence seed file")
    kg.add_argument("--out", required=True)
    ki = sub.add_parser("key-info", help="show public key/fingerprint of a seed file")
    ki.add_argument("--seed-file", required=True)
    ki.add_argument("--ledger", default=None,
                    help="optional ledger path to report signer fingerprints/matches")
    avp = sub.add_parser("anchor-verify",
                         help="verify the ledger against an anchored checkpoint")
    avp.add_argument("--ledger", default="evidence/ledger/ledger.jsonl")
    avp.add_argument("--file", default=None, help="FileAnchorSink JSONL path")
    avp.add_argument("--url", default=None, help="HttpAnchorSink base URL")
    avp.add_argument("--public-key", default=None,
                     help="expected signer public key (hex) to pin")
    ig = sub.add_parser("ingest", help="fetch or import a federation record into the ingestion cache")
    ig.add_argument("--connector", default=None)
    ig.add_argument("--input", default=None, help="JSON file with a fetched record")
    ig.add_argument("--db", default=None)
    igl = sub.add_parser("ingest-list", help="list cached ingestion entries")
    igl.add_argument("--db", default=None)
    igl.add_argument("--connector", default=None)
    igv = sub.add_parser("ingest-verify", help="verify cached ingestion entries")
    igv.add_argument("--db", default=None)
    igr = sub.add_parser("ingest-replay", help="replay a cached entry offline")
    igr.add_argument("--db", default=None)
    igr.add_argument("--id", required=True)
    av = sub.add_parser("audit-verify",
                        help="verify an API audit log JSONL hash chain")
    av.add_argument("--log", required=True)
    av.add_argument("--checkpoint", default=None)
    av.add_argument("--public-key", default=None)
    acp = sub.add_parser("audit-checkpoint",
                         help="sign an audit log checkpoint (Ed25519)")
    acp.add_argument("--log", required=True)
    acp.add_argument("--seed-file", required=True)
    acp.add_argument("--out", required=True)
    cn = sub.add_parser("connectors", help="list federation connector metadata")
    cn.add_argument("--name", default=None)
    st = sub.add_parser("selftest", help="run quick deterministic self-checks")
    st.add_argument("--ledger", default="evidence/ledger/ledger.jsonl")
    st.add_argument("--db", default=None)
    st.add_argument("--audit-log", default=None)
    rca = sub.add_parser("review-case-add", help="create a review case")
    rca.add_argument("--db", required=True)
    rca.add_argument("--claim-id", required=True)
    rca.add_argument("--title", required=True)
    rca.add_argument("--author", required=True)
    rca.add_argument("--affiliation", default="")
    rca.add_argument("--agent", action="append", default=None)
    rcl = sub.add_parser("review-cases-list", help="list review cases")
    rcl.add_argument("--db", required=True)
    rcs = sub.add_parser("review-case-show", help="show one review case")
    rcs.add_argument("--db", required=True)
    rcs.add_argument("--id", required=True)
    rce = sub.add_parser("review-case-evidence", help="add evidence to a review case")
    rce.add_argument("--db", required=True)
    rce.add_argument("--id", required=True)
    rce.add_argument("--kind", required=True)
    rce.add_argument("--reference", required=True)
    rce.add_argument("--submitted-by", default="")
    rcap = sub.add_parser("review-case-approve", help="approve a review level")
    rcap.add_argument("--db", required=True)
    rcap.add_argument("--id", required=True)
    rcap.add_argument("--level", required=True)
    rcap.add_argument("--reviewer", required=True)
    rcap.add_argument("--affiliation", default="")
    rcap.add_argument("--coi", default="")
    rcap.add_argument("--affiliated", action="store_true")
    ca = sub.add_parser("claims-add", help="register a claim in the durable registry")
    ca.add_argument("--db", required=True)
    ca.add_argument("--claim-id", required=True)
    ca.add_argument("--statement", required=True)
    ca.add_argument("--provenance", required=True)
    ca.add_argument("--source-repo", default="")
    ca.add_argument("--commit-sha", default="")
    ca.add_argument("--proposer", default="")
    cl = sub.add_parser("claims-list", help="list claims from the durable registry")
    cl.add_argument("--db", required=True)
    cs = sub.add_parser("claims-show", help="show one claim")
    cs.add_argument("--db", required=True)
    cs.add_argument("--id", required=True)
    cst = sub.add_parser("claims-set-status", help="set claim status with evidence gates")
    cst.add_argument("--db", required=True)
    cst.add_argument("--id", required=True)
    cst.add_argument("--status", required=True)
    cst.add_argument("--evidence-ref", action="append", default=None)
    cst.add_argument("--reviewer", required=True)
    cst.add_argument("--coi", default="")
    ag = sub.add_parser("agents", help="list agent role definitions")
    ag.add_argument("--id", default=None)
    i60 = sub.add_parser("institutes60",
                         help="list 60 logical institute protocol scaffolds")
    i60.add_argument("--id", default=None, help="one institute id, e.g. INST-01")
    cp = sub.add_parser("campaign",
                        help="run a batch campaign of deterministic lab experiments")
    cp.add_argument("--spec", required=True,
                    help='JSON file: [{"name": "lab", "seeds": [0, 1]}]')
    cp.add_argument("--ledger", required=True)
    cp.add_argument("--seed-file", default=None)
    cp.add_argument("--bundle", default=None)
    cp.add_argument("--report", default=None)
    cp.add_argument("--db", default=None)
    cp.add_argument("--name", default="campaign")
    pl = sub.add_parser("pipeline", help="run end-to-end research pipeline v1")
    pl.add_argument("--title", required=True)
    pl.add_argument("--proposer", required=True)
    pl.add_argument("--experiment", default="cosmology_friedmann")
    pl.add_argument("--experiment-seed", type=int, default=0)
    pl.add_argument("--ledger", required=True)
    pl.add_argument("--seed-file", default=None,
                    help="0600 Ed25519 signing seed for the evidence ledger")
    pl.add_argument("--db", default=None, help="optional SQLite runtime/fabric db")
    pl.add_argument("--bundle", default=None, help="optional output bundle JSONL path")
    pl.add_argument("--report", default=None, help="optional Markdown report path")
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
        import importlib.util
        script = (Path(__file__).resolve().parents[1] / "scripts"
                  / "build_dashboard.py")
        if not script.is_file():
            script = Path("scripts/build_dashboard.py")
        spec = importlib.util.spec_from_file_location("build_dashboard", script)
        if spec is None or spec.loader is None:
            print(json.dumps({"status": "FAILED",
                              "error": "dashboard script not found"}),
                  file=sys.stderr)
            return 1
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        print(json.dumps(mod.build_dashboard(
            args.root, db_path=args.db, audit_log_path=args.audit_log,
            ledger_path=args.ledger)))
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
    elif args.cmd == "anchor":
        from .ledger import HttpAnchorSink, Ledger, LedgerError, load_seed_file
        try:
            seed = load_seed_file(args.seed)
            ledger = Ledger(args.ledger, signing_seed=seed)
            checkpoint = ledger.publish_anchor(HttpAnchorSink(args.url))
        except (LedgerError, OSError, ValueError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}), file=sys.stderr)
            return 1
        print(json.dumps(checkpoint, indent=1, default=str))
    elif args.cmd == "bundle-export":
        from .bundle import export_bundle, write_bundle
        from .ledger import Ledger, LedgerError, load_seed_file
        try:
            if not Path(args.ledger).is_file():
                raise LedgerError(f"ledger file not found: {args.ledger}")
            seed = load_seed_file(args.seed)
            records = export_bundle(Ledger(args.ledger).records(), signing_seed=seed,
                                    producer=args.producer)
            out_path = write_bundle(args.out, records)
        except (LedgerError, OSError, ValueError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}), file=sys.stderr)
            return 1
        print(json.dumps({"status": "EXPORTED", "bundle": str(out_path),
                          "records": len(records),
                          "bundle_id": records[0]["bundle_id"],
                          "head_hash": records[-1]["bundle_record_hash"]}))
    elif args.cmd == "bundle-verify":
        from .bundle import read_bundle, verify_bundle
        try:
            records = read_bundle(args.bundle)
            pk = bytes.fromhex(args.public_key) if args.public_key else None
            result = verify_bundle(records, expected_public_key=pk)
        except ValueError as exc:
            print(json.dumps({"valid": False, "errors": [str(exc)]}), file=sys.stderr)
            return 1
        print(json.dumps(result, indent=1, default=str))
        return 0 if result.get("valid") else 1
    elif args.cmd == "experiments":
        from .reproduce import EXPERIMENTS
        print(json.dumps(sorted(EXPERIMENTS)))
    elif args.cmd == "experiment":
        from .ledger import Ledger, LedgerError, load_seed_file
        from .reproduce import record_experiment, run_experiment
        try:
            if args.ledger:
                if not args.seed_file:
                    raise LedgerError("--seed-file is required with --ledger")
                seed = load_seed_file(args.seed_file)
                ledger = Ledger(args.ledger, signing_seed=seed)
                out = record_experiment(args.name, args.seed, ledger,
                                        claim_id=args.claim_id)
            else:
                out = run_experiment(args.name, args.seed)
        except (LedgerError, OSError, ValueError, TypeError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}), file=sys.stderr)
            return 1
        print(json.dumps(out, indent=1, default=str))
    elif args.cmd == "runtime-info":
        import sqlite3

        from .durable import DurableStore
        try:
            if not Path(args.db).is_file():
                raise ValueError(f"runtime db not found: {args.db}")
            dstore = DurableStore(args.db)
            try:
                integrity = dstore.integrity_check()
                nodes = len(dstore.all_nodes())
                edges = len(dstore.all_edges())
                memory = len(dstore.all_memory())
                states = {row[0]: row[1] for row in dstore.conn.execute(
                    "SELECT namespace, COUNT(*) FROM runtime_state "
                    "GROUP BY namespace ORDER BY namespace")}
            finally:
                dstore.close()
        except (OSError, ValueError, sqlite3.Error) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
        print(json.dumps({
            "db": str(args.db), "integrity": integrity,
            "schema_version": integrity.get("schema_version"),
            "nodes": nodes, "edges": edges, "memory": memory,
            "states": states,
        }, indent=1))
    elif args.cmd == "runtime-backup":
        import sqlite3

        from .durable import DurableStore
        try:
            if not Path(args.db).is_file():
                raise ValueError(f"runtime db not found: {args.db}")
            out_path = Path(args.out)
            if out_path.exists():
                raise ValueError("output exists; refusing overwrite")
            dstore = DurableStore(args.db)
            try:
                integrity = dstore.integrity_check()
                info = dstore.backup(out_path)
            finally:
                dstore.close()
            info["integrity"] = integrity
        except (OSError, ValueError, sqlite3.Error) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
        print(json.dumps(info, indent=1))
    elif args.cmd == "runtime-restore":
        import sqlite3

        from .durable import DurableStore
        try:
            backup_path = Path(args.backup)
            if not backup_path.is_file():
                raise ValueError(f"backup file not found: {backup_path}")
            dest = Path(args.db)
            if dest.exists():
                raise ValueError("destination exists; refusing overwrite")
            restored = DurableStore.restore(backup_path, dest)
            try:
                check = restored.integrity_check()
            finally:
                restored.close()
        except (OSError, ValueError, sqlite3.Error) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
        print(json.dumps({"db": str(dest), "integrity": check,
                          "schema_version": check.get("schema_version")},
                         indent=1))
    elif args.cmd == "runtime-export":
        import sqlite3

        from .durable import DurableStore
        try:
            if not Path(args.db).is_file():
                raise ValueError(f"runtime db not found: {args.db}")
            out_path = Path(args.out)
            if out_path.exists():
                raise ValueError("output exists; refusing overwrite")
            dstore = DurableStore(args.db)
            try:
                payload = dstore.export_json()
            finally:
                dstore.close()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(payload, indent=1, ensure_ascii=False))
        except (OSError, ValueError, sqlite3.Error) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
        print(json.dumps({
            "status": "EXPORTED", "out": str(out_path),
            "checksum": payload["checksum"],
            "nodes": len(payload["nodes"]), "edges": len(payload["edges"]),
            "memory": len(payload["memory"]),
            "runtime_state": len(payload.get("runtime_state", [])),
        }, indent=1))
    elif args.cmd == "runtime-import":
        import sqlite3

        from .durable import DurableStore
        created = False
        try:
            inp = Path(args.input)
            if not inp.is_file():
                raise ValueError(f"export file not found: {inp}")
            dest = Path(args.db)
            if dest.exists():
                raise ValueError("destination exists; refusing overwrite")
            payload = json.loads(inp.read_text(encoding="utf-8"))
            created = True
            dstore = DurableStore(dest)
            try:
                counts = dstore.import_json(payload)
            finally:
                dstore.close()
        except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
            if created and dest.exists():
                dest.unlink()
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
        print(json.dumps({"status": "IMPORTED", "db": str(dest), **counts},
                         indent=1))
    elif args.cmd == "keygen":
        from .ledger import (
            LedgerError,
            generate_seed,
            key_fingerprint,
            public_key_of,
            save_seed_file,
        )
        try:
            seed = generate_seed()
            path = save_seed_file(args.out, seed)
            pk = public_key_of(seed)
        except (LedgerError, OSError, ValueError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
        print(json.dumps({
            "seed_file": str(path), "public_key": pk.hex(),
            "key_fingerprint": key_fingerprint(pk),
            "note": "seed written to 0600 file; seed value is never printed",
        }, indent=1))
    elif args.cmd == "key-info":
        from .ledger import (
            Ledger,
            LedgerError,
            key_fingerprint,
            load_seed_file,
            public_key_of,
        )
        try:
            seed = load_seed_file(args.seed_file)
            pk = public_key_of(seed)
            fp = key_fingerprint(pk)
            out = {"seed_file": args.seed_file, "public_key": pk.hex(),
                   "key_fingerprint": fp}
            if args.ledger:
                if not Path(args.ledger).is_file():
                    raise LedgerError(f"ledger file not found: {args.ledger}")
                recs = Ledger(args.ledger).records()
                signers: dict[str, dict] = {}
                for rec in recs:
                    rpk = rec.get("public_key")
                    if not isinstance(rpk, str) or not rpk:
                        continue
                    try:
                        b = bytes.fromhex(rpk)
                    except ValueError:
                        continue
                    entry = signers.setdefault(b.hex(), {
                        "public_key": b.hex(),
                        "key_fingerprint": key_fingerprint(b), "records": 0})
                    entry["records"] += 1
                out["ledger"] = {
                    "records": len(recs),
                    "matching_key": sum(1 for rec in recs
                                        if rec.get("key_fingerprint") == fp),
                    "signers": sorted(signers.values(),
                                      key=lambda x: x["key_fingerprint"]),
                }
        except (LedgerError, OSError, ValueError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
        print(json.dumps(out, indent=1))
    elif args.cmd == "anchor-verify":
        from .ledger import (
            FileAnchorSink,
            HttpAnchorSink,
            Ledger,
            LedgerError,
        )
        if bool(args.file) == bool(args.url):
            print(json.dumps({"valid": False,
                              "errors": ["provide exactly one of --file or --url"]}),
                  file=sys.stderr)
            return 1
        try:
            pk = bytes.fromhex(args.public_key) if args.public_key else None
            sink = FileAnchorSink(args.file) if args.file else HttpAnchorSink(args.url)
            result = Ledger(args.ledger).verify_against_sink(
                sink, expected_public_key=pk)
        except (LedgerError, OSError, ValueError) as exc:
            print(json.dumps({"valid": False, "errors": [str(exc)]}),
                  file=sys.stderr)
            return 1
        print(json.dumps(result, indent=1, default=str))
        return 0 if result.get("valid") else 1
    elif args.cmd == "ingest":
        from .ingestion import IngestionStore
        try:
            store = IngestionStore(db_path=args.db)
            if args.input:
                with open(args.input, encoding="utf-8") as fh:
                    record = json.load(fh)
                out = store.store_record(record)
            elif args.connector:
                out = store.ingest(args.connector)
            else:
                raise ValueError("either --connector or --input is required")
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
        print(json.dumps(out, indent=1, default=str))
    elif args.cmd == "ingest-list":
        from .ingestion import IngestionStore
        entries = IngestionStore(db_path=args.db).list_entries(
            connector=args.connector)
        print(json.dumps({"count": len(entries), "entries": entries},
                         indent=1, default=str))
    elif args.cmd == "ingest-verify":
        from .ingestion import IngestionStore
        result = IngestionStore(db_path=args.db).verify_all()
        print(json.dumps(result, indent=1))
        return 0 if result.get("valid") else 1
    elif args.cmd == "ingest-replay":
        from .ingestion import IngestionStore
        try:
            store = IngestionStore(db_path=args.db)
            entry = store.get_entry(args.id)
            out = store.replay_offline(entry)
        except (KeyError, ValueError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
        print(json.dumps(out, indent=1, default=str))
    elif args.cmd == "audit-verify":
        from .security import AuditLog
        if not Path(args.log).is_file():
            print(json.dumps({"valid": False,
                              "errors": ["audit log file not found"]}),
                  file=sys.stderr)
            return 1
        try:
            log = AuditLog(path=args.log)
        except ValueError as exc:
            print(json.dumps({"valid": False, "errors": [str(exc)]}),
                  file=sys.stderr)
            return 1
        if args.checkpoint:
            try:
                cp = json.loads(Path(args.checkpoint).read_text(encoding="utf-8"))
                pk = (bytes.fromhex(args.public_key)
                      if args.public_key else None)
            except (OSError, ValueError) as exc:
                print(json.dumps({"valid": False, "errors": [str(exc)]}),
                      file=sys.stderr)
                return 1
            chain = log.verify_chain()
            cres = log.verify_against_checkpoint(cp, expected_public_key=pk)
            merged = {"valid": bool(chain.get("valid") and cres.get("valid")),
                      "errors": (list(chain.get("errors", [])) +
                                 list(cres.get("errors", []))),
                      "events": len(log.events()),
                      "chain": chain, "checkpoint": cres}
            print(json.dumps(merged, indent=1))
            return 0 if merged["valid"] else 1
        result = log.verify_chain()
        print(json.dumps(result, indent=1))
        return 0 if result.get("valid") else 1
    elif args.cmd == "audit-checkpoint":
        from .ledger import LedgerError, load_seed_file
        from .security import AuditLog
        try:
            if not Path(args.log).is_file():
                raise LedgerError(f"audit log file not found: {args.log}")
            out_path = Path(args.out)
            if out_path.exists():
                raise LedgerError("output exists; refusing overwrite")
            seed = load_seed_file(args.seed_file)
            checkpoint_data = AuditLog(path=args.log).checkpoint(seed)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(checkpoint_data, indent=1,
                                           ensure_ascii=False))
        except (LedgerError, OSError, ValueError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
        checkpoint_data["out"] = str(out_path)
        print(json.dumps(checkpoint_data, indent=1))
    elif args.cmd == "connectors":
        from .federation import connector_metadata, list_connectors
        if args.name:
            try:
                print(json.dumps(connector_metadata(args.name), indent=1))
            except KeyError as exc:
                print(json.dumps({"status": "NOT_FOUND", "error": str(exc)}),
                      file=sys.stderr)
                return 1
        else:
            items = list_connectors()
            print(json.dumps({
                "count": len(items), "connectors": items,
                "note": ("metadata only; this command makes no network calls; "
                         "use ingestion commands for data")}, indent=1))
    elif args.cmd == "selftest":
        from .selftest import run_selftest
        out = run_selftest(ledger_path=args.ledger, db_path=args.db,
                           audit_log_path=args.audit_log)
        print(json.dumps(out, indent=1, default=str))
        return 0 if out["status"] == "PASS" else 1
    elif args.cmd in ("review-case-add", "review-cases-list",
                      "review-case-show", "review-case-evidence",
                      "review-case-approve"):
        from .durable import DurableStore
        from .review import ReviewCase, ReviewManager

        def _load_reviews(db_path):
            manager = ReviewManager()
            if Path(db_path).is_file():
                dstore = DurableStore(db_path)
                try:
                    for row in dstore.all_state("review_case"):
                        case = ReviewCase.from_dict(row["payload"])
                        manager.cases[case.case_id] = case
                finally:
                    dstore.close()
            return manager

        def _save_review(db_path, case):
            dstore = DurableStore(db_path)
            try:
                dstore.save_state("review_case", case.case_id, case.to_dict())
            finally:
                dstore.close()

        try:
            manager = _load_reviews(args.db)
            if args.cmd == "review-case-add":
                case = manager.create_case(
                    args.claim_id, args.title, args.author,
                    author_affiliation=args.affiliation,
                    agents=args.agent or [])
                _save_review(args.db, case)
                print(json.dumps(case.to_dict(), indent=1, default=str))
            elif args.cmd == "review-cases-list":
                cases = [manager.cases[k].to_dict()
                         for k in sorted(manager.cases)]
                print(json.dumps({"count": len(cases), "cases": cases},
                                 indent=1, default=str))
            elif args.cmd == "review-case-show":
                print(json.dumps(manager.get_case(args.id).to_dict(),
                                 indent=1, default=str))
            elif args.cmd == "review-case-evidence":
                record = manager.add_evidence(
                    args.id, args.kind, args.reference,
                    submitted_by=args.submitted_by)
                case = manager.cases[args.id]
                _save_review(args.db, case)
                print(json.dumps({"case_id": args.id, "record": record},
                                 indent=1, default=str))
            else:
                record = manager.approve(
                    args.id, args.level, args.reviewer,
                    reviewer_affiliation=args.affiliation,
                    affiliated=args.affiliated,
                    coi_declaration=args.coi)
                case = manager.cases[args.id]
                _save_review(args.db, case)
                print(json.dumps({"record": record, "case": case.to_dict()},
                                 indent=1, default=str))
        except (KeyError, ValueError, TypeError, OSError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
    elif args.cmd in ("claims-add", "claims-list", "claims-show",
                      "claims-set-status"):
        from .claims import ClaimRegistry
        from .durable import DurableStore

        def _load_registry(path):
            if not Path(path).is_file():
                return ClaimRegistry()
            dstore = DurableStore(path)
            try:
                rows = dstore.all_state("claim")
                if rows:
                    return ClaimRegistry.from_state(rows[-1]["payload"])
                return ClaimRegistry()
            finally:
                dstore.close()

        def _save_registry(path, registry):
            dstore = DurableStore(path)
            try:
                dstore.save_state("claim", "main", registry.to_state())
            finally:
                dstore.close()

        try:
            registry = _load_registry(args.db)
            if args.cmd == "claims-add":
                out = registry.register(
                    args.claim_id, args.statement,
                    source_repo=args.source_repo, commit_sha=args.commit_sha,
                    provenance=args.provenance, proposer=args.proposer)
                _save_registry(args.db, registry)
                print(json.dumps(out, indent=1, default=str))
            elif args.cmd == "claims-list":
                print(json.dumps({
                    "count": len(registry.claims),
                    "claims": registry.list_claims(),
                    "summary": registry.summary()}, indent=1, default=str))
            elif args.cmd == "claims-show":
                print(json.dumps(registry.get(args.id), indent=1, default=str))
            else:
                out = registry.set_status(
                    args.id, args.status, args.evidence_ref or [],
                    args.reviewer, coi_declaration=args.coi)
                _save_registry(args.db, registry)
                print(json.dumps(out, indent=1, default=str))
        except (KeyError, ValueError, TypeError, OSError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
    elif args.cmd == "agents":
        from .agents import get_role, list_roles
        if args.id:
            try:
                print(json.dumps(get_role(args.id), indent=1))
            except KeyError as exc:
                print(json.dumps({"status": "NOT_FOUND", "error": str(exc)}),
                      file=sys.stderr)
                return 1
        else:
            roles = list_roles()
            print(json.dumps({"count": len(roles), "agents": roles,
                              "status": "ROLES_DEFINED_RUNTIME_NOT_RUN",
                              "note": ("10 permissioned role definitions; no "
                                       "agent runtime executes in this core "
                                       "yet (NOT_RUN, not fabricated)")},
                             indent=1))
    elif args.cmd == "institutes60":
        from .infinity.protocols import PROTOCOLS, get_protocol, verify_protocols
        if args.id:
            try:
                print(json.dumps(get_protocol(args.id), indent=1, default=str))
            except KeyError as exc:
                print(json.dumps({"status": "NOT_FOUND", "error": str(exc)}),
                      file=sys.stderr)
                return 1
        else:
            summary = [{"institute_id": p["institute_id"], "name": p["name"],
                        "division": p["division"], "status": p["status"],
                        "risk_domain": p["risk_domain"]} for p in PROTOCOLS]
            print(json.dumps({"count": len(PROTOCOLS),
                              "validation": verify_protocols(),
                              "institutes": summary}, indent=1, default=str))
    elif args.cmd == "campaign":
        from .campaign import run_campaign
        from .ledger import LedgerError, load_seed_file
        try:
            if not args.seed_file:
                raise LedgerError("--seed-file is required for signed evidence")
            with open(args.spec, encoding="utf-8") as fh:
                spec = json.load(fh)
            seed = load_seed_file(args.seed_file)
            out = run_campaign(
                spec=spec, ledger_path=args.ledger, signing_seed=seed,
                campaign_name=args.name, bundle_path=args.bundle,
                report_path=args.report, db_path=args.db)
        except (LedgerError, OSError, ValueError, TypeError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}),
                  file=sys.stderr)
            return 1
        print(json.dumps(out, indent=1, default=str))
    elif args.cmd == "pipeline":
        from .ledger import LedgerError, load_seed_file
        from .pipeline import run_research_pipeline
        try:
            if not args.seed_file:
                raise LedgerError("--seed-file is required for signed evidence")
            seed = load_seed_file(args.seed_file)
            out = run_research_pipeline(
                title=args.title, proposer=args.proposer,
                experiment=args.experiment, experiment_seed=args.experiment_seed,
                ledger_path=args.ledger, signing_seed=seed,
                db_path=args.db, bundle_path=args.bundle,
                report_path=args.report)
        except (LedgerError, OSError, ValueError, TypeError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}), file=sys.stderr)
            return 1
        print(json.dumps(out, indent=1, default=str))
    elif args.cmd == "report":
        from .report import build_report, report_json, write_markdown
        try:
            report = build_report(ledger_path=args.ledger, db_path=args.db)
            if args.out:
                out_path = write_markdown(report, args.out)
                led = report["ledger"]
                report_summary = {"status": "WROTE", "report": str(out_path),
                                  "ledger_valid": led["verify"].get("valid"),
                                  "records": led["records"],
                                  "reproduced": led["reproducibility"]["reproduced"],
                                  "not_reproduced": led["reproducibility"]["failed"]}
                print(json.dumps(report_summary))
            else:
                print(report_json(report))
        except (OSError, ValueError, TypeError) as exc:
            print(json.dumps({"status": "FAILED", "error": str(exc)}), file=sys.stderr)
            return 1
    elif args.cmd == "reproduce":
        from .reproduce import reproduce
        try:
            out = reproduce(args.name, args.seed, args.expected)
        except (ValueError, TypeError) as exc:
            print(json.dumps({"verdict": "NOT_RUN", "reason": str(exc)}),
                  file=sys.stderr)
            return 1
        print(json.dumps(out, indent=1, default=str))
        return 0 if out.get("verdict") == "REPRODUCED" else 1
    elif args.cmd == "bundle-import":
        from .bundle import import_bundle, read_bundle
        from .ledger import Ledger, LedgerError, load_seed_file
        try:
            seed = load_seed_file(args.seed)
            ledger = Ledger(args.ledger, signing_seed=seed)
            pk = bytes.fromhex(args.public_key) if args.public_key else None
            records = read_bundle(args.bundle)
            result = import_bundle(records, ledger, expected_public_key=pk)
        except (LedgerError, OSError, ValueError) as exc:
            print(json.dumps({"valid": False, "errors": [str(exc)]}), file=sys.stderr)
            return 1
        print(json.dumps(result, indent=1, default=str))
        return 0 if result.get("valid") else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
