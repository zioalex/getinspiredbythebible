import "fake-indexeddb/auto";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { NextIntlClientProvider } from "next-intl";
import Home from "./ChatIsland";
import enMessages from "../../../messages/en.json";
import { streamMessage, submitFeedback, getCrisisResources } from "@/lib/api";
import { clearAll, __resetDbCache } from "@/lib/conversationStore";

// BITB-398: feedback carries response_time_ms and session_id.
Element.prototype.scrollIntoView = vi.fn();

vi.mock("react-markdown", () => ({
  default: ({ children }: { children: string }) => <p>{children}</p>,
  defaultUrlTransform: (url: string) => url,
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    streamMessage: vi.fn(),
    getCrisisResources: vi.fn(),
    getChapter: vi.fn(),
    getTranslations: vi.fn().mockResolvedValue([]),
    submitFeedback: vi.fn(),
    getOrCreateSessionId: vi.fn().mockReturnValue("test-session-id"),
    resetSessionId: vi.fn().mockReturnValue("test-session-id-2"),
    checkBackendReady: vi.fn().mockResolvedValue(true),
    warmupBackend: vi.fn((onReady: () => void) => {
      onReady();
    }),
    getBookNames: vi.fn().mockResolvedValue({
      localized_to_english: {},
      multi_word_names: [],
    }),
  };
});

vi.mock("@/lib/featureFlags", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/featureFlags")>()),
  followUpsEnabled: () => true,
}));

vi.mock("@/i18n/navigation", () => ({
  Link: ({ children, ...props }: React.PropsWithChildren) => (
    <a {...props}>{children}</a>
  ),
  redirect: vi.fn(),
  usePathname: vi.fn().mockReturnValue("/"),
  useRouter: vi.fn().mockReturnValue({ replace: vi.fn() }),
}));

vi.mock("@/i18n/routing", () => ({
  routing: { locales: ["en"], defaultLocale: "en" },
}));

vi.mock("@/lib/turnstile", () => ({
  useTurnstile: vi.fn(() => ({
    isReady: true,
    isEnabled: false,
    token: null,
    configLoaded: true,
    refreshToken: vi.fn(),
    awaitToken: vi.fn().mockResolvedValue(null),
  })),
}));

const META = {
  type: "metadata",
  message_id: "m-398",
  provider: "p",
  model: "test-model",
};

function renderChat() {
  return render(
    <NextIntlClientProvider locale="en" messages={enMessages}>
      <Home />
    </NextIntlClientProvider>,
  );
}

async function send(text: string) {
  const box = await screen.findByPlaceholderText(
    enMessages.Chat.inputPlaceholder,
  );
  fireEvent.change(box, { target: { value: text } });
  fireEvent.submit(box.closest("form")!);
}

describe("ChatIsland feedback metadata (BITB-398)", () => {
  beforeEach(async () => {
    vi.mocked(streamMessage).mockReset();
    vi.mocked(submitFeedback).mockReset();
    vi.mocked(submitFeedback).mockResolvedValue({
      id: 1,
      message_id: "m-398",
      rating: "positive",
      created_at: "2026-12-12T00:00:00Z",
    });
    window.localStorage.clear();
    __resetDbCache();
    await clearAll();
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("sends response_time_ms, session_id, model and verses with feedback", async () => {
    vi.mocked(streamMessage).mockImplementation(async function* () {
      yield META as never;
      yield { type: "content", content: "God so loved the world (John 3:16)." };
      yield {
        type: "completion",
        verses_cited: ["John 3:16"],
        resolved_verses: [],
      } as never;
    });
    renderChat();
    await send("Tell me about love");

    const thumbsDown = await screen.findByLabelText(
      enMessages.Feedback.thumbsDown,
    );
    fireEvent.click(thumbsDown);
    // Sending from the pending panel commits immediately (no 10s wait).
    fireEvent.click(await screen.findByText(enMessages.Feedback.send));

    await waitFor(() => expect(submitFeedback).toHaveBeenCalledTimes(1));
    const req = vi.mocked(submitFeedback).mock.calls[0][0];
    expect(req.message_id).toBe("m-398");
    expect(req.session_id).toBe("test-session-id");
    expect(req.model_used).toBe("test-model");
    expect(typeof req.response_time_ms).toBe("number");
    expect(req.response_time_ms).toBeGreaterThanOrEqual(0);
    expect(req.verses_cited?.map((v) => v.toLowerCase())).toEqual([
      "john 3:16",
    ]);
  });
});
