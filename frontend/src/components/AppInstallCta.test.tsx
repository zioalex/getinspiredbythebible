import { act } from "react";
import { renderToString } from "react-dom/server";
import { hydrateRoot } from "react-dom/client";
import { render, screen, waitFor, within } from "@testing-library/react";
import { describe, it, expect, afterEach, vi } from "vitest";
import AppInstallCta from "./AppInstallCta";

const IPHONE_UA =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1";

const IPAD_UA =
  "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15";

const ANDROID_UA =
  "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36";

const DESKTOP_UA =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36";

const LIVE = "https://apps.apple.com/app/vox-quieta/id1234567890";

const props = {
  locale: "en",
  iconAlt: "Vox Quieta app icon",
  ctaSub: "Free · no account needed",
  iosCtaTitle: "Use it on your iPhone today",
  iosCtaBody: 'Tap the Share button, then choose "Add to Home Screen."',
  comingSoonCaption: "Coming soon to iPhone and iPad",
  appStoreAlt: "Download on the App Store",
  playAlt: "Get it on Google Play",
  playStoreUrl: "https://play.google.com/store/apps/details?id=test",
  appStoreUrl: null as string | null,
};

function setDevice(userAgent: string, maxTouchPoints = 0) {
  Object.defineProperty(window.navigator, "userAgent", {
    value: userAgent,
    configurable: true,
  });
  Object.defineProperty(window.navigator, "maxTouchPoints", {
    value: maxTouchPoints,
    configurable: true,
  });
}

const alts = () =>
  screen
    .getAllByRole("img")
    .map((i) => i.getAttribute("alt"))
    .filter((alt) => alt !== props.iconAlt);

const BOTH_PLAY_FIRST = [props.playAlt, props.appStoreAlt];
const BOTH_APPLE_FIRST = [props.appStoreAlt, props.playAlt];

describe("AppInstallCta", () => {
  afterEach(() => {
    setDevice("");
  });

  describe("coming soon", () => {
    it.each([
      ["Android", ANDROID_UA, 5, BOTH_PLAY_FIRST],
      ["desktop", DESKTOP_UA, 0, BOTH_PLAY_FIRST],
      ["iPad", IPAD_UA, 5, BOTH_APPLE_FIRST],
    ] as const)(
      "%s: Play link and disabled App Store badge, no web app text",
      async (_label, ua, touch, order) => {
        setDevice(ua, touch);
        render(<AppInstallCta {...props} />);
        await waitFor(() => expect(alts()).toEqual(order));
        expect(
          screen.getByRole("link", { name: props.playAlt }),
        ).toHaveAttribute("href", props.playStoreUrl);
        expect(screen.getAllByRole("link")).toHaveLength(1);
        expect(screen.getByText(props.comingSoonCaption)).toBeInTheDocument();
        expect(screen.queryByText(props.iosCtaBody)).not.toBeInTheDocument();
      },
    );

    it("iPhone: disabled App Store badge, web app instructions, no Play badge", async () => {
      setDevice(IPHONE_UA, 5);
      render(<AppInstallCta {...props} />);
      await waitFor(() =>
        expect(screen.getByText(props.iosCtaTitle)).toBeInTheDocument(),
      );
      expect(screen.getByText(props.iosCtaBody)).toBeInTheDocument();
      expect(screen.getByText(props.comingSoonCaption)).toBeInTheDocument();
      expect(alts()).toEqual([props.appStoreAlt]);
      expect(screen.queryByRole("link")).not.toBeInTheDocument();
    });
  });

  describe("live", () => {
    it.each([
      ["iPhone", IPHONE_UA, 5, BOTH_APPLE_FIRST],
      ["iPad", IPAD_UA, 5, BOTH_APPLE_FIRST],
      ["Android", ANDROID_UA, 5, BOTH_PLAY_FIRST],
      ["desktop", DESKTOP_UA, 0, BOTH_PLAY_FIRST],
    ] as const)(
      "%s: both badges are links, no web app text",
      async (_label, ua, touch, order) => {
        setDevice(ua, touch);
        render(<AppInstallCta {...props} appStoreUrl={LIVE} />);
        await waitFor(() => expect(alts()).toEqual(order));
        expect(
          screen.getByRole("link", { name: props.appStoreAlt }),
        ).toHaveAttribute("href", LIVE);
        expect(
          screen.getByRole("link", { name: props.playAlt }),
        ).toHaveAttribute("href", props.playStoreUrl);
        expect(screen.queryByText(props.iosCtaTitle)).not.toBeInTheDocument();
        expect(screen.queryByText(props.iosCtaBody)).not.toBeInTheDocument();
        expect(
          screen.queryByText(props.comingSoonCaption),
        ).not.toBeInTheDocument();
      },
    );
  });

  // The actual SSR -> hydrate handoff: a server never sees `navigator`, so it
  // always emits the desktop markup, which every client must hydrate cleanly.
  it.each([
    ["iPhone", IPHONE_UA],
    ["iPad", IPAD_UA],
    ["Android", ANDROID_UA],
  ])(
    "hydrates cleanly with no mismatch warning on %s",
    async (label, userAgent) => {
      setDevice(userAgent, 5);
      const consoleError = vi
        .spyOn(console, "error")
        .mockImplementation(() => {});

      const html = renderToString(<AppInstallCta {...props} />);
      expect(html).toContain(props.playAlt);
      expect(html).not.toContain(props.iosCtaTitle);

      const container = document.createElement("div");
      container.innerHTML = html;
      document.body.appendChild(container);

      act(() => {
        hydrateRoot(container, <AppInstallCta {...props} />);
      });

      expect(
        consoleError.mock.calls.filter(([msg]) => /hydrat/i.test(String(msg))),
      ).toEqual([]);
      consoleError.mockRestore();

      if (label === "iPhone") {
        await waitFor(() =>
          expect(
            within(container).getByText(props.iosCtaTitle),
          ).toBeInTheDocument(),
        );
      }
      document.body.removeChild(container);
    },
  );
});
