import { useRef, useState } from "react";
import type { KeyboardEvent } from "react";

const MAX_CHARS = 500;

export function Composer({
  onSend,
  disabled,
}: {
  onSend: (text: string) => void | Promise<void>;
  disabled?: boolean;
}) {
  const [value, setValue] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const remaining = MAX_CHARS - value.length;
  const tooLong = value.length > MAX_CHARS;
  const canSend = value.trim().length > 0 && !tooLong && !disabled;

  function submit() {
    if (!canSend) {
      return;
    }
    const text = value.trim();
    setValue("");
    if (textareaRef.current) {
      textareaRef.current.style.height = "auto";
    }
    void onSend(text);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form
      className="composer"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <label className="sr-only" htmlFor="composer-input">
        Ask about HDFC mutual fund schemes
      </label>
      <textarea
        id="composer-input"
        ref={textareaRef}
        className="composer__input"
        placeholder="Ask about HDFC schemes…"
        rows={1}
        maxLength={MAX_CHARS}
        value={value}
        disabled={disabled}
        onChange={(event) => {
          setValue(event.target.value);
          const node = event.target;
          node.style.height = "auto";
          node.style.height = `${Math.min(node.scrollHeight, 160)}px`;
        }}
        onKeyDown={handleKeyDown}
      />
      <div className="composer__actions">
        <span
          className={`composer__count ${remaining < 50 ? "composer__count--low" : ""}`}
          aria-live="polite"
        >
          {remaining}
        </span>
        <button
          type="submit"
          className="button button--primary"
          disabled={!canSend}
          aria-label="Send message"
        >
          Send
        </button>
      </div>
    </form>
  );
}
