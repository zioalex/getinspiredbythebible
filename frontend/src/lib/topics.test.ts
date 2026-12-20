import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import localeTranslations from "@/generated/localeTranslations.json";
import topicsData from "../../content/topics.json";
import {
  TOPIC_SLUGS,
  fetchTopicVerses,
  getTopic,
  isTopicSlug,
  refKey,
  resolveRef,
  translationForLocale,
} from "./topics";
import {
  codeFromUrl,
  installChapterFetchMock,
  verseText,
} from "@/test/topicsFetchMock";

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

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("topic data", () => {
  it("has the 12 seeded topics with 10-15 references each", () => {
    expect([...TOPIC_SLUGS].sort()).toEqual(
      "anger anxiety fear forgiveness grief guidance hope loneliness love patience peace trust".split(
        " ",
      ),
    );
    for (const slug of TOPIC_SLUGS) {
      const refs = getTopic(slug)!;
      expect(refs.length, slug).toBeGreaterThanOrEqual(10);
      expect(refs.length, slug).toBeLessThanOrEqual(15);
      for (const r of refs) {
        expect(r.verseEnd).toBeGreaterThanOrEqual(r.verseStart);
        expect(r.book).not.toMatch(/\d{2}/);
      }
    }
  });

  it("rejects unknown and prototype-ish slugs", () => {
    expect(getTopic("nope")).toBeUndefined();
    expect(isTopicSlug("constructor")).toBe(false);
    expect(isTopicSlug("__proto__")).toBe(false);
  });

  it("maps every locale to the generated default translation", () => {
    for (const locale of LOCALES) {
      expect(translationForLocale(locale)).toEqual(
        (localeTranslations as Record<string, unknown>)[locale],
      );
    }
    expect(translationForLocale("it").code).toBe("ita1927");
    expect(() => translationForLocale("xx")).toThrow();
  });
});

describe("refKey / resolveRef overrides", () => {
  const psalm = { book: "Psalms", chapter: 23, verseStart: 1, verseEnd: 1 };
  const range = { book: "Philippians", chapter: 4, verseStart: 6, verseEnd: 7 };

  it("builds canonical keys", () => {
    expect(refKey(psalm)).toBe("Psalms 23:1");
    expect(refKey(range)).toBe("Philippians 4:6-7");
  });

  it("returns the ref unchanged when there is no override", () => {
    expect(resolveRef(psalm, "web")).toBe(psalm);
  });

  it("applies a per-translation override only for that code", () => {
    const data = topicsData as {
      overrides: Record<string, Record<string, unknown>>;
    };
    data.overrides.synodal = {
      "Psalms 23:1": {
        book: "Psalms",
        chapter: 22,
        verseStart: 1,
        verseEnd: 1,
      },
    };
    try {
      expect(resolveRef(psalm, "synodal")).toEqual({
        book: "Psalms",
        chapter: 22,
        verseStart: 1,
        verseEnd: 1,
      });
      expect(resolveRef(psalm, "web")).toBe(psalm);
    } finally {
      delete data.overrides.synodal;
    }
  });
});

describe("fetchTopicVerses", () => {
  beforeEach(() => {
    vi.stubGlobal("fetch", undefined);
  });

  it("fetches each distinct (book, chapter) once, in the locale's translation", async () => {
    const { calls } = installChapterFetchMock();
    const result = await fetchTopicVerses("anxiety", "it");

    const refs = getTopic("anxiety")!;
    const distinct = new Set(refs.map((r) => `${r.book}|${r.chapter}`));
    expect(calls).toHaveLength(distinct.size);
    expect(new Set(calls).size).toBe(calls.length);
    expect(calls.every((u) => codeFromUrl(u) === "ita1927")).toBe(true);
    expect(result.translation).toEqual({
      code: "ita1927",
      name: "Riveduta 1927",
    });
    expect(result.verses).toHaveLength(refs.length);
  });

  it("dedupes chapters shared between references (Ephesians 4 twice in anger)", async () => {
    const { calls } = installChapterFetchMock();
    await fetchTopicVerses("anger", "en");
    const refs = getTopic("anger")!;
    const distinct = new Set(refs.map((r) => `${r.book}|${r.chapter}`)).size;
    expect(distinct).toBeLessThan(refs.length);
    expect(calls).toHaveLength(distinct);
    expect(calls.filter((u) => u.includes("/Ephesians/4?"))).toHaveLength(1);
  });

  it("uses the API's localized book name and joins a verse range", async () => {
    installChapterFetchMock({ localizedBook: (_c, b) => `Loc${b}` });
    const { verses } = await fetchTopicVerses("anxiety", "de");
    const first = verses[0]; // Philippians 4:6-7
    expect(first.reference).toBe("LocPhilippians 4:6-7");
    expect(first.text).toBe(
      `${verseText("luther1912", "Philippians", 4, 6)} ${verseText("luther1912", "Philippians", 4, 7)}`,
    );
    expect(verses[1].reference).toBe("Loc1 Peter 5:7");
  });

  it("throws for an unknown slug without fetching", async () => {
    const { mock } = installChapterFetchMock();
    await expect(fetchTopicVerses("nope", "en")).rejects.toThrow(
      /Unknown topic/,
    );
    expect(mock).not.toHaveBeenCalled();
  });

  it("throws on a non-ok response", async () => {
    installChapterFetchMock({ status: 500 });
    await expect(fetchTopicVerses("grief", "en")).rejects.toThrow(/500/);
  });

  it("throws when the API answers with a different translation", async () => {
    installChapterFetchMock({ respondWithTranslation: "kjv" });
    await expect(fetchTopicVerses("grief", "en")).rejects.toThrow(
      /expected "web"/,
    );
  });

  it("throws on a missing verse rather than returning a partial list", async () => {
    installChapterFetchMock({ dropVerse: 4 }); // Matthew 5:4 (grief) is missing
    await expect(fetchTopicVerses("grief", "en")).rejects.toThrow(
      /Missing verse/,
    );
  });
});
