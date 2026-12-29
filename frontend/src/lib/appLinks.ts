/**
 * Store links and the website's iOS launch phase (BITB-539).
 *
 * The site announces the iPhone/iPad app as "coming soon" until
 * NEXT_PUBLIC_APP_STORE_URL holds a real App Store link, then as "live".
 * Next.js inlines NEXT_PUBLIC_* at build time, and only when the variable is
 * written out literally, so keep the `process.env.X` expressions as they are.
 */
export const PLAY_STORE_URL =
  process.env.NEXT_PUBLIC_PLAY_STORE_URL ??
  "https://play.google.com/store/apps/details?id=org.voxquieta";

export type AppStoreState = "coming-soon" | "live";

/**
 * Normalized link and numeric id of a plain
 * `https://apps.apple.com/.../id<digits>` URL (no credentials, no custom port).
 */
function parseAppStoreLink(url: string): { href: string; id: string } | null {
  try {
    const parsed = new URL(url.trim());
    if (
      parsed.protocol !== "https:" ||
      parsed.hostname !== "apps.apple.com" ||
      parsed.username ||
      parsed.password ||
      parsed.port
    ) {
      return null;
    }
    for (const segment of parsed.pathname.split("/")) {
      const match = /^id(\d+)$/.exec(segment);
      if (match) return { href: parsed.href, id: match[1] };
    }
    return null;
  } catch {
    return null;
  }
}

let warnedInvalidUrl = false;

/** The validated App Store link, or null (unset or not an App Store link). */
export function appStoreUrl(
  url: string | undefined = process.env.NEXT_PUBLIC_APP_STORE_URL,
): string | null {
  if (!url) return null;
  const link = parseAppStoreLink(url);
  if (link) return link.href;
  // Fail closed: a typo must not publish a broken "live" announcement.
  if (!warnedInvalidUrl) {
    warnedInvalidUrl = true;
    console.warn(
      "NEXT_PUBLIC_APP_STORE_URL is not an https://apps.apple.com/.../id<digits> link, treating it as unset.",
    );
  }
  return null;
}

export function appStoreState(
  url: string | undefined = process.env.NEXT_PUBLIC_APP_STORE_URL,
): AppStoreState {
  return appStoreUrl(url) ? "live" : "coming-soon";
}

export function appStoreId(
  url: string | undefined = process.env.NEXT_PUBLIC_APP_STORE_URL,
): string | null {
  const valid = appStoreUrl(url);
  return valid ? (parseAppStoreLink(valid)?.id ?? null) : null;
}

/**
 * Last moment the "live" launch banner shows: the end of the ISO day
 * (YYYY-MM-DD, inclusive) in the visitor's time zone. Null (unset or not a
 * real date) means no end.
 */
export function launchBannerUntil(
  value: string | undefined = process.env.NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL,
): Date | null {
  if (!value) return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (match) {
    const [year, month, day] = match.slice(1).map(Number);
    const end = new Date(year, month - 1, day, 23, 59, 59, 999);
    if (end.getMonth() === month - 1 && end.getDate() === day) return end;
  }
  console.warn(
    `NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL is not an ISO date (YYYY-MM-DD), ignoring it: ${value}`,
  );
  return null;
}
