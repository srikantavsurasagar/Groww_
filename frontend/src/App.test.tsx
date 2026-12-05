import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

const EXAMPLES = [
  "What is the expense ratio of HDFC Flexi Cap Fund?",
  "What is the lock-in period for HDFC ELSS Tax Saver Fund?",
  "What is the minimum SIP for HDFC Mid Cap Fund?",
];

const ANSWER = {
  session_id: "ses-1",
  message_id: "msg-1",
  type: "answer",
  answer:
    "The lock-in period for HDFC ELSS Tax Saver Fund is 3 years.\n\nLast updated from sources: 2026-12-05",
  citation: {
    title: "HDFC ELSS Tax Saver Fund Direct Plan Growth",
    url: "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth",
    scheme: "HDFC ELSS Tax Saver Fund Direct Plan Growth",
    category: "ELSS",
  },
  last_updated: "2026-12-05",
  degraded: true,
};

function jsonResponse(body: unknown, status = 200): Promise<Response> {
  return Promise.resolve(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

let chatHandler: (() => Promise<Response>) | null = null;

function installFetchMock() {
  chatHandler = null;
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/examples")) {
        return jsonResponse({ examples: EXAMPLES });
      }
      if (url.endsWith("/api/session/reset")) {
        return jsonResponse({ ok: true });
      }
      if (url.endsWith("/api/chat")) {
        if (!chatHandler) {
          return jsonResponse({ detail: { code: "x", message: "no handler" } }, 500);
        }
        return chatHandler();
      }
      return jsonResponse({ detail: { code: "not_found", message: "missing" } }, 404);
    }),
  );
}

beforeEach(() => {
  installFetchMock();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("renders the welcome state, three examples, and the disclaimer", async () => {
    render(<App />);

    expect(
      screen.getByRole("heading", { name: /ask about hdfc mutual fund schemes/i }),
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getAllByRole("button", { name: /hdfc/i })).toHaveLength(3);
    });
    expect(screen.getAllByText("Facts-only. No investment advice.").length).toBeGreaterThanOrEqual(2);
  });

  it("shows a typing indicator, then the answer and a safe citation link", async () => {
    let resolveChat: (response: Response) => void = () => undefined;
    chatHandler = () =>
      new Promise<Response>((resolve) => {
        resolveChat = resolve;
      });

    const user = userEvent.setup();
    render(<App />);

    const example = await screen.findByRole("button", {
      name: /lock-in period/i,
    });
    await user.click(example);

    expect(await screen.findByLabelText("Assistant is typing")).toBeInTheDocument();

    resolveChat(
      await jsonResponse(ANSWER),
    );

    const link = await screen.findByRole("link", { name: /open source/i });
    expect(link).toHaveAttribute("href", ANSWER.citation.url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(
      screen.getByText((content) => content.includes("The lock-in period for HDFC")),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("Assistant is typing")).not.toBeInTheDocument();
  });

  it("renders an error with a working retry", async () => {
    let calls = 0;
    chatHandler = () => {
      calls += 1;
      if (calls === 1) {
        return jsonResponse(
          { detail: { code: "network_error", message: "Could not reach the answer service." } },
          503,
        );
      }
      return jsonResponse(ANSWER);
    };

    const user = userEvent.setup();
    render(<App />);

    await user.type(screen.getByRole('textbox', { name: /ask about hdfc mutual fund schemes/i }), "lock-in?");
    await user.keyboard("{Enter}");

    expect(await screen.findByRole("alert")).toHaveTextContent(/could not reach/i);

    await user.click(screen.getByRole("button", { name: /retry/i }));

    expect(await screen.findByRole("link", { name: /open source/i })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(calls).toBe(2);
  });

  it("clears the conversation when starting a new chat", async () => {
    chatHandler = () => jsonResponse(ANSWER);

    const user = userEvent.setup();
    render(<App />);

    await user.type(screen.getByRole('textbox', { name: /ask about hdfc mutual fund schemes/i }), "lock-in?");
    await user.keyboard("{Enter}");
    await screen.findByRole("link", { name: /open source/i });

    await user.click(screen.getByRole("button", { name: /new chat/i }));

    expect(
      await screen.findByRole("heading", { name: /ask about hdfc mutual fund schemes/i }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /open source/i })).not.toBeInTheDocument();
  });

  it("sends with Enter and inserts a newline with Shift+Enter", async () => {
    chatHandler = () => jsonResponse(ANSWER);

    const user = userEvent.setup();
    render(<App />);

    const input = screen.getByRole('textbox', { name: /ask about hdfc mutual fund schemes/i });
    await user.type(input, "line one");
    await user.keyboard("{Shift>}{Enter}{/Shift}");
    await user.type(input, "line two");
    expect(input).toHaveValue("line one\nline two");
    expect(screen.queryByRole("link", { name: /open source/i })).not.toBeInTheDocument();
  });
});
