import { Disclaimer } from "./Disclaimer";

export function EmptyState({
  examples,
  examplesLoading,
  onSelect,
  disabled,
}: {
  examples: string[];
  examplesLoading: boolean;
  onSelect: (question: string) => void | Promise<void>;
  disabled?: boolean;
}) {
  return (
    <section className="empty" aria-labelledby="empty-title">
      <h1 id="empty-title" className="empty__title">
        Ask about HDFC Mutual Fund schemes
      </h1>
      <p className="empty__subtitle">
        I answer factual questions from approved Groww pages — expense ratio, exit load,
        minimum SIP, lock-in, riskometer, and benchmark.
      </p>
      <div className="empty__examples" aria-busy={examplesLoading}>
        {examples.slice(0, 3).map((question) => (
          <button
            key={question}
            type="button"
            className="chip"
            disabled={disabled}
            onClick={() => void onSelect(question)}
          >
            {question}
          </button>
        ))}
      </div>
      <div className="empty__note">
        <Disclaimer />
      </div>
    </section>
  );
}
