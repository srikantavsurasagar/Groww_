import { useEffect, useRef } from "react";
import type { UseChat } from "../hooks/useChat";
import { Composer } from "./Composer";
import { Disclaimer } from "./Disclaimer";
import { EmptyState } from "./EmptyState";
import { MessageList } from "./MessageList";
import { NewChatButton } from "./NewChatButton";
import { TypingIndicator } from "./TypingIndicator";

export function ChatWindow({
  messages,
  pending,
  examples,
  examplesLoading,
  send,
  retry,
  reset,
}: UseChat) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = scrollRef.current;
    if (node) {
      node.scrollTop = node.scrollHeight;
    }
  }, [messages, pending]);

  const status = pending
    ? "Assistant is typing"
    : messages.length > 0
      ? "Response ready"
      : "Ready for a question";

  return (
    <div className="app">
      <header className="app__header">
        <div className="brand">
          <span className="brand__mark" aria-hidden="true">
            G
          </span>
          <div>
            <p className="brand__name">Groww Mutual Fund FAQ</p>
            <p className="brand__sub">HDFC schemes · approved sources only</p>
          </div>
        </div>
        <div className="app__header-actions">
          <Disclaimer variant="header" />
          <NewChatButton onReset={reset} disabled={pending} />
        </div>
      </header>

      <main className="app__main">
        <div className="chat" ref={scrollRef}>
          {messages.length === 0 ? (
            <EmptyState
              examples={examples}
              examplesLoading={examplesLoading}
              onSelect={send}
              disabled={pending}
            />
          ) : (
            <MessageList messages={messages} onRetry={retry} />
          )}
          {pending ? <TypingIndicator /> : null}
        </div>
      </main>

      <footer className="app__footer">
        <Composer onSend={send} disabled={pending} />
        <Disclaimer />
      </footer>

      <p className="sr-only" aria-live="polite">
        {status}
      </p>
    </div>
  );
}
