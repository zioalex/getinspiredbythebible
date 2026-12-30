/**
 * BITB-524 — a reference glued to punctuation is found (parity with the backend).
 *
 * The marks come from tests/fixtures/verse_grammar.json (reference_opening_punctuation).
 */
import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import { extractVerseReferences } from "./verseExtraction";
import { linkifyVerses } from "./linkifyVerses";

const __dirname = dirname(fileURLToPath(import.meta.url));
const { reference_opening_punctuation: MARKS } = JSON.parse(
  readFileSync(
    resolve(__dirname, "../../../tests/fixtures/verse_grammar.json"),
    "utf-8",
  ),
) as { reference_opening_punctuation: string[] };

const JOHN: [string, string][] = [
  ["en", "John 3:16"],
  ["it", "Giovanni 3:16"],
  ["de", "Johannes 3,16"],
  ["es", "Juan 3:16"],
  ["fr", "Jean 3:16"],
  ["pt", "João 3:16"],
  ["ar", "يوحنا 3:16"],
  ["ru", "Иоанна 3:16"],
  ["zh", "约翰福音3：16"],
  ["hi", "यूहन्ना 3:16"],
  ["ko", "요한복음 3:16"],
];

describe("verse reference after punctuation (BITB-524)", () => {
  it.each(JOHN)("%s: every mark", (_lang, ref) => {
    expect(MARKS.length).toBeGreaterThan(0);
    for (const mark of MARKS) {
      const text = `abc${mark}${ref}`;
      expect(Array.from(extractVerseReferences(text)), text).toEqual([
        "john 3:16",
      ]);
      expect(linkifyVerses(text), text).toContain(
        `abc${mark}[${ref}](verse://`,
      );
    }
  });
});
