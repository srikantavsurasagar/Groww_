import type { ChatMessage } from "../types";
import { MessageBubble } from "./MessageBubble";

export function MessageList({
  messages,
  onRetry,
}: {
  messages: ChatMessage[];
  onRetry: () => void | Promise<void>;
}) {
  return (
    <div className="messages" role="log" aria-live="polite" aria-relevant="additions">
      {messages.map((message) => (
        <MessageBubble key={message.id} message={message} onRetry={onRetry} />
      ))}
    </div>
  );
}
