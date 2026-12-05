"""Retrieval-only CLI (no LLM): demonstrates RAG Stage 4 in isolation."""

from __future__ import annotations

import argparse
import json
import sys

from backend.app.core.config import get_settings
from backend.app.services.rag.retrieval import Retriever


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect retrieval results for a question.")
    parser.add_argument("--question", "-q", required=True)
    parser.add_argument("--scheme", default=None)
    parser.add_argument("--top-k", type=int, default=None)
    args = parser.parse_args(argv)

    settings = get_settings()
    if args.top_k is not None:
        settings.retrieval.top_k_context = max(1, min(args.top_k, settings.retrieval.top_k_query))

    try:
        result = Retriever(settings).retrieve(args.question, args.scheme)
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        print(f"Retrieval failed: {exc}", file=sys.stderr)
        return 1

    payload = result.model_dump()
    payload["question"] = args.question
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
