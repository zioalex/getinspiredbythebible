/**
 * Detects classic iPhone/iPod Safari user agents. iPadOS defaults to a
 * desktop-class ("Macintosh") user agent since iOS 13, so iPad is
 * intentionally not detected here — this targets the iPhone-specific
 * "Add to Home Screen" funnel the story describes, not iPad.
 */
export function isIOSUserAgent(userAgent: string | null): boolean {
  if (!userAgent) return false;
  return /iPhone|iPod/.test(userAgent);
}

export type MobilePlatform = "ios" | "android" | "desktop";

/**
 * Which store a visitor most likely uses, for ordering the store badges
 * (BITB-539). Unlike `isIOSUserAgent`, this includes iPad: iPadOS sends a
 * "Macintosh" user agent, told apart from a real Mac by its touch screen.
 */
export function detectMobilePlatform(
  userAgent: string | null,
  maxTouchPoints: number,
): MobilePlatform {
  if (!userAgent) return "desktop";
  if (/iPhone|iPod|iPad/.test(userAgent)) return "ios";
  if (/Macintosh/.test(userAgent) && maxTouchPoints > 1) return "ios";
  if (/Android/.test(userAgent)) return "android";
  return "desktop";
}
