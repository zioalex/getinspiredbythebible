import "fake-indexeddb/auto";
import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { NextIntlClientProvider } from "next-intl";
import Home from "./ChatIsland";
import { streamMessage } from "@/lib/api";
import { clearAll, __resetDbCache } from "@/lib/conversationStore";

// BITB-301: `?prompt=` from the topic pages prefills the composer, is never
// auto-sent, and is always stripped from the URL.
Element.prototype.scrollIntoView = vi.fn();

const { mockReplace } = vi.hoisted(() => ({ mockReplace: vi.fn() }));

vi.mock("react-markdown", () => ({
  default: ({ children }: { children: string }) => <p>{children}</p>,
  defaultUrlTransform: (url: string) => url,
}));

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    streamMessage: vi.fn(),
    finalizeMessage: vi.fn(),
    getChapter: vi.fn(),
    getTranslations: vi.fn().mockResolvedValue([]),
    submitFeedback: vi.fn(),
    getOrCreateSessionId: vi.fn().mockReturnValue("test-session-id"),
    resetSessionId: vi.fn().mockReturnValue("rotated-session-id"),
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
  useRouter: vi.fn().mockReturnValue({ replace: mockReplace }),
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

async function renderIn(locale: string) {
  const messages = (await import(`../../../messages/${locale}.json`)).default;
  render(
    <NextIntlClientProvider locale={locale} messages={messages}>
      <Home />
    </NextIntlClientProvider>,
  );
  return messages;
}

function composer(messages: { Chat: { inputPlaceholder: string } }) {
  return screen.getByPlaceholderText(
    messages.Chat.inputPlaceholder,
  ) as HTMLTextAreaElement;
}

function setUrl(search: string, hash = "") {
  window.history.replaceState(null, "", `/en${search}${hash}`);
}

beforeEach(async () => {
  window.localStorage.clear();
  sessionStorage.clear();
  vi.mocked(streamMessage).mockClear();
  __resetDbCache();
  await clearAll();
});

afterEach(() => {
  setUrl("");
});

describe("ChatIsland ?prompt= prefill (BITB-301)", () => {
  it("fills the composer, does not send, and strips the param", async () => {
    setUrl("?prompt=I%20want%20to%20talk%20about%20anxiety");
    const messages = await renderIn("en");

    await waitFor(() =>
      expect(composer(messages).value).toBe("I want to talk about anxiety"),
    );
    expect(streamMessage).not.toHaveBeenCalled();
    expect(window.location.search).toBe("");
  });

  it("keeps other params and the hash when stripping", async () => {
    setUrl("?utm=abc&prompt=hello&x=1", "#top");
    const messages = await renderIn("en");

    await waitFor(() => expect(composer(messages).value).toBe("hello"));
    expect(window.location.search).toBe("?utm=abc&x=1");
    expect(window.location.hash).toBe("#top");
  });

  it("ignores a prompt over the 500-character limit but still strips it", async () => {
    setUrl(`?prompt=${"a".repeat(501)}&keep=1`);
    const messages = await renderIn("en");

    await waitFor(() => expect(window.location.search).toBe("?keep=1"));
    expect(composer(messages).value).toBe("");
    expect(streamMessage).not.toHaveBeenCalled();
  });

  it("accepts a prompt of exactly 500 characters", async () => {
    setUrl(`?prompt=${"a".repeat(500)}`);
    const messages = await renderIn("en");

    await waitFor(() => expect(composer(messages).value).toHaveLength(500));
  });

  it("leaves the composer empty and the URL alone when there is no prompt", async () => {
    setUrl("?utm=abc");
    const messages = await renderIn("en");

    expect(composer(messages).value).toBe("");
    expect(window.location.search).toBe("?utm=abc");
  });

  it("strips an empty prompt param without filling anything", async () => {
    setUrl("?prompt=");
    const messages = await renderIn("en");

    await waitFor(() => expect(window.location.search).toBe(""));
    expect(composer(messages).value).toBe("");
  });

  it.each([
    ["ar", "أريد أن أتحدث عن موضوع «القلق» وعمّا يقوله الكتاب المقدس عنه."],
    ["zh", "我想聊聊“焦虑”这个话题，以及圣经对此是怎么说的。"],
  ])(
    "prefills a %s prompt (non-Latin text survives encoding)",
    async (locale, text) => {
      setUrl(`?prompt=${encodeURIComponent(text)}`);
      const messages = await renderIn(locale);

      await waitFor(() => expect(composer(messages).value).toBe(text));
      expect(streamMessage).not.toHaveBeenCalled();
      expect(window.location.search).toBe("");
    },
  );
});
