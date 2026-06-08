"""Entrypoint de linha de comando do pipeline.

Uso:
    python -m src.cli run-once [--no-web] [--no-local]
    python -m src.cli watch [--interval 86400] [--no-web]
    python -m src.cli serve [--host 127.0.0.1] [--port 8000]
"""
from __future__ import annotations

import argparse
import json
import sys

from .uda.config import SETTINGS
from .uda.pipeline import run_once, summarize, watch


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="uda", description="Pipeline de UDA — Conjuntura Habitacional")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_once = sub.add_parser("run-once", help="Roda um ciclo de ingestão+extração")
    p_once.add_argument("--no-web", action="store_true", help="não varrer fontes web")
    p_once.add_argument("--no-local", action="store_true", help="não usar fontes locais")

    p_watch = sub.add_parser("watch", help="Polling contínuo das fontes (cron interno)")
    p_watch.add_argument("--interval", type=int, default=None, help="intervalo em segundos")
    p_watch.add_argument("--no-web", action="store_true", help="não varrer fontes web")

    p_serve = sub.add_parser("serve", help="Sobe a API REST")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)

    args = parser.parse_args(argv)
    print(f"[uda] modo LLM: {SETTINGS.llm_mode}  (modelo: {SETTINGS.llm_model})")

    if args.cmd == "run-once":
        results = run_once(include_web=not args.no_web, include_local=not args.no_local)
        print(json.dumps(summarize(results), ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "watch":
        try:
            watch(args.interval, include_web=not args.no_web)
        except KeyboardInterrupt:
            print("\n[uda] watch interrompido.")
        return 0

    if args.cmd == "serve":
        import uvicorn

        uvicorn.run("src.api.app:app", host=args.host, port=args.port, reload=False)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
