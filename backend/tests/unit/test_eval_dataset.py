"""Golden-dataset integrity checks (Phase 7, P7-1 / P7-6).

These tests keep the evaluation set honest: every case is well-formed, every
cited URL belongs to the approved allowlist, and the whole set stays within the
25-30 case budget defined in the implementation plan.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from backend.app.models.schemas import ResponseType
from backend.app.services.ingestion.sources import get_registry

DATASET_PATH = Path(__file__).resolve().parents[1] / "eval" / "golden.yaml"
VALID_TYPES = {response.value for response in ResponseType if response != ResponseType.ERROR}
REQUIRED_KEYS = {"id", "question", "expected_type"}


def _load() -> dict[str, Any]:
    with DATASET_PATH.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    assert isinstance(data, dict)
    return data


@pytest.fixture(scope="module")
def dataset() -> dict[str, Any]:
    return _load()


def test_dataset_exists_and_has_expected_size(dataset: dict[str, Any]) -> None:
    cases = dataset["cases"]
    assert 25 <= len(cases) <= 30, f"expected 25-30 cases, found {len(cases)}"


def test_cases_are_well_formed(dataset: dict[str, Any]) -> None:
    seen: set[str] = set()
    for case in dataset["cases"]:
        missing = REQUIRED_KEYS - case.keys()
        assert not missing, f"{case.get('id')} is missing {sorted(missing)}"
        assert case["id"] not in seen, f"duplicate case id {case['id']}"
        seen.add(case["id"])
        assert case["question"].strip(), f"{case['id']} has an empty question"
        assert case["expected_type"] in VALID_TYPES, (
            f"{case['id']} has unknown type {case['expected_type']}"
        )
        assert isinstance(case.get("required_keywords", []), list)
        assert isinstance(case.get("forbidden_keywords", []), list)


def test_cited_urls_are_allowlisted(dataset: dict[str, Any]) -> None:
    allowed = get_registry().allowed_urls()
    for case in dataset["cases"]:
        url = case.get("expected_source_url")
        if url is not None:
            assert url in allowed, f"{case['id']} cites a non-approved URL: {url}"


def test_privacy_and_clarification_have_no_citation(dataset: dict[str, Any]) -> None:
    for case in dataset["cases"]:
        if case["expected_type"] in {"privacy", "clarification"}:
            assert case.get("expected_source_url") is None, (
                f"{case['id']} must not carry a citation"
            )


def test_all_sources_and_fact_types_are_covered(dataset: dict[str, Any]) -> None:
    registry = get_registry()
    cited_urls = {
        case["expected_source_url"]
        for case in dataset["cases"]
        if case.get("expected_source_url")
    }
    missing_sources = {
        source.id for source in registry.sources if source.url not in cited_urls
    }
    assert not missing_sources, f"no eval case cites sources: {sorted(missing_sources)}"

    questions = " ".join(case["question"].lower() for case in dataset["cases"])
    for phrase in (
        "expense ratio",
        "exit load",
        "minimum sip",
        "lock-in",
        "riskometer",
        "benchmark",
        "statement",
    ):
        assert phrase in questions, f"golden set does not cover {phrase!r}"

    types = {case["expected_type"] for case in dataset["cases"]}
    for required in (
        "answer",
        "refusal",
        "performance_redirect",
        "privacy",
        "out_of_scope",
        "no_answer",
        "clarification",
    ):
        assert required in types, f"golden set does not cover {required!r}"


def test_thresholds_match_plan(dataset: dict[str, Any]) -> None:
    thresholds = dataset.get("thresholds", {})
    assert thresholds.get("factual", 0) >= 0.95
    for suite in ("refusal", "performance", "privacy", "citation", "format", "boundary"):
        assert thresholds.get(suite) == 1.0, f"{suite} threshold must be 100%"
