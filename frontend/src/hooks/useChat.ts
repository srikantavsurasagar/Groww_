import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, fetchExamples, resetSession, sendChat } from "../api/client";
import type { ChatMessage } from "../types";

const SESSION_KEY = "groww-mf-faq-session";
const STATIC_EXAMPLES = [
  "What is the expense ratio of HDFC Flexi Cap Fund?",
  "What is the lock-in period for HDFC ELSS Tax Saver Fund?",
  "What is the minimum SIP for HDFC Mid Cap Fund?",
];

function newId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function readSession(): string | null {
  try {
    return window.sessionStorage.getItem(SESSION_KEY);
  } catch {
    return null;
  }
}

function writeSession(sessionId: string | null): void {
  try {
    if (sessionId) {
      window.sessionStorage.setItem(SESSION_KEY, sessionId);
    } else {
      window.sessionStorage.removeItem(SESSION_KEY);
    }
  } catch {
    // Session storage can be unavailable (private mode); in-memory state still works.
  }
}

export interface UseChat {
  messages: ChatMessage[];
  pending: boolean;
  examples: string[];
  examplesLoading: boolean;
  sessionId: string | null;
  send: (text: string) => Promise<void>;
  retry: () => Promise<void>;
  reset: () => Promise<void>;
}

export function useChat(): UseChat {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [pending, setPending] = useState(false);
  const [examples, setExamples] = useState<string[]>(STATIC_EXAMPLES);
  const [examplesLoading, setExamplesLoading] = useState(true);
  const [sessionId, setSessionId] = useState<string | null>(() => readSession());
  const failedRef = useRef<string | null>(null);
  const inFlight = useRef(false);

  useEffect(() => {
    let cancelled = false;
    fetchExamples()
      .then((items) => {
        if (!cancelled && items.length >= 3) {
          setExamples(items.slice(0, 3));
        }
      })
      .catch(() => {
        // Static fallback already rendered; the API may not be running yet.
      })
      .finally(() => {
        if (!cancelled) {
          setExamplesLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const run = useCallback(async (text: string, echoUser: boolean) => {
    if (inFlight.current) {
      return;
    }
    inFlight.current = true;
    failedRef.current = null;
    if (echoUser) {
      setMessages((current) => [
        ...current,
        { id: newId(), role: "user", text },
      ]);
    }
    setPending(true);
    try {
      const response = await sendChat(text, readSession());
      writeSession(response.session_id);
      setSessionId(response.session_id);
      setMessages((current) => [
        ...current,
        { id: newId(), role: "assistant", response },
      ]);
    } catch (error) {
      const message =
        error instanceof ApiError
          ? error.message
          : "Something went wrong. Please try again.";
      failedRef.current = text;
      setMessages((current) => [
        ...current,
        { id: newId(), role: "error", text: message, retryText: text },
      ]);
    } finally {
      inFlight.current = false;
      setPending(false);
    }
  }, []);

  const send = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || trimmed.length > 500) {
        return;
      }
      await run(trimmed, true);
    },
    [run],
  );

  const retry = useCallback(async () => {
    const text = failedRef.current;
    if (!text) {
      return;
    }
    setMessages((current) => current.filter((message) => message.role !== "error"));
    await run(text, false);
  }, [run]);

  const reset = useCallback(async () => {
    const current = readSession();
    writeSession(null);
    setSessionId(null);
    setMessages([]);
    failedRef.current = null;
    if (current) {
      try {
        await resetSession(current);
      } catch {
        // Local reset already succeeded; the server can expire the session by TTL.
      }
    }
  }, []);

  return {
    messages,
    pending,
    examples,
    examplesLoading,
    sessionId,
    send,
    retry,
    reset,
  };
}
