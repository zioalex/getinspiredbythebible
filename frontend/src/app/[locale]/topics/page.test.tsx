import { render } from "@testing-library/react";
import { beforeAll, describe, expect, it, vi } from "vitest";
import {
  catalogs,
  fakeGetTranslations,
  loadCatalogs,
  readJsonLd,
} from "@/test/topicsPageHarness";
import { TOPIC_SLUGS } from "@/lib/topics";

vi.mock("next-intl/server", () => ({
  setRequestLocale: vi.fn(),
  getTranslations: (args: { locale: string; namespace: string }) =>
    fakeGetTranslations(args),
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

import TopicsIndexPage, {
  generateMetadata,
  generateStaticParams,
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

type Topics = {
  index: {
    h1: string;
    intro: string;
    metaTitle: string;
    metaDescription: string;
  };
  topics: Record<string, { name: string }>;
};

beforeAll(loadCatalogs);

describe.each(LOCALES)("topics index [%s]", (locale) => {
  it("renders one h1, the intro and a link to each of the 12 topics", async () => {
    const jsx = await TopicsIndexPage({ params: Promise.resolve({ locale }) });
    const { container } = render(jsx);
    const t = (catalogs[locale] as unknown as { Topics: Topics }).Topics;

    const h1s = container.querySelectorAll("h1");
    expect(h1s).toHaveLength(1);
    expect(h1s[0].textContent).toBe(t.index.h1);
    expect(container.textContent).toContain(t.index.intro);

    const links = Array.from(container.querySelectorAll("ul a"));
    expect(links.map((a) => a.getAttribute("href"))).toEqual(
      TOPIC_SLUGS.map((s) => `/topics/${s}`),
    );
    expect(links.map((a) => a.textContent)).toEqual(
      TOPIC_SLUGS.map((s) => t.topics[s].name),
    );
  });

  it("emits BreadcrumbList JSON-LD and fetches no scripture", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const jsx = await TopicsIndexPage({ params: Promise.resolve({ locale }) });
    const { container } = render(jsx);
    vi.unstubAllGlobals();

    const [ld] = readJsonLd(container);
    const types = (ld["@graph"] as Array<{ "@type": string }>).map(
      (n) => n["@type"],
    );
    expect(types).toEqual(["BreadcrumbList"]);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("has canonical /topics and 12 hreflang alternates", async () => {
    const meta = await generateMetadata({
      params: Promise.resolve({ locale }),
    });
    const t = (catalogs[locale] as unknown as { Topics: Topics }).Topics;
    expect(meta.title).toBe(t.index.metaTitle);
    expect(meta.description).toBe(t.index.metaDescription);
    expect(meta.alternates!.canonical).toBe(`/${locale}/topics`);
    expect(Object.keys(meta.alternates!.languages as object)).toHaveLength(12);
  });
});

describe("static params", () => {
  it("pre-renders the index for every locale", () => {
    expect(
      generateStaticParams()
        .map((p) => p.locale)
        .sort(),
    ).toEqual([...LOCALES].sort());
  });
});
