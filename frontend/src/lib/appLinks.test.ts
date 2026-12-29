import { afterEach, describe, expect, it, vi } from "vitest";
import {
  PLAY_STORE_URL,
  appStoreId,
  appStoreState,
  appStoreUrl,
  launchBannerUntil,
} from "./appLinks";
import { PLAY_STORE_URL as reExported } from "./testerLinks";

const LIVE = "https://apps.apple.com/app/vox-quieta/id1234567890";

describe("appLinks", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.restoreAllMocks();
  });

  it("keeps PLAY_STORE_URL available from testerLinks", () => {
    expect(reExported).toBe(PLAY_STORE_URL);
  });

  it.each([undefined, ""])("treats %j as coming soon, silently", (url) => {
    vi.stubEnv("NEXT_PUBLIC_APP_STORE_URL", url as string);
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    expect(appStoreState()).toBe("coming-soon");
    expect(appStoreId()).toBeNull();
    expect(appStoreUrl()).toBeNull();
    expect(warn).not.toHaveBeenCalled();
  });

  it.each([
    LIVE,
    "https://apps.apple.com/us/app/vox-quieta/id1234567890?mt=8",
    "https://apps.apple.com/app/id1234567890",
  ])("goes live for %s", (url) => {
    expect(appStoreState(url)).toBe("live");
    expect(appStoreId(url)).toBe("1234567890");
    expect(appStoreUrl(url)).toBe(url);
  });

  it("reads the environment variable by default", () => {
    vi.stubEnv("NEXT_PUBLIC_APP_STORE_URL", LIVE);
    expect(appStoreState()).toBe("live");
    expect(appStoreId()).toBe("1234567890");
  });

  it.each([
    "not a url",
    "https://apps.apple.com/app/vox-quieta",
    "https://apps.apple.com/app/vox-quieta/idabc",
    "https://apps.apple.com/app/vox-quieta?x=id123",
    "https://play.google.com/store/apps/id123",
    "https://apps.apple.com.evil.example/app/id123",
    "http://apps.apple.com/app/vox-quieta/id1234567890",
    "https://user@apps.apple.com/app/id1234567890",
    "https://user:secret@apps.apple.com/app/id1234567890", // pragma: allowlist secret
    "https://apps.apple.com:8443/app/id1234567890",
  ])("fails closed for %s", (url) => {
    vi.spyOn(console, "warn").mockImplementation(() => {});
    expect(appStoreState(url)).toBe("coming-soon");
    expect(appStoreId(url)).toBeNull();
    expect(appStoreUrl(url)).toBeNull();
  });

  it.each([
    [`  ${LIVE}\n`, LIVE],
    ["https://APPS.apple.com:443/app/vox-quieta/id1234567890", LIVE],
    [`${LIVE}?x=</script><b>`, `${LIVE}?x=%3C/script%3E%3Cb%3E`],
  ])("normalizes %j", (input, expected) => {
    expect(appStoreUrl(input)).toBe(expected);
    expect(appStoreId(input)).toBe("1234567890");
  });

  it("warns about an invalid link only once", async () => {
    vi.resetModules();
    const fresh = await import("./appLinks");
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    fresh.appStoreUrl("nope");
    fresh.appStoreState("nope");
    fresh.appStoreId("also nope");
    expect(warn).toHaveBeenCalledTimes(1);
  });

  it("ends the banner at the end of the ISO day, inclusive", () => {
    expect(launchBannerUntil("2027-03-31")).toEqual(
      new Date(2027, 2, 31, 23, 59, 59, 999),
    );
  });

  it("has no end date when unset", () => {
    vi.stubEnv("NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL", "");
    expect(launchBannerUntil()).toBeNull();
  });

  it.each(["soon", "2027-02-30", "31/03/2027"])(
    "ignores the invalid date %s with a warning",
    (value) => {
      const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
      expect(launchBannerUntil(value)).toBeNull();
      expect(warn).toHaveBeenCalled();
    },
  );
});
