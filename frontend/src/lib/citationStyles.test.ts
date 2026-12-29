/**
 * BITB-509: `5장 3절` / `5章3节` and variant book names. Recognition parity with the backend and
 * Android is covered by tests/fixtures/verse_reference_corpus.json; this file covers negatives
 * and what linkifying and speech do with the matched text.
 */
import { describe, expect, it } from "vitest";
import { extractVerseReferences, isVerseReferenced } from "./verseExtraction";
import { linkifyVerses, parseVerseHref } from "./linkifyVerses";
import { normalizeForSpeech } from "./speakableText";

describe("chapter/verse marker citations (BITB-509)", () => {
  it.each([
    "로마서 5장 3가지 이유",
    "로마서 5장 3번",
    "로마서 5장 3 절대",
    "로마서 5장에는 3절이 있습니다",
    "罗马书 5章3个要点",
    "罗马书第5章有3节",
  ])("does not treat %s as a citation", (text) => {
    expect(extractVerseReferences(text).size).toBe(0);
  });

  it.each([
    ["로마서 5장 3-5절", "로마서", 5, 3],
    ["로마서 8:28절", "로마서", 8, 28],
    ["罗马书 5章3节", "罗马书", 5, 3],
    ["2코린토서 7장 4절", "2코린토서", 7, 4],
    ["प्सल्म 31:7", "प्सल्म", 31, 7],
  ])("links the whole of %s", (text, book, chapter, verse) => {
    const out = linkifyVerses(`(${text})`);
    const link = out.match(/^\(\[(.+)\]\((verse:\/\/[^)]+)\)\)$/);
    expect(link?.[1]).toBe(text);
    expect(parseVerseHref(link?.[2])).toEqual({ book, chapter, verse });
  });

  it.each([
    "나아가 5장 3절을 보면",
    "더 나아가 12장 2절에서",
    "찾아가 3장 16절",
    "의미가 5장 3절",
    "필요나 2장 3절",
  ])("does not link part of a word in %s", (text) => {
    expect(linkifyVerses(text)).toBe(text);
  });

  it.each(["## 로마서 5장\n\n3절:", "로마서 5장 3\n- 5절"])(
    "does not link across lines in %j",
    (text) => {
      expect(linkifyVerses(text)).toBe(text);
    },
  );

  it.each(["### 요한복음 3:16\n\n- 17절은", "John 3:16 ~ 5 minutes"])(
    "ends the link at the verse in %j",
    (text) => {
      expect(linkifyVerses(text)).toMatch(/3:16\]\(verse:\/\/[^)]+\/3\/16\)/);
      expect([...extractVerseReferences(text)]).toEqual(["john 3:16"]);
    },
  );

  it("counts every verse of a marker range as referenced", () => {
    const refs = extractVerseReferences("로마서 5장 3-5절");
    expect(
      isVerseReferenced({ book: "Romans", chapter: 5, verse: 4 }, refs),
    ).toBe(true);
  });

  it("speaks a marker citation without repeating the marker", () => {
    expect(normalizeForSpeech("로마서 5장 3절", "ko")).toBe("로마서 5장 3절");
  });
});
