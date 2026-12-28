import { describe, it, expect, vi, afterEach } from "vitest";
import sitemap from "./sitemap";
import { routing } from "@/i18n/routing";
import { TOPIC_SLUGS } from "@/lib/topics";
import { SITE_URL } from "@/lib/seo";

// Deterministic generated dates; "/terms" and "/changelog" deliberately absent.
vi.mock("@/generated/lastmod.json", () => ({
  default: {
    "": "2026-10-30T23:22:54+01:00",
    "/about": "2026-10-11T19:41:32+02:00",
    "/privacy": "2026-11-11T20:16:54+01:00",
    "/topics": "2026-12-20T10:00:00+01:00",
  },
}));

afterEach(() => {
  vi.useRealTimers();
});

describe("sitemap", () => {
  it("includes /about once per locale", () => {
    const entries = sitemap();
    const aboutEntries = entries.filter((e) => /\/about$/.test(e.url));

    expect(aboutEntries).toHaveLength(routing.locales.length);
    for (const locale of routing.locales) {
      expect(aboutEntries.some((e) => e.url.endsWith(`/${locale}/about`))).toBe(
        true,
      );
    }
  });

  it("gives /about hreflang alternates for every locale", () => {
    const entries = sitemap();
    const enAbout = entries.find((e) => e.url.endsWith("/en/about"));

    expect(enAbout).toBeDefined();
    const languages = enAbout!.alternates!.languages as Record<string, string>;
    expect(Object.keys(languages)).toHaveLength(routing.locales.length);
  });

  it("uses the generated git date for pages that have one", () => {
    const entries = sitemap();
    const home = entries.find((e) => e.url.endsWith("/en"));
    const privacy = entries.find((e) => e.url.endsWith("/en/privacy"));

    expect(home!.lastModified).toEqual(new Date("2026-10-30T23:22:54+01:00"));
    expect(privacy!.lastModified).toEqual(
      new Date("2026-11-11T20:16:54+01:00"),
    );
    expect(home!.lastModified).not.toEqual(privacy!.lastModified);
  });

  it("omits lastModified for pages without a generated date", () => {
    const entries = sitemap();
    const terms = entries.filter((e) => /\/terms$/.test(e.url));

    expect(terms).toHaveLength(routing.locales.length);
    for (const entry of terms) {
      expect(entry).not.toHaveProperty("lastModified");
    }
  });

  it("never stamps entries with the current time", () => {
    const now = new Date("2030-01-01T00:00:00Z");
    vi.useFakeTimers();
    vi.setSystemTime(now);

    for (const entry of sitemap()) {
      if (entry.lastModified) {
        expect(new Date(entry.lastModified).getTime()).not.toBe(now.getTime());
      }
    }
  });

  it("adds the topics index and 12 topic pages for every locale (143 URLs)", () => {
    const entries = sitemap();
    const topicEntries = entries.filter((e) => /\/topics(\/|$)/.test(e.url));

    expect(TOPIC_SLUGS).toHaveLength(12);
    expect(topicEntries).toHaveLength(13 * routing.locales.length);
    expect(13 * routing.locales.length).toBe(143);
    for (const locale of routing.locales) {
      expect(
        topicEntries.some((e) => e.url.endsWith(`/${locale}/topics`)),
      ).toBe(true);
      for (const slug of TOPIC_SLUGS) {
        expect(
          topicEntries.some((e) => e.url.endsWith(`/${locale}/topics/${slug}`)),
        ).toBe(true);
      }
    }
  });

  it("gives every topic URL 11 hreflang alternates pointing at the same topic", () => {
    const entries = sitemap();
    const grief = entries.find((e) => e.url.endsWith("/de/topics/grief"));

    const languages = grief!.alternates!.languages as Record<string, string>;
    expect(Object.keys(languages).sort()).toEqual([...routing.locales].sort());
    for (const [locale, url] of Object.entries(languages)) {
      expect(url).toBe(`${SITE_URL}/${locale}/topics/grief`);
    }
    for (const entry of entries.filter((e) => /\/topics(\/|$)/.test(e.url))) {
      expect(Object.keys(entry.alternates!.languages!)).toHaveLength(11);
    }
  });

  it("dates topic pages with the shared /topics lastmod", () => {
    const entries = sitemap();
    const index = entries.find((e) => e.url.endsWith("/en/topics"));
    const anxiety = entries.find((e) => e.url.endsWith("/en/topics/anxiety"));

    expect(index!.lastModified).toEqual(new Date("2026-12-20T10:00:00+01:00"));
    expect(anxiety!.lastModified).toEqual(index!.lastModified);
  });
});
