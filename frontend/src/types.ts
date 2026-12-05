export type ResponseType =
  | "answer"
  | "refusal"
  | "privacy"
  | "performance_redirect"
  | "out_of_scope"
  | "no_answer"
  | "error"
  | "greeting"
  | "clarification";

export interface Citation {
  title: string;
  url: string;
  scheme: string;
  category: string;
}

export interface ChatResponse {
  session_id: string;
  message_id: string;
  type: ResponseType;
  answer: string;
  citation: Citation | null;
  last_updated: string;
  degraded: boolean;
}

export interface ApiErrorDetail {
  code: string;
  message: string;
}

export type ChatMessage =
  | { id: string; role: "user"; text: string }
  | { id: string; role: "assistant"; response: ChatResponse }
  | { id: string; role: "error"; text: string; retryText: string };
