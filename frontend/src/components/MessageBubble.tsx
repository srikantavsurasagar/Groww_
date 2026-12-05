import type { ChatMessage, ResponseType } from "../types";
import { CitationCard } from "./CitationCard";

const TYPE_LABELS: Record<ResponseType, string> = {
  answer: "Answer",
  refusal: "Advice not available",
  privacy: "Privacy protected",
  performance_redirect: "Returns not provided",
  out_of_scope: "Outside scope",
  no_answer: "Not in approved sources",
  error: "Error",
  greeting: "Hello",
  clarification: "Which scheme?",
};

export function MessageBubble({
  message,
  onRetry,
}: {
  message: ChatMessage;
  onRetry: () => void | Promise<void>;
}) {
  if (message.role === "user") {
    return (
      <div className="message message--user">
        <div className="bubble bubble--user">{message.text}</div>
      </div>
    );
  }

  if (message.role === "error") {
    return (
      <div className="message message--assistant">
        <div className="bubble bubble--error" role="alert">
          <span className="bubble__badge">{TYPE_LABELS.error}</span>
          <p className="bubble__text">{message.text}</p>
          <button
            type="button"
            className="button button--ghost"
            onClick={() => void onRetry()}
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  const { response } = message;
  return (
    <div className="message message--assistant">
      <div className={`bubble bubble--${response.type}`}>
        <span className="bubble__badge">{TYPE_LABELS[response.type]}</span>
        <p className="bubble__text">{response.answer}</p>
        {response.degraded ? (
          <span className="bubble__meta" title="Generated without the language model">
            Offline extractive mode
          </span>
        ) : null}
        {response.citation ? <CitationCard citation={response.citation} /> : null}
      </div>
    </div>
  );
}
