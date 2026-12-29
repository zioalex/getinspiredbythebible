import { existsSync, readFileSync, readdirSync } from "fs";
import { resolve } from "path";
import { inflateSync } from "zlib";
import { describe, expect, it } from "vitest";
import {
  BADGE_LOCALES,
  GOOGLE_PLAY_ARTWORK,
  GOOGLE_PLAY_PNG,
  badgeSrc,
  type Store,
} from "./storeBadges";
import { routing } from "@/i18n/routing";

const publicFile = (src: string) => resolve(__dirname, "../../public" + src);
const stores = Object.keys(BADGE_LOCALES) as Store[];

/**
 * Size and visible (alpha > 0) bounding box of a non-interlaced, 8-bit RGBA or
 * palette PNG, using only Node's zlib.
 */
function decodeAlpha(file: Buffer) {
  const chunks: Record<string, Buffer[]> = {};
  for (let at = 8; at < file.length;) {
    const length = file.readUInt32BE(at);
    const type = file.toString("ascii", at + 4, at + 8);
    (chunks[type] ??= []).push(file.subarray(at + 8, at + 8 + length));
    at += 12 + length;
  }
  const header = chunks.IHDR[0];
  const width = header.readUInt32BE(0);
  const height = header.readUInt32BE(4);
  const [depth, colorType, , , interlace] = header.subarray(8, 13);
  expect([depth, interlace]).toEqual([8, 0]);
  expect([3, 6]).toContain(colorType);
  const bpp = colorType === 6 ? 4 : 1;
  const transparency = chunks.tRNS?.[0];
  const data = inflateSync(Buffer.concat(chunks.IDAT));
  const stride = width * bpp;
  let previous = Buffer.alloc(stride);
  let [left, top, right, bottom] = [width, height, 0, 0];
  for (let y = 0; y < height; y++) {
    const filter = data[y * (stride + 1)];
    const line = Buffer.from(
      data.subarray(y * (stride + 1) + 1, (y + 1) * (stride + 1)),
    );
    for (let i = 0; i < stride; i++) {
      const a = i >= bpp ? line[i - bpp] : 0;
      const b = previous[i];
      const c = i >= bpp ? previous[i - bpp] : 0;
      const p = a + b - c;
      const [pa, pb, pc] = [a, b, c].map((v) => Math.abs(p - v));
      const paeth = pa <= pb && pa <= pc ? a : pb <= pc ? b : c;
      line[i] += [0, a, b, (a + b) >> 1, paeth][filter];
    }
    for (let x = 0; x < width; x++) {
      const alpha =
        colorType === 6 ? line[x * 4 + 3] : (transparency?.[line[x]] ?? 255);
      if (alpha === 0) continue;
      left = Math.min(left, x);
      right = Math.max(right, x + 1);
      top = Math.min(top, y);
      bottom = y + 1;
    }
    previous = line;
  }
  return {
    width,
    height,
    artwork: { x: left, y: top, width: right - left, height: bottom - top },
  };
}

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

  const playFiles = readdirSync(publicFile("/badges/google-play"))
    .filter((f) => f.endsWith(".png"))
    .map((f) => f.replace(".png", ""));

  it("maps the artwork box of exactly the Google Play files", () => {
    expect(Object.keys(GOOGLE_PLAY_ARTWORK).sort()).toEqual(
      [...playFiles].sort(),
    );
    expect([...BADGE_LOCALES["google-play"]].sort()).toEqual(
      [...playFiles].sort(),
    );
  });

  // The layout clips each file to this box, so a re-downloaded badge with other
  // padding would render at the wrong size.
  it.each(playFiles)("Google Play %s artwork is where the map says", (l) => {
    const png = decodeAlpha(
      readFileSync(publicFile(`/badges/google-play/${l}.png`)),
    );
    expect([png.width, png.height]).toEqual([
      GOOGLE_PLAY_PNG.width,
      GOOGLE_PLAY_PNG.height,
    ]);
    expect(png.artwork).toEqual(GOOGLE_PLAY_ARTWORK[l]);
  });
});
