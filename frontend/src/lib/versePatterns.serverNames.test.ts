/**
 * BITB-544: verse detection after the server's multi-word book names load.
 *
 * /api/v1/scripture/book-names leaves digit-leading names out of
 * `multi_word_names`, so the server list must add to the local list, never
 * replace it.
 */
import { describe, it, expect, beforeAll, afterEach } from "vitest";
import {
  createVersePattern,
  getMultiWordAlternation,
  updateMultiWordNames,
} from "./versePatterns";
import {
  extractVerseReferences,
  LOCALIZED_BOOK_TO_ENGLISH,
} from "./verseExtraction";
import { linkifyVerses } from "./linkifyVerses";

// Shaped like the API response: multi-word, not digit-leading. "песни песней" is
// left out to stand for a name that only the bundled map knows.
const SERVER_NAMES = Object.keys(LOCALIZED_BOOK_TO_ENGLISH)
  .filter((k) => k.includes(" ") && !/^\d/.test(k) && k !== "песни песней")
  .sort((a, b) => b.length - a.length);

beforeAll(() => {
  updateMultiWordNames(SERVER_NAMES);
});

afterEach(() => {
  updateMultiWordNames(SERVER_NAMES);
});

/** [language, numbered book as written, English canonical name] */
const NUMBERED: [string, string, string][] = [
  ["en", "1 John", "1 john"],
  ["it", "1 Samuele", "1 samuel"],
  ["de", "1. Korinther", "1 corinthians"],
  ["es", "1 Reyes", "1 kings"],
  ["fr", "1 Rois", "1 kings"],
  ["pt", "1 Reis", "1 kings"],
  ["ar", "1 صموئيل", "1 samuel"],
  ["ru", "1 царств", "1 samuel"],
  ["zh", "撒母耳记上", "1 samuel"],
  ["hi", "1 शमूएल", "1 samuel"],
  ["ko", "1코린토서", "1 corinthians"],
];

describe("numbered books after server names load", () => {
  it.each(NUMBERED)("%s: %s", (_lang, book, english) => {
    const cases: [string, string, string][] = [
      [`${book} 3:4`, `${book} 3:4`, `${english} 3:4`],
      [`(${book} 3:4)`, `${book} 3:4`, `${english} 3:4`],
      [`（${book} 3:4）`, `${book} 3:4`, `${english} 3:4`],
      [`${book} 3:4-6`, `${book} 3:4-6`, `${english} 3:4-6`],
    ];
    for (const [text, display, reference] of cases) {
      expect([...extractVerseReferences(text)], text).toEqual([reference]);
      expect(linkifyVerses(text), text).toContain(
        `[${display}](verse://${encodeURIComponent(book)}/3/4)`,
      );
    }
  });

  it("de: comma separator", () => {
    expect([...extractVerseReferences("1. Korinther 13,4")]).toEqual([
      "1 corinthians 13:4",
    ]);
  });

  it.each([
    ["1 शमूएल 3:4", "1 samuel 3:4"],
    ["1 कुरिन्थियों 13:4", "1 corinthians 13:4"],
  ])("story example %s", (text, reference) => {
    expect([...extractVerseReferences(text)]).toEqual([reference]);
  });

  it("resolves every multi-word or digit-leading bundled name", () => {
    const failures = Object.entries(LOCALIZED_BOOK_TO_ENGLISH)
      .filter(([key]) => key.includes(" ") || /^\d/.test(key))
      .filter(
        ([key, english]) =>
          !extractVerseReferences(`${key} 3:4`).has(`${english} 3:4`),
      )
      .map(([key]) => key);
    expect(failures).toEqual([]);
  });

  it("keeps a local name the server list lacks", () => {
    expect([...extractVerseReferences("песни песней 2:1")]).toEqual([
      "song of solomon 2:1",
    ]);
  });
});

describe("merging the server list", () => {
  it("keeps local names when the server list is empty", () => {
    updateMultiWordNames([]);
    expect([...extractVerseReferences("예레미야 애가 3:3")]).toEqual([
      "lamentations 3:3",
    ]);
    // "애가" alone is also Lamentations, so check the whole name is linked.
    expect(linkifyVerses("예레미야 애가 3:3")).toContain(
      "[예레미야 애가 3:3](",
    );
    expect([...extractVerseReferences("1 शमूएल 3:4")]).toEqual(["1 samuel 3:4"]);
  });

  it("adds server-only names and stays longest-first without duplicates", () => {
    updateMultiWordNames([...SERVER_NAMES, "Imaginary Letter To Nobody"]);

    expect(
      "imaginary letter to nobody 1:2".match(createVersePattern())?.[1],
    ).toBe("imaginary letter to nobody");

    const names = getMultiWordAlternation()
      .split("|")
      .map((s) => s.replace(/\\s\+/g, " ").replace(/\\(.)/g, "$1"));
    expect(names).toContain("imaginary letter to nobody");
    expect(names).toContain("1 शमूएल");
    expect(new Set(names).size).toBe(names.length);
    const lengths = names.map((n) => n.length);
    expect(lengths).toEqual([...lengths].sort((a, b) => b - a));
  });
});
