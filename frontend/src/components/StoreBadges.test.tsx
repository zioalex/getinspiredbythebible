import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import StoreBadges, { type StoreBadgesProps } from "./StoreBadges";
import { GOOGLE_PLAY_ARTWORK, GOOGLE_PLAY_PNG } from "@/lib/storeBadges";

const LIVE = "https://apps.apple.com/app/vox-quieta/id1234567890";

const props: StoreBadgesProps = {
  locale: "en",
  platform: "desktop",
  playStoreUrl: "https://play.google.com/store/apps/details?id=test",
  appStoreUrl: LIVE,
  appStoreAlt: "Download on the App Store",
  playAlt: "Get it on Google Play",
  comingSoonCaption: "Coming soon to iPhone and iPad",
};

const alts = () => screen.getAllByRole("img").map((i) => i.getAttribute("alt"));

describe("StoreBadges", () => {
  it.each([
    ["desktop", ["Get it on Google Play", "Download on the App Store"]],
    ["android", ["Get it on Google Play", "Download on the App Store"]],
    ["ios", ["Download on the App Store", "Get it on Google Play"]],
  ] as const)("orders the badges for %s", (platform, expected) => {
    render(<StoreBadges {...props} platform={platform} />);
    expect(alts()).toEqual(expected);
  });

  it("puts Google Play first on iPad while the App Store badge is disabled", () => {
    render(<StoreBadges {...props} platform="ios" appStoreUrl={null} />);
    expect(alts()).toEqual([props.playAlt, props.appStoreAlt]);
  });

  it.each(["en", "ar", "de", "es", "fr", "pt", "ru", "zh", "hi", "it", "ko"])(
    "shows %s Google Play artwork 48px tall, padding clipped",
    (locale) => {
      render(<StoreBadges {...props} locale={locale} />);
      const img = screen.getByRole("img", { name: props.playAlt });
      const frame = img.parentElement!;
      const box = GOOGLE_PLAY_ARTWORK[locale];
      const scale = parseFloat(img.style.height) / GOOGLE_PLAY_PNG.height;
      expect(frame).toHaveClass("overflow-hidden");
      expect(frame.style.height).toBe("48px");
      expect(box.height * scale).toBeCloseTo(48, 1);
      expect(parseFloat(frame.style.width)).toBeCloseTo(box.width * scale, 1);
      expect(parseFloat(img.style.marginTop)).toBeCloseTo(-box.y * scale, 1);
      expect(parseFloat(img.style.marginLeft)).toBeCloseTo(-box.x * scale, 1);
    },
  );

  it("links both badges when live, without a coming soon caption", () => {
    render(<StoreBadges {...props} />);
    expect(
      screen.getByRole("link", { name: props.appStoreAlt }),
    ).toHaveAttribute("href", LIVE);
    expect(screen.getByRole("link", { name: props.playAlt })).toHaveAttribute(
      "href",
      props.playStoreUrl,
    );
    expect(screen.queryByText(props.comingSoonCaption)).not.toBeInTheDocument();
  });

  it("shows a disabled, unfocusable App Store badge when coming soon", () => {
    render(<StoreBadges {...props} appStoreUrl={null} />);
    const img = screen.getByRole("img", { name: props.appStoreAlt });
    expect(img.closest("a")).toBeNull();
    expect(img.closest("[tabindex]")).toBeNull();
    expect(img.closest("[aria-disabled='true']")).not.toBeNull();
    expect(img).toHaveClass("grayscale", "opacity-[.35]");
    expect(screen.getByText(props.comingSoonCaption)).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(1);
  });

  it("can leave out Google Play", () => {
    render(<StoreBadges {...props} appStoreUrl={null} hidePlay />);
    expect(alts()).toEqual([props.appStoreAlt]);
  });

  it("falls back to the English artwork for a locale without its own", () => {
    // Apple publishes no Hindi badge; Google does.
    render(<StoreBadges {...props} locale="hi" />);
    expect(
      screen.getByRole("img", { name: props.appStoreAlt }),
    ).toHaveAttribute("src", "/badges/app-store/en.svg");
    expect(screen.getByRole("img", { name: props.playAlt })).toHaveAttribute(
      "src",
      "/badges/google-play/hi.png",
    );
  });

  it("uses the localized artwork where the store publishes one", () => {
    render(<StoreBadges {...props} locale="ko" />);
    expect(
      screen.getByRole("img", { name: props.appStoreAlt }),
    ).toHaveAttribute("src", "/badges/app-store/ko.svg");
    expect(screen.getByRole("img", { name: props.playAlt })).toHaveAttribute(
      "src",
      "/badges/google-play/ko.png",
    );
  });
});
