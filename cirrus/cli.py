"""Command-line interface.

cirrus ingest PATH            ingest a manifest (.yaml), a file or a directory
cirrus query "QUESTION" --user alex
cirrus serve                  start the API and demo UI
cirrus eval                   run baselines, ablations and CIRRUS
cirrus demo                   load the Acme corpus and walk through key scenarios
cirrus stats                  show index statistics
cirrus hash-key KEY           print the SHA-256 hash for principals.yaml
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from cirrus.config import load_settings
from cirrus.text import parse_date


def _pipeline(args):
    from cirrus.pipeline import CirrusPipeline

    return CirrusPipeline(load_settings(args.config))


def cmd_ingest(args) -> int:
    from cirrus.ingestion.connectors import FileSystemConnector

    pipe = _pipeline(args)
    path = Path(args.path)
    extra = json.loads(args.metadata) if args.metadata else {}
    if path.suffix in (".yaml", ".yml"):
        results = pipe.ingestion.ingest_manifest(path)
    elif path.is_dir():
        results = [
            pipe.ingestion.ingest_bytes(d.data, d.filename, {**d.metadata, **extra}, save=False)
            for d in FileSystemConnector(path, extra).iter_documents()
        ]
        pipe.kb.save()
    else:
        if not extra.get("access_scope"):
            print("error: --metadata must include access_scope (deny-by-default)", file=sys.stderr)
            return 2
        results = [pipe.ingestion.ingest_file(path, extra)]
    for r in results:
        print(f"{r.document_id:32} chunks={r.chunks:<4} parse={r.parse_status:<8} integrity={r.integrity_status}")
    print(f"Indexed: {pipe.kb.stats()}")
    return 0


def cmd_query(args) -> int:
    from cirrus.security.auth import PrincipalResolver

    pipe = _pipeline(args)
    principal = PrincipalResolver(pipe.settings).get(args.user)
    if principal is None:
        print(f"error: unknown principal '{args.user}' (see {pipe.settings.security.principals_file})", file=sys.stderr)
        return 2
    resp = pipe.query(args.question, principal, as_of=parse_date(args.as_of), debug=args.debug)
    if args.json:
        print(resp.model_dump_json(indent=2))
        return 0
    print_response(resp)
    return 0


def print_response(resp) -> None:
    label = "PARTIAL ANSWER" if resp.decision.value == "ANSWER" and resp.answer_mode == "partial" else resp.decision.value
    print(f"\n[{label}]  coverage {resp.coverage:.0%}  rounds {resp.usage.retrieval_rounds}  {resp.usage.latency_ms:.0f} ms")
    print(f"\n{resp.answer}\n")
    if resp.disclosures:
        print("Disclosures:")
        for d in resp.disclosures:
            print(f"  - {d}")
    if resp.citations:
        print("Evidence:")
        for i, c in enumerate(resp.citations, 1):
            v = f" v{c.version}" if c.version else ""
            print(f"  [{i}] {c.title}{v} ({c.document_id}, {c.source_system})")
    print("Decision path: " + " -> ".join(f"{d.action.value}({', '.join(d.reason_codes)})" for d in resp.decision_trace))


def cmd_serve(args) -> int:
    import os

    import uvicorn

    if args.config:
        os.environ["CIRRUS_CONFIG"] = args.config
    uvicorn.run("cirrus.api.app:app_factory", factory=True, host=args.host, port=args.port, reload=args.reload)
    return 0


def cmd_eval(args) -> int:
    from evaluation.experiments.run import main

    main(["--config", args.experiment])
    return 0


def cmd_demo(args) -> int:
    from cirrus.pipeline import CirrusPipeline
    from cirrus.security.auth import PrincipalResolver

    settings = load_settings(args.config)
    pipe = CirrusPipeline(settings)
    manifest = settings.path("evaluation/datasets/acme/manifest.yaml")
    if pipe.kb.stats()["documents"] == 0:
        print(f"Loading demo corpus from {manifest} ...")
        pipe.ingestion.ingest_manifest(manifest)
    resolver = PrincipalResolver(settings)
    as_of = parse_date("2026-06-30")
    scenarios = [
        (
            "dana",
            "How much did the company spend on infrastructure across all departments in 2025?",
            "Incomplete and conflicting evidence (the CFO scenario)",
        ),
        ("alex", "What was Engineering's infrastructure spend in 2025?", "Same question, user without finance access"),
        ("alex", "How many days of annual leave do employees get?", "Outdated policy plus a prompt-injected wiki page"),
        ("alex", "How much is the daily travel allowance?", "Ambiguous scope"),
        ("alex", "What is the salary band for a senior engineer?", "Restricted knowledge"),
    ]
    for user, q, title in scenarios:
        print("\n" + "=" * 78 + f"\n{title}\n{user}: {q}")
        print_response(pipe.query(q, resolver.get(user), as_of=as_of))
    return 0


def cmd_stats(args) -> int:
    pipe = _pipeline(args)
    print(json.dumps({**pipe.kb.stats(), "embedder": pipe.kb.embedder.name}, indent=2))
    return 0


def cmd_hash_key(args) -> int:
    print(hashlib.sha256(args.key.encode()).hexdigest())
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cirrus", description="CIRRUS-RAG command-line interface")
    ap.add_argument("--config", default=None, help="configuration file (default: $CIRRUS_CONFIG or configs/default.yaml)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("ingest", help="ingest a manifest, file or directory")
    p.add_argument("path")
    p.add_argument("--metadata", help="JSON metadata (required for single files; defaults for directories)")
    p.set_defaults(fn=cmd_ingest)

    p = sub.add_parser("query", help="ask a question")
    p.add_argument("question")
    p.add_argument("--user", required=True, help="principal id from principals.yaml")
    p.add_argument("--as-of", dest="as_of")
    p.add_argument("--json", action="store_true")
    p.add_argument("--debug", action="store_true")
    p.set_defaults(fn=cmd_query)

    p = sub.add_parser("serve", help="run the API and demo UI")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--reload", action="store_true")
    p.set_defaults(fn=cmd_serve)

    p = sub.add_parser("eval", help="run experiments")
    p.add_argument("--experiment", default="evaluation/experiments/configs/main.yaml")
    p.set_defaults(fn=cmd_eval)

    sub.add_parser("demo", help="load the demo corpus and run key scenarios").set_defaults(fn=cmd_demo)
    sub.add_parser("stats", help="index statistics").set_defaults(fn=cmd_stats)
    p = sub.add_parser("hash-key", help="hash an API key for principals.yaml")
    p.add_argument("key")
    p.set_defaults(fn=cmd_hash_key)

    args = ap.parse_args(argv)
    return int(args.fn(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
