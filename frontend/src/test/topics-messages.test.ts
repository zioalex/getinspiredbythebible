import { describe, expect, it } from "vitest";
import IntlMessageFormat from "intl-messageformat";
import topicsData from "../../content/topics.json";
import enMessages from "../../messages/en.json";
import itMessages from "../../messages/it.json";
import deMessages from "../../messages/de.json";
import esMessages from "../../messages/es.json";
import frMessages from "../../messages/fr.json";
import ptMessages from "../../messages/pt.json";
import arMessages from "../../messages/ar.json";
import ruMessages from "../../messages/ru.json";
import zhMessages from "../../messages/zh.json";
import hiMessages from "../../messages/hi.json";
import koMessages from "../../messages/ko.json";

// BITB-301: the Topics namespace exists, in full, in all 11 locales.
const catalogs: Record<string, typeof enMessages> = {
  en: enMessages,
  it: itMessages,
  de: deMessages,
  es: esMessages,
  fr: frMessages,
  pt: ptMessages,
  ar: arMessages,
  ru: ruMessages,
  zh: zhMessages,
  hi: hiMessages,
  ko: koMessages,
};

const slugs = Object.keys(topicsData.topics);
const len = (s: string) => [...s].length; // code points, not UTF-16 units

describe.each(Object.keys(catalogs))("Topics messages [%s]", (locale) => {
  const t = catalogs[locale].Topics;

  it("has a message entry for exactly the slugs in topics.json", () => {
    expect(Object.keys(t.topics).sort()).toEqual([...slugs].sort());
  });

  it("gives every topic name, h1, metaDescription and intro", () => {
    for (const slug of slugs) {
      const topic = (t.topics as Record<string, Record<string, string>>)[slug];
      for (const key of ["name", "h1", "metaDescription", "intro"]) {
        expect(topic[key]?.trim(), `${locale}.${slug}.${key}`).toBeTruthy();
      }
    }
  });

  it("keeps every metaDescription between 120 and 155 characters", () => {
    for (const slug of slugs) {
      const d = (t.topics as Record<string, { metaDescription: string }>)[slug]
        .metaDescription;
      expect(len(d), `${locale}.${slug} (${len(d)})`).toBeGreaterThanOrEqual(
        120,
      );
      expect(len(d), `${locale}.${slug} (${len(d)})`).toBeLessThanOrEqual(155);
    }
    expect(len(t.index.metaDescription)).toBeGreaterThanOrEqual(120);
    expect(len(t.index.metaDescription)).toBeLessThanOrEqual(155);
  });

  it("writes a short intro (2-3 sentences, not a wall of text)", () => {
    for (const slug of slugs) {
      const intro = (t.topics as Record<string, { intro: string }>)[slug].intro;
      const sentences = intro.split(/[.!?。！？।؟]+\s*/).filter(Boolean);
      expect(sentences.length, `${locale}.${slug}`).toBeGreaterThanOrEqual(2);
      expect(sentences.length, `${locale}.${slug}`).toBeLessThanOrEqual(3);
    }
  });

  it("has unique h1s and metaDescriptions across topics", () => {
    const topics = Object.values(t.topics) as Array<{
      h1: string;
      metaDescription: string;
    }>;
    expect(new Set(topics.map((x) => x.h1)).size).toBe(slugs.length);
    expect(new Set(topics.map((x) => x.metaDescription)).size).toBe(
      slugs.length,
    );
  });

  it("has the shared page strings, the index copy and the entry-point labels", () => {
    for (const key of [
      "talkAboutThis",
      "talkPrompt",
      "otherTopics",
      "translationLabel",
      "breadcrumbHome",
      "breadcrumbTopics",
    ] as const) {
      expect(t[key]?.trim(), key).toBeTruthy();
    }
    for (const key of [
      "metaTitle",
      "h1",
      "metaDescription",
      "intro",
    ] as const) {
      expect(t.index[key]?.trim(), `index.${key}`).toBeTruthy();
    }
    expect(catalogs[locale].Footer.topics.trim()).toBeTruthy();
    expect(catalogs[locale].About.topicsLink.trim()).toBeTruthy();
  });

  it("formats talkPrompt and translationLabel as ICU with their placeholders", () => {
    const prompt = new IntlMessageFormat(t.talkPrompt, locale).format({
      topic: "TOPIC_NAME",
    }) as string;
    expect(prompt).toContain("TOPIC_NAME");
    expect(prompt).not.toContain("{");
    expect(len(prompt)).toBeLessThanOrEqual(500);

    const label = new IntlMessageFormat(t.translationLabel, locale).format({
      name: "TRANSLATION_NAME",
    }) as string;
    expect(label).toContain("TRANSLATION_NAME");
    expect(label).not.toContain("{");
  });
});

describe("topics.json shape", () => {
  it("has 12 topics with 10-15 references each and an overrides map", () => {
    expect(slugs).toHaveLength(12);
    for (const slug of slugs) {
      const refs = (topicsData.topics as Record<string, unknown[]>)[slug];
      expect(refs.length, slug).toBeGreaterThanOrEqual(10);
      expect(refs.length, slug).toBeLessThanOrEqual(15);
    }
    expect(typeof topicsData.overrides).toBe("object");
  });
});
