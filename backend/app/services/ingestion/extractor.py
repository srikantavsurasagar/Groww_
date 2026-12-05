"""RAG Stage 1b — extract normalized, fact-only documents from Groww HTML.

Strategy:
* Scheme pages expose structured data in ``__NEXT_DATA__ -> mfData``. We read a
  small allowlist of factual fields and build clean sections. Performance,
  returns, holdings and analysis blocks are deliberately excluded.
* The AMC page exposes a "Key information" table; we read those label/value
  rows only.
* If neither is present, fall back to main-content text extraction.

No anchors/hrefs are ever stored, and all URLs are stripped from text so the
only URL the system can emit is the server-side citation.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from bs4 import BeautifulSoup

from backend.app.models.schemas import RawDocument, Section
from backend.app.services.ingestion.sources import SourceConfig

_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")


# ---------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------
def _s(value: Any) -> str:
    if value is None:
        return ""
    return _WS_RE.sub(" ", str(value)).strip()


def _clean(text: str) -> str:
    text = text.replace("\u00a0", " ")
    text = _URL_RE.sub("", text)
    text = _WS_RE.sub(" ", text)
    return text.strip()


def _compose(sections: list[Section]) -> str:
    blocks = [f"{section.heading}\n{section.text}".strip() for section in sections if section.text.strip()]
    return "\n\n".join(blocks)


def _hash(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _num(value: Any, decimals: int = 2) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if number.is_integer() and decimals <= 2:
        return str(int(number))
    return f"{number:.{decimals}f}"


def _money(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if number.is_integer():
        return f"₹{int(number):,}"
    return f"₹{number:,.2f}"


def _lock_in_text(lock_in: Any, extra_years: Any) -> str:
    years = months = days = 0
    if isinstance(lock_in, dict):
        years = int(lock_in.get("years") or 0)
        months = int(lock_in.get("months") or 0)
        days = int(lock_in.get("days") or 0)
    if not (years or months or days) and extra_years:
        try:
            years = int(extra_years)
        except (TypeError, ValueError):
            years = 0
    parts: list[str] = []
    if years:
        parts.append(f"{years} year" + ("s" if years != 1 else ""))
    if months:
        parts.append(f"{months} month" + ("s" if months != 1 else ""))
    if days:
        parts.append(f"{days} day" + ("s" if days != 1 else ""))
    if not parts:
        return ""
    if len(parts) == 1:
        duration = parts[0]
    else:
        duration = ", ".join(parts[:-1]) + " and " + parts[-1]
    return duration


def _next_data(soup: BeautifulSoup) -> dict[str, Any] | None:
    tag = soup.find("script", id="__NEXT_DATA__")
    if not tag or not tag.string:
        return None
    try:
        data = json.loads(tag.string)
    except (ValueError, TypeError):
        return None
    return data if isinstance(data, dict) else None


# ---------------------------------------------------------------------------
# Scheme pages
# ---------------------------------------------------------------------------
def _sections_scheme(mf: dict[str, Any], source: SourceConfig) -> list[Section]:
    scheme = _s(mf.get("scheme_name")) or source.scheme_name
    fund_name = _s(mf.get("fund_name"))
    category = _s(mf.get("category")) or source.category
    sub_category = _s(mf.get("sub_category"))
    fund_house = _s(mf.get("fund_house")) or "HDFC Mutual Fund"
    plan = _s(mf.get("plan_type"))
    option = _s(mf.get("scheme_type"))
    launch = _s(mf.get("launch_date"))
    manager = _s(mf.get("fund_manager"))

    sections: list[Section] = []

    overview_bits = [f"{scheme} is a mutual fund scheme from {fund_house}."]
    if category and sub_category:
        overview_bits.append(f"It is categorised as {category} — {sub_category}.")
    elif category:
        overview_bits.append(f"It is categorised as {category}.")
    if plan and option:
        overview_bits.append(f"This page covers the {plan} plan, {option} option.")
    if launch:
        overview_bits.append(f"The scheme was launched on {launch}.")
    if manager:
        overview_bits.append(f"The fund manager is {manager}.")
    sections.append(Section(heading="Fund overview", text=" ".join(overview_bits)))

    description = _s(mf.get("description"))
    if description:
        sections.append(
            Section(heading="Investment objective", text=f"The stated objective of {scheme}: {description}")
        )

    expense = _num(mf.get("expense_ratio"))
    base_expense = _num(mf.get("base_expense_ratio"))
    if expense:
        text = f"The expense ratio of {scheme} is {expense}% (inclusive of GST)."
        if base_expense and base_expense != expense:
            text += f" The base expense ratio is {base_expense}%."
        sections.append(Section(heading="Expense ratio", text=text))

    exit_load = _s(mf.get("exit_load"))
    if exit_load:
        normalized = exit_load.rstrip(".")
        sections.append(
            Section(heading="Exit load", text=f"The exit load for {scheme} is: {normalized}.")
        )

    min_sip = mf.get("min_sip_investment")
    min_inv = mf.get("min_investment_amount")
    min_additional = mf.get("mini_additional_investment")
    money_bits: list[str] = []
    if min_sip is not None:
        money_bits.append(f"The minimum SIP investment is {_money(min_sip)}.")
    if min_inv is not None:
        money_bits.append(f"The minimum lumpsum investment is {_money(min_inv)}.")
    if min_additional is not None:
        money_bits.append(f"The minimum additional investment is {_money(min_additional)}.")
    if money_bits:
        sections.append(
            Section(heading="Minimum investment", text=f"For {scheme}: " + " ".join(money_bits))
        )

    lock_text = _lock_in_text(mf.get("lock_in"), (mf.get("additional_details") or {}).get("lock_in_yrs"))
    if lock_text:
        sections.append(
            Section(
                heading="Lock-in",
                text=f"The lock-in period for {scheme} is {lock_text} from the date of investment.",
            )
        )
    else:
        sections.append(Section(heading="Lock-in", text=f"There is no lock-in period for {scheme}."))

    return_stats = mf.get("return_stats") or []
    risk = ""
    if return_stats and isinstance(return_stats[0], dict):
        risk = _s(return_stats[0].get("risk"))
    if risk:
        sections.append(
            Section(
                heading="Riskometer",
                text=f"The riskometer risk level for {scheme} is {risk}.",
            )
        )

    benchmark_name = _s(mf.get("benchmark_name"))
    benchmark = _s(mf.get("benchmark"))
    if benchmark_name or benchmark:
        bench = benchmark_name or benchmark
        text = f"The benchmark index for {scheme} is {bench}."
        if benchmark_name and benchmark and benchmark_name.lower() != benchmark.lower():
            text += f" Groww lists the benchmark as {benchmark}."
        sections.append(Section(heading="Benchmark", text=text))

    aum = mf.get("aum")
    nav = mf.get("nav")
    nav_date = _s(mf.get("nav_date"))
    size_bits: list[str] = []
    if aum is not None:
        size_bits.append(f"The fund size (AUM) is ₹{_num(aum, 2)} crore.")
    if nav is not None:
        nav_text = f"The NAV is ₹{_num(nav, 3)}"
        if nav_date:
            nav_text += f" as of {nav_date}"
        size_bits.append(nav_text + ".")
    if size_bits:
        sections.append(
            Section(heading="Fund size and NAV", text=f"For {scheme}: " + " ".join(size_bits))
        )

    # Extra factual identifiers keep chunks self-contained for citations.
    facts: list[str] = [f"Scheme name: {scheme}"]
    if fund_name and fund_name.lower() != scheme.lower():
        facts.append(f"Fund name: {fund_name}")
    if fund_house:
        facts.append(f"Fund house: {fund_house}")
    if category:
        facts.append(f"Category: {category}")
    if sub_category:
        facts.append(f"Sub-category: {sub_category}")
    if plan:
        facts.append(f"Plan: {plan}")
    if option:
        facts.append(f"Option: {option}")
    if launch:
        facts.append(f"Launch date: {launch}")
    if manager:
        facts.append(f"Fund manager: {manager}")
    isin = _s(mf.get("isin"))
    if isin:
        facts.append(f"ISIN: {isin}")
    scheme_code = _s(mf.get("scheme_code"))
    if scheme_code:
        facts.append(f"Scheme code: {scheme_code}")
    registrar = _s(mf.get("registrar_agent"))
    if registrar:
        facts.append(f"Registrar and transfer agent: {registrar}")
    stamp_duty = _s(mf.get("stamp_duty"))
    if stamp_duty:
        facts.append(f"Stamp duty on investment: {stamp_duty}")
    rating = mf.get("groww_rating")
    if rating is not None:
        facts.append(f"Groww rating: {_num(rating)}")
    sections.append(Section(heading="Fund details", text="\n".join(facts)))

    return sections


# ---------------------------------------------------------------------------
# AMC overview page
# ---------------------------------------------------------------------------
def _table_rows(soup: BeautifulSoup, must_contain: str) -> list[list[str]]:
    needle = must_contain.lower()
    for table in soup.find_all("table"):
        rows: list[list[str]] = []
        has_needle = False
        for row in table.find_all("tr"):
            cells = [_clean(cell.get_text(" ", strip=True)) for cell in row.find_all(["th", "td"])]
            cells = [cell for cell in cells if cell]
            if not cells:
                continue
            rows.append(cells)
            if any(needle in cell.lower() for cell in cells):
                has_needle = True
        if has_needle and rows:
            return rows
    return []


def _sections_amc(soup: BeautifulSoup, source: SourceConfig) -> list[Section]:
    sections: list[Section] = []
    rows = _table_rows(soup, "Mutual fund name")
    key_lines: list[str] = []
    for row in rows:
        label = row[0]
        values = [value for value in row[1:] if value]
        if not values:
            continue
        key_lines.append(f"{label}: {'; '.join(values)}")

    overview = "HDFC Mutual Fund is an asset management company (AMC) in India."
    if key_lines:
        overview += "\n" + "\n".join(key_lines)
    sections.append(Section(heading="AMC overview", text=overview))

    # Count listed schemes without pulling any returns data.
    scheme_count = 0
    scheme_lines: list[str] = []
    for table in soup.find_all("table"):
        header = table.find("tr")
        if not header:
            continue
        header_text = _clean(header.get_text(" ", strip=True)).lower()
        if "fund name" in header_text and "returns" in header_text:
            for row in table.find_all("tr")[1:]:
                cells = [_clean(cell.get_text(" ", strip=True)) for cell in row.find_all(["th", "td"])]
                cells = [cell for cell in cells if cell]
                if len(cells) < 2:
                    continue
                name = cells[0]
                # Column order on Groww: Fund Name, Category, Risk, NAV, ...
                if name.lower().startswith("hdfc"):
                    scheme_lines.append(f"{name} — category {cells[1]}, risk {cells[2]}.")
            scheme_count = len(scheme_lines)
            break
    if scheme_count:
        sections.append(
            Section(
                heading="Schemes offered",
                text=(
                    f"The Groww AMC page lists {scheme_count} HDFC mutual fund schemes, "
                    "including equity, debt, and hybrid categories."
                ),
            )
        )
        sections.append(
            Section(
                heading="Scheme list",
                text="\n".join(scheme_lines),
            )
        )

    # Statement/download guidance is only included if it actually appears.
    body_text = _clean(soup.get_text(" ", strip=True))
    for keyword in ("capital gain", "capital gains", "statement download", "download statement"):
        match = re.search(re.escape(keyword), body_text, re.IGNORECASE)
        if match:
            start = max(0, match.start() - 120)
            end = min(len(body_text), match.end() + 200)
            sections.append(
                Section(
                    heading="Statements and downloads",
                    text=_clean(body_text[start:end]),
                )
            )
            break

    return sections


# ---------------------------------------------------------------------------
# Generic fallback
# ---------------------------------------------------------------------------
def _sections_generic(soup: BeautifulSoup, source: SourceConfig) -> list[Section]:
    container = soup.find("main") or soup.find("article") or soup.body or soup
    sections: list[Section] = []
    current_heading = "Overview"
    buffer: list[str] = []

    def flush() -> None:
        text = _clean(" ".join(buffer))
        if text:
            sections.append(Section(heading=current_heading, text=text))

    for element in container.find_all(["h1", "h2", "h3", "h4", "p", "li", "tr"]):
        name = element.name.lower()
        if name in {"h1", "h2", "h3", "h4"}:
            heading = _clean(element.get_text(" ", strip=True))
            if heading:
                flush()
                buffer = []
                current_heading = heading[:120]
        elif name == "tr":
            cells = [_clean(cell.get_text(" ", strip=True)) for cell in element.find_all(["th", "td"])]
            cells = [cell for cell in cells if cell]
            if len(cells) >= 2:
                buffer.append(f"{cells[0]}: {'; '.join(cells[1:])}")
            elif cells:
                buffer.append(cells[0])
        else:
            text = _clean(element.get_text(" ", strip=True))
            if text:
                buffer.append(text)
    flush()
    return sections or [Section(heading="Overview", text=source.title)]


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def extract_document(source: SourceConfig, html: str, fetched_at: str) -> RawDocument:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
        tag.decompose()
    for comment in soup.find_all(string=lambda text: isinstance(text, str) and text.strip().startswith("<!--")):
        comment.extract()

    next_data = _next_data(BeautifulSoup(html, "lxml"))
    mf_data: dict[str, Any] | None = None
    if next_data:
        page_props = next_data.get("props", {}).get("pageProps", {})
        for key in ("mfData", "mfServerSideData"):
            candidate = page_props.get(key)
            if isinstance(candidate, dict) and candidate.get("scheme_name"):
                mf_data = candidate
                break

    if mf_data:
        sections = _sections_scheme(mf_data, source)
    elif source.id == "amc-overview":
        sections = _sections_amc(soup, source)
        if len(sections) <= 1:
            sections = _sections_generic(soup, source)
    else:
        sections = _sections_generic(soup, source)

    # Normalize every section and drop empties.
    cleaned: list[Section] = []
    for section in sections:
        heading = _clean(section.heading) or "Overview"
        text = _clean(section.text)
        if text:
            cleaned.append(Section(heading=heading, text=text))
    if not cleaned:
        cleaned = [Section(heading="Overview", text=source.title)]

    text = _compose(cleaned)
    return RawDocument(
        source_id=source.id,
        url=source.url,
        title=source.title,
        category=source.category,
        scheme_name=_s(mf_data.get("scheme_name")) if mf_data else source.scheme_name,
        fetched_at=fetched_at,
        content_hash=_hash(text),
        text=text,
        sections=cleaned,
    )
