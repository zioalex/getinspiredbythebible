import { existsSync, readFileSync } from "fs";
import { resolve } from "path";
import { describe, expect, it } from "vitest";
import {
  BADGE_LOCALES,
  GOOGLE_PLAY_PNG,
  badgeSrc,
  type Store,
} from "./storeBadges";
import { routing } from "@/i18n/routing";

const publicFile = (src: string) => resolve(__dirname, "../../public" + src);
const stores = Object.keys(BADGE_LOCALES) as Store[];

describe("store badge assets", () => {
  it.each(stores)("%s has an English fallback in the manifest", (store) => {
    expect(BADGE_LOCALES[store]).toContain("en");
  });

  it.each(
    stores.flatMap((store) =>
      routing.locales.map((locale) => [store, locale] as const),
    ),
  )("%s badge for %s exists under public/", (store, locale) => {
    expect(existsSync(publicFile(badgeSrc(store, locale)))).toBe(true);
  });

  // The layout scales the Play PNG by its built-in padding, so a file with
  // other proportions would render at the wrong size.
  it.each(BADGE_LOCALES["google-play"].map((l) => [l]))(
    "Google Play %s PNG has the expected proportions",
    (locale) => {
      const png = readFileSync(publicFile(badgeSrc("google-play", locale)));
      const ratio = png.readUInt32BE(16) / png.readUInt32BE(20);
      expect(ratio).toBeCloseTo(
        GOOGLE_PLAY_PNG.width / GOOGLE_PLAY_PNG.height,
        2,
      );
    },
  );
});
