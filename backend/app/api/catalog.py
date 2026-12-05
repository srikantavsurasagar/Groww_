"""Catalog endpoints backing the UI's empty state and source list."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.models.schemas import ExamplesResponse, SourceOut
from backend.app.services.ingestion.sources import get_registry

router = APIRouter(prefix="/api", tags=["catalog"])

EXAMPLE_QUESTIONS = [
    "What is the expense ratio of HDFC Flexi Cap Fund?",
    "What is the lock-in period for HDFC ELSS Tax Saver Fund?",
    "What is the minimum SIP for HDFC Mid Cap Fund?",
]


@router.get("/sources", response_model=list[SourceOut])
async def list_sources() -> list[SourceOut]:
    registry = get_registry()
    return [
        SourceOut(
            id=source.id,
            title=source.title,
            url=source.url,
            category=source.category,
            scheme_name=source.scheme_name,
        )
        for source in registry.sources
    ]


@router.get("/examples", response_model=ExamplesResponse)
async def list_examples() -> ExamplesResponse:
    return ExamplesResponse(examples=EXAMPLE_QUESTIONS)
