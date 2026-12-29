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

/** Every Google Play badge file is this size. */
export const GOOGLE_PLAY_PNG = { width: 646, height: 250 } as const;

export interface ArtworkBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

// Google ships two layouts at the same file size: artwork inside built-in
// padding, or artwork reaching the left and right edges.
const PADDED: ArtworkBox = { x: 41, y: 41, width: 564, height: 168 };
const EDGE_TO_EDGE: ArtworkBox = { x: 0, y: 29, width: 646, height: 192 };

/**
 * Where the visible artwork sits inside each Google Play PNG. The layout scales
 * that box to BADGE_HEIGHT and clips the transparent padding around it, so the
 * files stay unmodified. storeBadges.test.ts decodes every PNG and compares.
 */
export const GOOGLE_PLAY_ARTWORK: Record<string, ArtworkBox> = {
  en: PADDED,
  ar: PADDED,
  de: EDGE_TO_EDGE,
  es: EDGE_TO_EDGE,
  fr: EDGE_TO_EDGE,
  hi: EDGE_TO_EDGE,
  it: EDGE_TO_EDGE,
  ko: EDGE_TO_EDGE,
  pt: EDGE_TO_EDGE,
  ru: EDGE_TO_EDGE,
  zh: EDGE_TO_EDGE,
};

/** Display geometry for the Google Play badge in a locale, in CSS pixels. */
export function googlePlayLayout(locale: string) {
  const box = GOOGLE_PLAY_ARTWORK[locale] ?? GOOGLE_PLAY_ARTWORK.en;
  const scale = BADGE_HEIGHT / box.height;
  return {
    /** The clipping window: exactly the visible artwork. */
    frame: { width: box.width * scale, height: BADGE_HEIGHT },
    /** The whole file, shifted so the artwork fills the window. */
    image: {
      width: GOOGLE_PLAY_PNG.width * scale,
      height: GOOGLE_PLAY_PNG.height * scale,
      marginLeft: box.x ? -box.x * scale : 0,
      marginTop: -box.y * scale,
    },
  };
}
