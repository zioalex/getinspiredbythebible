import "fake-indexeddb/auto";
import {
  render,
  screen,
  waitFor,
  fireEvent,
  within,
} from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { NextIntlClientProvider } from "next-intl";
import Home from "./ChatIsland";
import enMessages from "../../../messages/en.json";
import { streamMessage, getCrisisResources } from "@/lib/api";
import {
  listConversations,
  getMessages,
  clearAll,
  __resetDbCache,
} from "@/lib/conversationStore";
import { crisisFixture } from "@/test/crisisFixtures";
import { getCrisisRegionOverride } from "@/lib/crisisRegion";

// BITB-255: the crisis card renders above the reply and survives stop/error.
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

const CRISIS_CHUNK = { type: "crisis_resources", resources: crisisFixture };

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
  const form = box.closest("form")!;
  fireEvent.submit(form);
}

describe("ChatIsland crisis card (BITB-255)", () => {
  beforeEach(async () => {
    vi.mocked(streamMessage).mockReset();
    window.localStorage.clear();
    __resetDbCache();
    await clearAll();
  });

  it("renders the card ABOVE the assistant reply and persists it", async () => {
    vi.mocked(streamMessage).mockImplementation(async function* () {
      yield CRISIS_CHUNK as never;
      yield { type: "metadata", message_id: "m1", provider: "p", model: "m" };
      yield { type: "content", content: "I am here with you." };
      yield { type: "completion", verses_cited: [] };
    });
    renderChat();
    await send("I want to end it all");

    const card = await screen.findByTestId("crisis-resources-card");
    const reply = await screen.findByText("I am here with you.");
    expect(
      card.compareDocumentPosition(reply) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "Call Telefono Amico" }),
    ).toHaveAttribute("href", "tel:+390223272327");

    // Saved turn keeps the card.
    await waitFor(async () => {
      const [conv] = await listConversations();
      expect(conv).toBeDefined();
      const msgs = await getMessages(conv.id);
      expect(msgs.find((m) => m.role === "assistant")?.crisisResources).toEqual(
        crisisFixture,
      );
    });
  });

  it.each([
    ["no resources", { type: "crisis_resources" }],
    ["empty resources object", { type: "crisis_resources", resources: {} }],
    ["null resources", { type: "crisis_resources", resources: null }],
  ])(
    "BITB-433: shows the fallback card for a chunk with %s",
    async (_label, chunk) => {
      vi.mocked(streamMessage).mockImplementation(async function* () {
        yield chunk as never;
        yield { type: "content", content: "I am here with you." };
        yield { type: "completion", verses_cited: [] };
      });
      renderChat();
      await send("I want to end it all");

      await screen.findByTestId("crisis-resources-card");
      expect(screen.getByTestId("crisis-local-emergency")).toBeInTheDocument();
      expect(
        within(screen.getByTestId("crisis-local-emergency")).getByRole("link"),
      ).toHaveAttribute("href", "tel:112");
      expect(
        screen.queryByRole("link", { name: enMessages.Crisis.international }),
      ).toBeNull();
      expect(await screen.findByText("I am here with you.")).toBeVisible();
    },
  );

  it("keeps the card when the stream errors after it arrived", async () => {
    vi.mocked(streamMessage).mockImplementation(async function* () {
      yield CRISIS_CHUNK as never;
      throw new Error("LLM exploded");
    });
    vi.spyOn(console, "error").mockImplementation(() => {});
    renderChat();
    await send("I want to end it all");

    await screen.findByText(enMessages.Chat.errorConnection);
    expect(screen.getByTestId("crisis-resources-card")).toBeInTheDocument();
  });

  it("keeps the card when the user stops streaming", async () => {
    vi.mocked(streamMessage).mockImplementation(async function* (_m, _h, opts) {
      yield CRISIS_CHUNK as never;
      await new Promise<void>((resolve) =>
        opts?.signal?.addEventListener("abort", () => resolve()),
      );
    });
    renderChat();
    await send("I want to end it all");

    await screen.findByTestId("crisis-resources-card");
    fireEvent.click(
      await screen.findByLabelText(enMessages.Chat.stopGenerating),
    );
    await waitFor(() =>
      expect(
        screen.queryByLabelText(enMessages.Chat.stopGenerating),
      ).toBeNull(),
    );
    expect(screen.getByTestId("crisis-resources-card")).toBeInTheDocument();
  });

  it("shows no card on a normal turn", async () => {
    vi.mocked(streamMessage).mockImplementation(async function* () {
      yield { type: "metadata", message_id: "m1", provider: "p", model: "m" };
      yield { type: "content", content: "David killed Goliath." };
      yield { type: "completion", verses_cited: [] };
    });
    renderChat();
    await send("Who killed Goliath?");
    await screen.findByText("David killed Goliath.");
    expect(screen.queryByTestId("crisis-resources-card")).toBeNull();
  });

  async function openPickerAndChoose(code: string) {
    vi.mocked(streamMessage).mockImplementation(async function* () {
      yield CRISIS_CHUNK as never;
      yield { type: "metadata", message_id: "m1", provider: "p", model: "m" };
      yield { type: "content", content: "I am here with you." };
      yield { type: "completion", verses_cited: [] };
    });
    renderChat();
    await send("I want to end it all");
    await screen.findByText("I am here with you.");
    fireEvent.click(
      await screen.findByRole("button", { name: "Not in Italy?" }),
    );
    fireEvent.change(screen.getByLabelText(enMessages.Crisis.chooseCountry), {
      target: { value: code },
    });
  }

  it("re-renders the card in place with the picked country's numbers and saves them", async () => {
    vi.mocked(getCrisisResources).mockResolvedValue({
      ...crisisFixture,
      country: "US",
      country_source: "override",
      emergency: { number: "911" },
      lines: [
        {
          name: "988 Suicide & Crisis Lifeline",
          phone: "988",
          sms: "988",
          hours: null,
          url: null,
        },
      ],
    });
    await openPickerAndChoose("US");

    expect(
      await screen.findByRole("link", { name: /Emergency number: 911/ }),
    ).toHaveAttribute("href", "tel:911");
    expect(
      screen.getByRole("link", { name: "Call 988 Suicide & Crisis Lifeline" }),
    ).toHaveAttribute("href", "tel:988");
    expect(screen.queryByRole("link", { name: /Telefono Amico/ })).toBeNull();
    expect(screen.getAllByTestId("crisis-resources-card")).toHaveLength(1);
    expect(getCrisisResources).toHaveBeenCalledWith("US", "en", "self_harm");
    expect(getCrisisRegionOverride()).toBe("US");
    // Success: the "from your next message" note is not shown.
    expect(screen.queryByRole("status")).toBeNull();

    // History saves the NEW card, not the old one.
    await waitFor(async () => {
      const [conv] = await listConversations();
      const msgs = await getMessages(conv.id);
      expect(
        msgs.find((m) => m.role === "assistant")?.crisisResources?.country,
      ).toBe("US");
    });
  });

  it("keeps the old card and shows the next-message note when the fetch fails", async () => {
    vi.mocked(getCrisisResources).mockRejectedValue(new Error("offline"));
    await openPickerAndChoose("US");

    expect(await screen.findByRole("status")).toHaveTextContent(
      "We'll use United States numbers from your next message.",
    );
    expect(
      screen.getByRole("link", { name: "Call Telefono Amico" }),
    ).toBeInTheDocument();
    expect(getCrisisRegionOverride()).toBe("US");
  });
});

describe("ChatIsland crisis card stays in view (BITB-542)", () => {
  beforeEach(async () => {
    vi.mocked(streamMessage).mockReset();
    window.localStorage.clear();
    __resetDbCache();
    await clearAll();
  });

  it("rests on the top of the reply that carries the card, not on the end", async () => {
    const calls: { el: Element; arg: unknown }[] = [];
    Element.prototype.scrollIntoView = vi.fn(function (
      this: Element,
      arg?: unknown,
    ) {
      calls.push({ el: this, arg });
    });
    vi.mocked(streamMessage).mockImplementation(async function* () {
      yield CRISIS_CHUNK as never;
      yield { type: "content", content: "I am here with you." };
      yield { type: "completion", verses_cited: [] };
    });
    renderChat();
    await send("I want to end it all");

    const card = await screen.findByTestId("crisis-resources-card");
    await screen.findByText("I am here with you.");
    await waitFor(() => {
      const messageScrolls = calls.filter((c) => c.el.contains(card));
      expect(messageScrolls.length).toBeGreaterThan(0);
      expect(messageScrolls.at(-1)!.arg).toEqual({
        behavior: "smooth",
        block: "start",
      });
    });
    // After the card arrived, nothing scrolls to the end of the thread.
    const first = calls.findIndex((c) => c.el.contains(card));
    expect(
      calls.slice(first).filter((c) => c.el.childElementCount === 0),
    ).toEqual([]);
  });
});

describe("ChatIsland keeps the reply's top in view (BITB-547)", () => {
  beforeEach(async () => {
    vi.mocked(streamMessage).mockReset();
    window.localStorage.clear();
    __resetDbCache();
    await clearAll();
  });

  it("rests on the top of a normal reply, not on the end", async () => {
    const calls: { el: Element; arg: unknown }[] = [];
    Element.prototype.scrollIntoView = vi.fn(function (
      this: Element,
      arg?: unknown,
    ) {
      calls.push({ el: this, arg });
    });
    vi.mocked(streamMessage).mockImplementation(async function* () {
      yield { type: "content", content: "Take heart. " };
      yield { type: "content", content: "You are not alone." };
      yield { type: "completion", verses_cited: [] };
    });
    renderChat();
    await send("I feel anxious");

    const reply = await screen.findByText("Take heart. You are not alone.");
    await waitFor(() => {
      const onReply = calls.filter((c) => c.el.contains(reply));
      expect(onReply.at(-1)?.arg).toEqual({
        behavior: "smooth",
        block: "start",
      });
    });
    const first = calls.findIndex((c) => c.el.contains(reply));
    expect(
      calls.slice(first).filter((c) => c.el.childElementCount === 0),
    ).toEqual([]);
  });
});

describe("ChatIsland stops following once the user scrolls (BITB-547)", () => {
  beforeEach(async () => {
    vi.mocked(streamMessage).mockReset();
    window.localStorage.clear();
    __resetDbCache();
    await clearAll();
  });

  it("does not move the view again after a wheel gesture", async () => {
    const calls: unknown[] = [];
    Element.prototype.scrollIntoView = vi.fn((arg?: unknown) => {
      calls.push(arg);
    });
    let resume = () => {};
    const gate = new Promise<void>((resolve) => {
      resume = resolve;
    });
    vi.mocked(streamMessage).mockImplementation(async function* () {
      yield { type: "content", content: "Take heart. " };
      await gate;
      yield { type: "content", content: "You are not alone." };
      yield { type: "completion", verses_cited: [] };
    });
    renderChat();
    await send("I feel anxious");

    const first = await screen.findByText("Take heart.");
    fireEvent.wheel(first);
    const before = calls.length;
    resume();
    await screen.findByText("Take heart. You are not alone.");
    expect(calls.length).toBe(before);
  });

  it("keeps a wheel gesture made while waiting for the reply", async () => {
    const calls: unknown[] = [];
    Element.prototype.scrollIntoView = vi.fn((arg?: unknown) => {
      calls.push(arg);
    });
    let resume = () => {};
    const gate = new Promise<void>((resolve) => {
      resume = resolve;
    });
    vi.mocked(streamMessage).mockImplementation(async function* () {
      await gate;
      yield { type: "content", content: "Take heart." };
      yield { type: "completion", verses_cited: [] };
    });
    renderChat();
    await send("I feel anxious");

    fireEvent.wheel(await screen.findByText("I feel anxious"));
    const before = calls.length;
    resume();
    await screen.findByText("Take heart.");
    expect(calls.length).toBe(before);
  });
});
