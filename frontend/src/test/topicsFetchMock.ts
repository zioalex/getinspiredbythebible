import { vi } from "vitest";
import localeTranslations from "@/generated/localeTranslations.json";

/**
 * Fake of the backend's GET /api/v1/scripture/chapter/{book}/{chapter}
 * ?translation=<code> endpoint (BITB-301 tests). Every verse's text embeds the
 * translation code so a test can prove which translation a page rendered.
 */
export const TEST_API_NAMES: Record<string, string> = Object.fromEntries(
  Object.values(
    localeTranslations as Record<string, { code: string; name: string }>,
  ).map((t) => [t.code, t.name]),
);

export function verseText(
  code: string,
  book: string,
  chapter: number,
  verse: number,
) {
  return `[${code}] ${book} ${chapter}:${verse} text`;
}

export interface MockOptions {
  /** Return this HTTP status for every call. */
  status?: number;
  /** Respond with this translation code instead of the requested one. */
  respondWithTranslation?: string;
  /** Drop this verse number from every chapter. */
  dropVerse?: number;
  /** Localized book name per code (defaults to `<code>-<Book>`). */
  localizedBook?: (code: string, book: string) => string;
}

export function installChapterFetchMock(options: MockOptions = {}) {
  const calls: string[] = [];
  const mock = vi.fn(async (input: string | URL | Request) => {
    const url = String(input);
    calls.push(url);
    if (options.status && options.status !== 200) {
      return new Response("boom", { status: options.status });
    }
    const match = url.match(
      /\/api\/v1\/scripture\/chapter\/([^/]+)\/(\d+)\?translation=([^&]+)/,
    );
    if (!match) return new Response("not found", { status: 404 });
    const book = decodeURIComponent(match[1]);
    const chapter = Number(match[2]);
    const code = decodeURIComponent(match[3]);
    const responseCode = options.respondWithTranslation ?? code;
    const localized = options.localizedBook?.(code, book) ?? `${code}-${book}`;
    const verses = [];
    for (let v = 1; v <= 60; v++) {
      if (v === options.dropVerse) continue;
      verses.push({
        reference: `${localized} ${chapter}:${v}`,
        text: verseText(code, book, chapter, v),
        book,
        localized_book: localized,
        chapter,
        verse: v,
        translation: responseCode,
      });
    }
    return Response.json({
      book,
      localized_book: localized,
      chapter,
      verses,
      translation: responseCode,
      translation_name: TEST_API_NAMES[responseCode] ?? responseCode,
    });
  });
  vi.stubGlobal("fetch", mock);
  return { mock, calls };
}

export function codeFromUrl(url: string): string {
  return decodeURIComponent(url.match(/translation=([^&]+)/)![1]);
}
