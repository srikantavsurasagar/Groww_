export function TypingIndicator() {
  return (
    <div className="typing" role="status" aria-label="Assistant is typing">
      <span className="typing__dot" />
      <span className="typing__dot" />
      <span className="typing__dot" />
    </div>
  );
}
