import type { ApiErrorDetail, ChatResponse } from "../types";

const FALLBACK_BASE_URL = "http://localhost:8000";
const REQUEST_TIMEOUT_MS = 30_000;

export const API_BASE_URL: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ??
  FALLBACK_BASE_URL;

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
      signal: controller.signal,
    });

    if (!response.ok) {
      let detail: ApiErrorDetail | undefined;
      try {
        const body = (await response.json()) as { detail?: ApiErrorDetail };
        detail = body.detail;
      } catch {
        detail = undefined;
      }
      throw new ApiError(
        response.status,
        detail?.code ?? "request_failed",
        detail?.message ?? "The request failed. Please try again.",
      );
    }

    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError(0, "timeout", "The request took too long. Please try again.");
    }
    throw new ApiError(
      0,
      "network_error",
      "Could not reach the answer service. Is the backend running?",
    );
  } finally {
    window.clearTimeout(timer);
  }
}

export async function sendChat(
  message: string,
  sessionId: string | null,
): Promise<ChatResponse> {
  return request<ChatResponse>("/api/chat", {
    method: "POST",
    body: JSON.stringify({ message, session_id: sessionId }),
  });
}

export async function resetSession(sessionId: string | null): Promise<void> {
  await request<{ ok: boolean }>("/api/session/reset", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId }),
  });
}

export async function fetchExamples(): Promise<string[]> {
  const body = await request<{ examples: string[] }>("/api/examples", {
    method: "GET",
  });
  return body.examples;
}
