import { render } from "@testing-library/react";
import {
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";
import localeTranslations from "@/generated/localeTranslations.json";
import {
  catalogs,
  fakeGetTranslations,
  loadCatalogs,
  notFoundMock,
  readJsonLd,
} from "@/test/topicsPageHarness";
import {
  codeFromUrl,
  installChapterFetchMock,
  verseText,
} from "@/test/topicsFetchMock";
import { TOPIC_REVALIDATE_SECONDS, getTopic } from "@/lib/topics";
import { SITE_URL } from "@/lib/seo";

vi.mock("next-intl/server", () => ({
  setRequestLocale: vi.fn(),
  getTranslations: (args: { locale: string; namespace: string }) =>
    fakeGetTranslations(args),
}));
vi.mock("next/navigation", () => ({
  notFound: () => notFoundMock(),
}));
vi.mock("@/i18n/navigation", () => ({
  Link: ({
    children,
    href,
    ...props
  }: React.PropsWithChildren<{ href: string }>) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

import TopicPage, {
  dynamicParams,
  generateMetadata,
  generateStaticParams,
  revalidate,
} from "./page";

const LOCALES = [
  "en",
  "it",
  "de",
  "es",
  "fr",
  "pt",
  "ar",
  "ru",
  "zh",
  "hi",
  "ko",
];
const TRANSLATIONS = localeTranslations as Record<
  string,
  { code: string; name: string }
>;

type Msgs = {
  Topics: {
    breadcrumbHome: string;
    breadcrumbTopics: string;
    topics: Record<string, { h1: string; intro: string; name: string }>;
  };
};

function render_(locale: string, slug: string) {
  return TopicPage({ params: Promise.resolve({ locale, slug }) }).then((jsx) =>
    render(jsx),
  );
}

beforeAll(loadCatalogs);
beforeEach(() => {
  notFoundMock.mockClear();
});
afterEach(() => vi.unstubAllGlobals());

describe.each(LOCALES)("topic page [%s]", (locale) => {
  describe.each(["anxiety", "grief"])("%s", (slug) => {
    it("renders one h1, the intro, >=10 verses and fetches only the locale's translation", async () => {
      const { calls } = installChapterFetchMock();
      const { container } = await render_(locale, slug);
      const msgs = (catalogs[locale] as unknown as Msgs).Topics.topics[slug];
      const code = TRANSLATIONS[locale].code;

      const h1s = container.querySelectorAll("h1");
      expect(h1s).toHaveLength(1);
      expect(h1s[0].textContent).toBe(msgs.h1);
      expect(container.textContent).toContain(msgs.intro);

      const quotes = container.querySelectorAll("blockquote");
      expect(quotes.length).toBeGreaterThanOrEqual(10);
      for (const q of quotes) {
        expect(q.querySelector("cite")?.textContent?.length).toBeGreaterThan(0);
        expect(q.textContent).toContain(`[${code}]`);
      }

      expect(calls.length).toBeGreaterThan(0);
      for (const url of calls) expect(codeFromUrl(url)).toBe(code);
      expect(container.textContent).toContain(TRANSLATIONS[locale].name);
    });

    it("emits BreadcrumbList + ItemList JSON-LD (one item per verse) and no FAQPage", async () => {
      installChapterFetchMock();
      const { container } = await render_(locale, slug);
      const [ld] = readJsonLd(container);
      const graph = ld["@graph"] as Array<Record<string, unknown>>;
      const types = graph.map((n) => n["@type"]);

      expect(types).toContain("BreadcrumbList");
      expect(types).toContain("ItemList");
      expect(JSON.stringify(ld)).not.toContain("FAQPage");

      const list = graph.find((n) => n["@type"] === "ItemList") as {
        numberOfItems: number;
        itemListElement: Array<{ name: string; position: number }>;
      };
      const quotes = container.querySelectorAll("blockquote");
      expect(list.numberOfItems).toBe(quotes.length);
      expect(list.itemListElement).toHaveLength(quotes.length);
      expect(list.itemListElement[0].position).toBe(1);
      const cites = Array.from(container.querySelectorAll("cite")).map(
        (c) => c.textContent,
      );
      expect(list.itemListElement.map((i) => i.name)).toEqual(cites);

      const crumbs = (
        graph.find((n) => n["@type"] === "BreadcrumbList") as {
          itemListElement: Array<{ item: string }>;
        }
      ).itemListElement;
      expect(crumbs.map((c) => c.item)).toEqual([
        `${SITE_URL}/${locale}`,
        `${SITE_URL}/${locale}/topics`,
        `${SITE_URL}/${locale}/topics/${slug}`,
      ]);
    });

    it("links 'Talk about this' to the chat with a prefilled prompt (not sent) and the other 11 topics", async () => {
      installChapterFetchMock();
      const { container } = await render_(locale, slug);
      const msgs = catalogs[locale] as unknown as Msgs;

      const talk = Array.from(container.querySelectorAll("a")).find((a) =>
        a.getAttribute("href")?.startsWith("/?prompt="),
      )!;
      expect(talk).toBeDefined();
      const prompt = decodeURIComponent(
        talk.getAttribute("href")!.slice("/?prompt=".length),
      );
      expect(prompt).toContain(msgs.Topics.topics[slug].name);
      expect(prompt.length).toBeLessThanOrEqual(500);
      expect(talk.tagName).toBe("A"); // a link, not a form post: nothing is sent

      const others = Array.from(container.querySelectorAll("nav a")).map((a) =>
        a.getAttribute("href"),
      );
      expect(others).toHaveLength(11);
      expect(others).not.toContain(`/topics/${slug}`);
    });

    it("uses logical (RTL-safe) Tailwind classes only", async () => {
      installChapterFetchMock();
      const { container } = await render_(locale, slug);
      const classes = Array.from(container.querySelectorAll("[class]"))
        .map((el) => el.getAttribute("class"))
        .join(" ");
      expect(classes).not.toMatch(/(^|\s)(pl|pr|ml|mr)-\d/);
      expect(classes).not.toMatch(/(^|\s)(left|right)-\d/);
      expect(classes).not.toMatch(
        /(^|\s)(text-left|text-right|border-l|border-r)(\s|$)/,
      );
    });
  });
});

describe("version faithfulness", () => {
  it("renders each locale's own translation text for the same reference", async () => {
    const texts: Record<string, string> = {};
    for (const [locale, code] of [
      ["en", "web"],
      ["it", "ita1927"],
      ["de", "luther1912"],
    ] as const) {
      installChapterFetchMock();
      const { container } = await render_(locale, "anxiety");
      const first = container.querySelector("blockquote")!;
      expect(first.textContent).toContain(verseText(code, "Philippians", 4, 6));
      texts[locale] = first.textContent!;
      vi.unstubAllGlobals();
    }
    expect(new Set(Object.values(texts)).size).toBe(3);
    expect(texts.en).toContain("[web]");
    expect(texts.it).toContain("[ita1927]");
    expect(texts.de).toContain("[luther1912]");
  });

  it("derives the code from the generated locale map, not a constant", async () => {
    const code = TRANSLATIONS.ko.code;
    const { calls } = installChapterFetchMock();
    await render_("ko", "hope");
    expect(calls.every((u) => codeFromUrl(u) === code)).toBe(true);
  });
});

describe("failure handling", () => {
  it("unknown slug -> notFound() before any fetch", async () => {
    const { mock } = installChapterFetchMock();
    await expect(render_("en", "not-a-topic")).rejects.toThrow(
      "NEXT_NOT_FOUND",
    );
    expect(notFoundMock).toHaveBeenCalled();
    expect(mock).not.toHaveBeenCalled();
  });

  it("unknown slug -> notFound() from generateMetadata too", async () => {
    await expect(
      generateMetadata({
        params: Promise.resolve({ locale: "en", slug: "nope" }),
      }),
    ).rejects.toThrow("NEXT_NOT_FOUND");
  });

  it("API 500 rejects (ISR keeps the last good page) instead of rendering an empty list", async () => {
    installChapterFetchMock({ status: 500 });
    await expect(render_("en", "anxiety")).rejects.toThrow(/500/);
  });

  it("a mismatched translation in the response rejects", async () => {
    installChapterFetchMock({ respondWithTranslation: "kjv" });
    await expect(render_("en", "anxiety")).rejects.toThrow(/expected "web"/);
  });

  it("a missing verse rejects rather than rendering a partial list", async () => {
    installChapterFetchMock({ dropVerse: 6 }); // Philippians 4:6 (anxiety)
    await expect(render_("en", "anxiety")).rejects.toThrow(/Missing verse/);
  });
});

describe("generateMetadata", () => {
  it.each(LOCALES)(
    "sets title, description, canonical and 12 alternates [%s]",
    async (locale) => {
      const meta = await generateMetadata({
        params: Promise.resolve({ locale, slug: "anxiety" }),
      });
      const msgs = (catalogs[locale] as unknown as Msgs).Topics.topics;
      const topics = catalogs[locale].Topics as {
        topics: Record<string, { metaDescription: string; h1: string }>;
      };
      expect(meta.title).toBe(topics.topics.anxiety.h1);
      expect(meta.description).toBe(topics.topics.anxiety.metaDescription);
      expect(msgs.anxiety).toBeDefined();
      expect(meta.alternates!.canonical).toBe(`/${locale}/topics/anxiety`);
      const languages = meta.alternates!.languages as Record<string, string>;
      expect(Object.keys(languages)).toHaveLength(12); // 11 locales + x-default
      expect(languages["x-default"]).toBe("/en/topics/anxiety");
      for (const l of LOCALES)
        expect(languages[l]).toBe(`/${l}/topics/anxiety`);
    },
  );
});

describe("rendering mode", () => {
  it("is on-demand ISR: nothing pre-rendered at build, dynamic params, 1-day revalidate", () => {
    expect(generateStaticParams()).toEqual([]);
    expect(dynamicParams).toBe(true);
    expect(revalidate).toBe(86400);
    expect(revalidate).toBe(TOPIC_REVALIDATE_SECONDS);
  });

  it("curates 10-15 references so the page always has enough verses", () => {
    expect(getTopic("anxiety")!.length).toBeGreaterThanOrEqual(10);
  });
});
