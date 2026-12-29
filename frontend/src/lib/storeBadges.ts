/**
 * Official store badge artwork under `public/badges/` (BITB-539). The files are
 * the unmodified downloads from Apple Marketing Resources and the Google Play
 * badge generator: never draw, recolour or edit them.
 *
 * Add a locale to its list only together with its file; every other locale
 * falls back to English.
 */
export type Store = "app-store" | "google-play";

export const BADGE_LOCALES: Record<Store, readonly string[]> = {
  // Apple publishes no Arabic or Hindi badge (its download serves English).
  "app-store": ["en", "it", "de", "es", "fr", "pt", "ru", "zh", "ko"],
  "google-play": [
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
  ],
};

const EXTENSION: Record<Store, string> = {
  "app-store": "svg",
  "google-play": "png",
};

export function badgeSrc(store: Store, locale: string): string {
  const file = BADGE_LOCALES[store].includes(locale) ? locale : "en";
  return `/badges/${store}/${file}.${EXTENSION[store]}`;
}

/** On-screen height of both badges' visible artwork (Apple's minimum is 40). */
export const BADGE_HEIGHT = 48;

/**
 * The Google Play PNG includes built-in padding, as Google's guidelines ship
 * it: a 646x250 file around 564x168 of artwork. Rendering the whole file at
 * 48px would make Google's badge visibly smaller than Apple's, so the image is
 * scaled up and its transparent padding pulled back with a negative margin.
 * The artwork itself is untouched.
 */
export const GOOGLE_PLAY_PNG = {
  width: 646,
  height: 250,
  artworkHeight: 168,
} as const;
