"""RAG Stage 5c — grounded prompt construction."""

from __future__ import annotations

from backend.app.models.schemas import RetrievedChunk

SYSTEM_PROMPT = """You answer factual questions about HDFC Mutual Fund schemes using ONLY the
provided context from approved Groww pages.

Rules:
- Facts only. Never give investment advice, recommendations, rankings,
  predictions, or buy/sell guidance.
- Never compute, compare, or claim returns or performance.
- Answer in at most 3 sentences.
- Use only facts present in the context. If the context does not contain the
  answer, say you cannot find it in the approved sources.
- Do not include URLs; the system attaches the citation.
- Do not ask for or repeat PAN, Aadhaar, account numbers, OTPs, emails, or
  phone numbers.
"""


def _history_block(history: list[dict[str, str]] | None) -> str:
    if not history:
        return ""
    lines: list[str] = []
    for turn in history[-2:]:
        role = turn.get("role", "user")
        text = turn.get("text_redacted", "").strip()
        if text:
            lines.append(f"{role}: {text}")
    return "\n".join(lines)


def build_user_prompt(
    question: str,
    chunks: list[RetrievedChunk],
    history: list[dict[str, str]] | None = None,
    max_context_chars: int = 6000,
) -> str:
    """Build the user prompt, truncating only whole chunks to the budget."""

    budget = max(500, max_context_chars)
    blocks: list[str] = []
    used = 0
    for index, chunk in enumerate(chunks, start=1):
        page = chunk.metadata.page_title
        section = chunk.metadata.section_heading
        block = f"[S{index}] page: {page}\nsection: {section}\ntext: {chunk.text}"
        if used + len(block) > budget and blocks:
            break
        blocks.append(block)
        used += len(block)

    context = "\n\n".join(blocks) if blocks else "(no approved context found)"
    history_text = _history_block(history)
    parts = ["Context (approved source pages):", context]
    if history_text:
        parts.extend(["", "Conversation so far (redacted, last 2 turns):", history_text])
    parts.extend(["", f"Question: {question}", "", "Answer in at most 3 sentences, facts only."])
    return "\n".join(parts)
