#!/usr/bin/env python3
"""Run extraction for all documents in the local catalog.

Behavior:
- If `OPENAI_API_KEY` is set in the environment, tries LLM extraction per document (may fail if API absent).
- Otherwise falls back to the heuristic extractor.

Usage:
    python scripts/run_extract_all.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from uda_pipeline.storage.repository import list_documents

OPENAI = bool(os.getenv("OPENAI_API_KEY"))

if OPENAI:
    from uda_pipeline.services.extraction import extract_from_document
else:
    from uda_pipeline.services.heuristic_extractor import heuristic_extract as extract_from_document


def main() -> None:
    docs = list_documents()
    print(f"Found {len(docs)} documents")
    results = []
    for d in docs:
        dh = d["document_hash"]
        try:
            res = extract_from_document(dh)
            print(dh, res)
            results.append((dh, "ok", res))
        except Exception as e:
            print(dh, "error", e)
            results.append((dh, "error", str(e)))
    print("Done. Summary:")
    ok = sum(1 for _ in results if _[1] == "ok")
    err = len(results) - ok
    print(f"OK: {ok}, Errors: {err}")


if __name__ == "__main__":
    main()
