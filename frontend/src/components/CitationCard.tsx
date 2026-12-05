import type { Citation } from "../types";

export function CitationCard({ citation }: { citation: Citation }) {
  return (
    <a
      className="citation"
      href={citation.url}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={`Open source: ${citation.title}`}
    >
      <span className="citation__eyebrow">Source</span>
      <span className="citation__title">{citation.title}</span>
      <span className="citation__meta">
        {citation.scheme} · {citation.category}
      </span>
    </a>
  );
}
