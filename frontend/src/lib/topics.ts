/**
 * Topic landing pages (BITB-301): curated verse lists + server-side scripture
 * fetching in the locale's own default translation.
 *
 * - `content/topics.json` holds the curated references (English canonical book
 *   names) and an optional per-translation `overrides` map for versification
 *   differences (e.g. Psalm numbering in the Synodal text).
 * - `src/generated/localeTranslations.json` is generated from the backend's
 *   `LANGUAGE_TRANSLATIONS` (scripts/generate_locale_translations.py); this
 *   module never hard-codes a translation code.
 */

import topicsData from "../../content/topics.json";
import localeTranslations from "@/generated/localeTranslations.json";

// Same fallback pattern as src/lib/api.ts (server-side usage here).
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** ISR window for scripture fetches (seconds); keep in sync with the page's `revalidate`. */
export const TOPIC_REVALIDATE_SECONDS = 86400;

export interface TopicRef {
  book: string;
  chapter: number;
  verseStart: number;
  verseEnd: number;
}

export interface TopicVerse {
  /** Localized reference, e.g. "Filippesi 4:6-7" (book name comes from the API). */
  reference: string;
  text: string;
}

export interface TopicTranslation {
  code: string;
  name: string;
}

export interface TopicVerses {
  translation: TopicTranslation;
  verses: TopicVerse[];
}

interface TopicsFile {
  topics: Record<string, TopicRef[]>;
  overrides: Record<string, Record<string, TopicRef>>;
}

const DATA = topicsData as TopicsFile;
const LOCALE_TRANSLATIONS = localeTranslations as Record<
  string,
  TopicTranslation
>;

export const TOPIC_SLUGS: readonly string[] = Object.keys(DATA.topics);

export function isTopicSlug(slug: string): boolean {
  return Object.hasOwn(DATA.topics, slug);
}

/** The curated references for a slug, or undefined for an unknown slug. */
export function getTopic(slug: string): TopicRef[] | undefined {
  return isTopicSlug(slug) ? DATA.topics[slug] : undefined;
}

/** The locale's default translation (from the generated backend map). */
export function translationForLocale(locale: string): TopicTranslation {
  const entry = LOCALE_TRANSLATIONS[locale];
  if (!entry) throw new Error(`No default translation for locale "${locale}"`);
  return entry;
}

/** Canonical English key used by `overrides`, e.g. "Psalms 23:1" or "Philippians 4:6-7". */
export function refKey(ref: TopicRef): string {
  const range = ref.verseEnd !== ref.verseStart ? `-${ref.verseEnd}` : "";
  return `${ref.book} ${ref.chapter}:${ref.verseStart}${range}`;
}

/** Apply the per-translation override for `ref`, if one exists. */
export function resolveRef(ref: TopicRef, code: string): TopicRef {
  const override = DATA.overrides[code]?.[refKey(ref)];
  return override ?? ref;
}

/**
 * Strip edition markup some translations carry in their text (BITB-301
 * review): a leading bracketed psalm title (`[To the chief Musician...]`), a
 * leading acrostic heading (`NUN.`), KJV italics markers (`{is}` keeps its
 * word) and KJV margin notes (`{burden: or, gift}` is dropped).
 */
export function cleanVerseText(text: string): string {
  return text
    .replace(/^\s*\[[^\]]*\]\s*/, "")
    .replace(/^\s*\p{Lu}{2,}\.\s+/u, "")
    .replace(/\{[^{}]*:[^{}]*\}/g, "")
    .replace(/\{([^{}]*)\}/g, "$1")
    .replace(/\s+/g, " ")
    .replace(/\s+([,.;:!?])/g, "$1")
    .trim();
}

interface ChapterVerse {
  verse: number;
  text: string;
  localized_book?: string;
  translation?: string;
}

interface ChapterBody {
  translation?: string | null;
  translation_name?: string | null;
  localized_book?: string;
  verses?: ChapterVerse[];
}

async function fetchChapter(
  book: string,
  chapter: number,
  code: string,
): Promise<ChapterBody> {
  const url = `${API_URL}/api/v1/scripture/chapter/${encodeURIComponent(
    book,
  )}/${chapter}?translation=${encodeURIComponent(code)}`;
  const response = await fetch(url, {
    next: { revalidate: TOPIC_REVALIDATE_SECONDS },
  });
  if (!response.ok) {
    throw new Error(
      `Scripture fetch failed (${response.status}) for ${book} ${chapter} [${code}]`,
    );
  }
  const body = (await response.json()) as ChapterBody;
  if (body.translation !== code) {
    throw new Error(
      `Scripture API returned translation "${body.translation}" for ${book} ${chapter}, expected "${code}"`,
    );
  }
  return body;
}

/**
 * Fetch every verse of a topic in the locale's translation. One request per
 * distinct (book, chapter). Throws on any failure, wrong translation or
 * missing verse: a partial list must never be rendered or cached (ISR keeps
 * serving the last good page when the render throws).
 */
export async function fetchTopicVerses(
  slug: string,
  locale: string,
): Promise<TopicVerses> {
  const refs = getTopic(slug);
  if (!refs) throw new Error(`Unknown topic "${slug}"`);
  const { code, name } = translationForLocale(locale);
  const resolved = refs.map((ref) => resolveRef(ref, code));

  const chapterKeys = [
    ...new Set(resolved.map((r) => `${r.book}|${r.chapter}`)),
  ];
  const chapters = new Map<string, ChapterBody>();
  await Promise.all(
    chapterKeys.map(async (key) => {
      const [book, chapter] = key.split("|");
      chapters.set(key, await fetchChapter(book, Number(chapter), code));
    }),
  );

  let translationName = name;
  const verses = resolved.map((ref): TopicVerse => {
    const body = chapters.get(`${ref.book}|${ref.chapter}`)!;
    if (body.translation_name) translationName = body.translation_name;
    const byNumber = new Map(
      (body.verses ?? []).map((v) => [v.verse, v] as const),
    );
    const parts: string[] = [];
    let localizedBook = body.localized_book ?? ref.book;
    for (let n = ref.verseStart; n <= ref.verseEnd; n++) {
      const verse = byNumber.get(n);
      if (!verse || !verse.text?.trim()) {
        throw new Error(
          `Missing verse ${ref.book} ${ref.chapter}:${n} in translation "${code}"`,
        );
      }
      if (verse.translation && verse.translation !== code) {
        throw new Error(
          `Verse ${ref.book} ${ref.chapter}:${n} is "${verse.translation}", expected "${code}"`,
        );
      }
      if (n === ref.verseStart && verse.localized_book) {
        localizedBook = verse.localized_book;
      }
      parts.push(cleanVerseText(verse.text));
    }
    const range = ref.verseEnd !== ref.verseStart ? `-${ref.verseEnd}` : "";
    return {
      reference: `${localizedBook} ${ref.chapter}:${ref.verseStart}${range}`,
      text: parts.join(" "),
    };
  });

  return { translation: { code, name: translationName }, verses };
}
