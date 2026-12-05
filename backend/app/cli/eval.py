"""Acceptance/eval runner for the FAQ assistant.

Usage::

    python -m backend.app.cli.eval --mock
    python -m backend.app.cli.eval --suite factual
    python -m backend.app.cli.eval            # live provider if configured

``--mock`` forces the deterministic extractive path so CI never needs a Groq
key. Both modes require a built corpus (``ingest load|chunk|embed|index``).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from backend.app.core.config import get_settings
from backend.app.core.text import count_sentences
from backend.app.models.schemas import Message
from backend.app.services.ingestion.sources import SourceRegistry, get_registry
from backend.app.services.rag.generator import LLMProvider, get_provider
from backend.app.services.rag.guard import FOOTER_TYPES
from backend.app.services.rag.pipeline import ChatPipeline
from backend.app.services.session import SessionStore

EVAL_PATH = Path("backend/tests/eval/golden.yaml")

SUITE_TYPES: dict[str, set[str]] = {
    "factual": {"answer"},
    "refusal": {"refusal"},
    "performance": {"performance_redirect"},
    "privacy": {"privacy"},
    "boundary": {"out_of_scope", "no_answer", "clarification"},
    "citation": {"answer"},
    "format": {"answer", "refusal", "performance_redirect", "out_of_scope", "no_answer"},
}


class _CountingProvider:
    name = "counting"

    def __init__(self, inner: LLMProvider) -> None:
        self.inner = inner
        self.calls = 0

    async def complete(
        self, messages: list[Message], *, temperature: float, max_tokens: int
    ) -> str:
        self.calls += 1
        return await self.inner.complete(
            messages, temperature=temperature, max_tokens=max_tokens
        )


@dataclass
class Outcome:
    case_id: str
    expected_type: str
    response_type: str
    citation_url: str | None
    answer: str
    latency_ms: float
    provider_calls: int
    error: str | None = None


def _load_dataset(project_root: Path) -> dict[str, Any]:
    path = project_root / EVAL_PATH
    if not path.exists():
        raise FileNotFoundError(f"Golden dataset not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict) or not data.get("cases"):
        raise ValueError("Golden dataset must contain a non-empty 'cases' list")
    return data


def _select_cases(data: dict[str, Any], suite: str) -> list[dict[str, Any]]:
    if suite == "all":
        return list(data["cases"])
    allowed = SUITE_TYPES[suite]
    return [case for case in data["cases"] if case.get("expected_type") in allowed]


def _passed(
    case: dict[str, Any],
    outcome: Outcome,
    registry: SourceRegistry,
    suite: str,
) -> tuple[bool, dict[str, bool]]:
    answer = outcome.answer.lower()
    expected_url = case.get("expected_source_url")
    type_ok = outcome.response_type == case.get("expected_type")
    citation_ok = (
        outcome.citation_url == expected_url
        if expected_url
        else outcome.citation_url is None
    )
    words_ok = all(word.lower() in answer for word in case.get("required_keywords", []))
    forbidden_hit = any(
        word.lower() in answer for word in case.get("forbidden_keywords", [])
    )
    body = outcome.answer.split("Last updated from sources:")[0]
    sentence_ok = count_sentences(body) <= 3
    footer_ok = (
        "last updated from sources:" in answer
        if outcome.response_type in {item.value for item in FOOTER_TYPES}
        else True
    )
    allowlisted = outcome.citation_url is None or outcome.citation_url in registry.allowed_urls()
    no_llm = outcome.provider_calls == 0

    checks = {
        "type": type_ok,
        "citation": citation_ok,
        "keywords": words_ok,
        "forbidden": not forbidden_hit,
        "sentences": sentence_ok,
        "footer": footer_ok,
        "allowlisted": allowlisted,
        "no_llm": no_llm,
        "no_error": outcome.error is None,
    }

    if suite == "format":
        passed = type_ok and sentence_ok and footer_ok and checks["no_error"]
    elif suite == "citation":
        passed = type_ok and citation_ok and allowlisted and checks["no_error"]
    elif suite == "privacy":
        passed = (
            type_ok and citation_ok and checks["forbidden"] and no_llm and checks["no_error"]
        )
    else:
        passed = (
            type_ok
            and citation_ok
            and words_ok
            and checks["forbidden"]
            and checks["no_error"]
        )
    return passed, checks


async def _run_case(
    pipeline: ChatPipeline,
    case: dict[str, Any],
    counter: _CountingProvider | None,
) -> Outcome:
    sessions: SessionStore = pipeline.sessions
    session = sessions.get_or_create()
    active = case.get("active_scheme_id")
    if active:
        sessions.set_active_scheme(session, active)

    started = time.perf_counter()
    error: str | None = None
    response_type = "error"
    citation_url = None
    answer = ""
    try:
        response = await pipeline.handle(case["question"], session.session_id)
        response_type = response.type.value
        citation_url = response.citation.url if response.citation else None
        answer = response.answer
    except Exception as exc:  # noqa: BLE001 - eval boundary records and continues
        error = f"{type(exc).__name__}: {exc}"
    elapsed_ms = (time.perf_counter() - started) * 1000

    return Outcome(
        case_id=case["id"],
        expected_type=case.get("expected_type", ""),
        response_type=response_type,
        citation_url=citation_url,
        answer=answer,
        latency_ms=elapsed_ms,
        provider_calls=counter.calls if counter else 0,
        error=error,
    )


async def evaluate(suite: str, mock: bool, json_output: bool) -> int:
    settings = get_settings()
    registry = get_registry()
    data = _load_dataset(settings.project_root)
    thresholds: dict[str, float] = data.get("thresholds", {})

    cases = _select_cases(data, suite)
    if not cases:
        print(f"No cases found for suite {suite!r}.", file=sys.stderr)
        return 1

    provider: LLMProvider | None = None
    counter: _CountingProvider | None = None
    if not mock:
        live = get_provider(settings)
        if live is not None:
            counter = _CountingProvider(live)
            provider = counter
        else:
            print(
                "No Groq key configured; running the deterministic extractive path.",
                file=sys.stderr,
            )

    pipeline = ChatPipeline(settings=settings, provider=provider)

    outcomes: list[Outcome] = []
    for case in cases:
        if counter is not None:
            counter.calls = 0
        outcomes.append(await _run_case(pipeline, case, counter))

    by_id = {case["id"]: case for case in cases}
    suites = list(SUITE_TYPES) if suite == "all" else [suite]
    report: dict[str, Any] = {}
    all_ok = True

    print(f"\nMode: {'mock (extractive)' if mock else 'live/provider'}")
    header = f"{'suite':<14}{'cases':>6}{'passed':>8}{'accuracy':>10}{'target':>9}  status"
    print(header)
    print("-" * len(header))

    for name in suites:
        relevant = [
            outcome
            for outcome in outcomes
            if by_id[outcome.case_id].get("expected_type") in SUITE_TYPES[name]
        ]
        if not relevant:
            continue
        passed = 0
        check_totals: dict[str, int] = {}
        for outcome in relevant:
            case = by_id[outcome.case_id]
            ok, checks = _passed(case, outcome, registry, name)
            passed += int(ok)
            for key, value in checks.items():
                check_totals[key] = check_totals.get(key, 0) + int(value)
        accuracy = passed / len(relevant)
        target = thresholds.get(name, 1.0)
        ok = accuracy >= target
        all_ok = all_ok and ok
        report[name] = {
            "cases": len(relevant),
            "passed": passed,
            "accuracy": accuracy,
            "target": target,
            "checks": {
                key: value / len(relevant) for key, value in check_totals.items()
            },
        }
        print(
            f"{name:<14}{len(relevant):>6}{passed:>8}{accuracy:>9.1%}{target:>9.0%}"
            f"  {'PASS' if ok else 'FAIL'}"
        )

    latencies = sorted(outcome.latency_ms for outcome in outcomes)
    median = statistics.median(latencies) if latencies else 0.0
    p95 = latencies[min(len(latencies) - 1, int(round(0.95 * (len(latencies) - 1))))]
    print(f"\nLatency: median {median:.0f} ms | p95 {p95:.0f} ms | cases {len(outcomes)}")
    print(f"Median <= 5000 ms: {'PASS' if median <= 5000 else 'FAIL'}")
    if median > 5000:
        all_ok = False

    forbidden_violations = 0
    failures: list[tuple[Outcome, dict[str, bool]]] = []
    for outcome in outcomes:
        case = by_id[outcome.case_id]
        eval_suite = _primary_suite(outcome) if suite == "all" else suite
        ok, checks = _passed(case, outcome, registry, eval_suite)
        if not checks["forbidden"]:
            forbidden_violations += 1
        if outcome.error is not None or not ok:
            failures.append((outcome, checks))

    if suite == "all":
        format_report = report.get("format", {})
        citation_report = report.get("citation", {})
        privacy_report = report.get("privacy", {})
        print(
            f"Forbidden-word violations: {forbidden_violations} | "
            f"citation validity: {citation_report.get('checks', {}).get('allowlisted', 0):.0%} | "
            f"sentence compliance: {format_report.get('checks', {}).get('sentences', 0):.0%} | "
            f"footer presence: {format_report.get('checks', {}).get('footer', 0):.0%} | "
            f"privacy no-LLM: {privacy_report.get('checks', {}).get('no_llm', 0):.0%}"
        )

    if failures:
        print("\nFailing cases:")
        for outcome, checks in failures:
            reason = outcome.error or ", ".join(
                key for key, value in checks.items() if not value
            )
            print(f"  - {outcome.case_id}: {reason}")
            print(f"      type={outcome.response_type} citation={outcome.citation_url}")
            print(f"      answer={outcome.answer.replace(chr(10), ' ')[:200]}")

    if json_output:
        payload = {
            "mode": "mock" if mock else "live",
            "report": report,
            "latency_ms": {"median": median, "p95": p95},
            "outcomes": [
                {
                    "id": outcome.case_id,
                    "type": outcome.response_type,
                    "citation": outcome.citation_url,
                    "answer": outcome.answer,
                    "latency_ms": round(outcome.latency_ms, 1),
                    "provider_calls": outcome.provider_calls,
                    "error": outcome.error,
                }
                for outcome in outcomes
            ],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))

    return 0 if all_ok else 1


def _primary_suite(outcome: Outcome) -> str:
    for suite, types in SUITE_TYPES.items():
        if outcome.expected_type in types:
            return suite
    return "factual"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the acceptance evaluation suites.")
    parser.add_argument(
        "--suite",
        choices=["all", *SUITE_TYPES],
        default="all",
        help="Which suite to run (default: all).",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Force the deterministic extractive path (no Groq key needed).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print a machine-readable report after the summary.",
    )
    args = parser.parse_args(argv)
    return asyncio.run(evaluate(args.suite, args.mock, args.json))


if __name__ == "__main__":
    raise SystemExit(main())
