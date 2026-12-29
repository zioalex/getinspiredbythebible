import { fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import AppLaunchBanner from "./AppLaunchBanner";
import enMessages from "../../messages/en.json";
import arMessages from "../../messages/ar.json";

vi.mock("@/i18n/navigation", () => ({
  Link: ({ children, ...props }: React.PropsWithChildren) => (
    <a {...props}>{children}</a>
  ),
}));

const LIVE = "https://apps.apple.com/app/vox-quieta/id1234567890";
const t = enMessages.AppLaunchBanner;

function banner(locale = "en", messages: typeof enMessages = enMessages) {
  return (
    <NextIntlClientProvider locale={locale} messages={messages}>
      <AppLaunchBanner />
    </NextIntlClientProvider>
  );
}

const queryBanner = () => screen.queryByTestId("app-launch-banner");

function setUserAgent(userAgent: string) {
  Object.defineProperty(window.navigator, "userAgent", {
    value: userAgent,
    configurable: true,
  });
}

describe("AppLaunchBanner", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.useRealTimers();
    setUserAgent("");
  });

  it("renders nothing on the server", () => {
    expect(renderToString(banner())).toBe("");
  });

  it("announces coming soon with a link to /app", () => {
    render(banner());
    expect(queryBanner()).toHaveTextContent(
      "Coming soon to iPhone and iPad. Vox Quieta is already on Google Play.",
    );
    expect(screen.getByRole("link", { name: t.learnMore })).toHaveAttribute(
      "href",
      "/app",
    );
  });

  it("links iPhone visitors to the App Store when live", () => {
    vi.stubEnv("NEXT_PUBLIC_APP_STORE_URL", LIVE);
    setUserAgent("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5)");
    render(banner());
    expect(queryBanner()).toHaveTextContent(
      "New: Vox Quieta for iPhone and iPad. Free on the App Store.",
    );
    expect(screen.getByRole("link", { name: t.getOnAppStore })).toHaveAttribute(
      "href",
      LIVE,
    );
  });

  it.each([
    ["desktop", "Mozilla/5.0 (Windows NT 10.0)"],
    ["Android", "Mozilla/5.0 (Linux; Android 14; Pixel 8)"],
  ])("sends %s visitors to /app with Learn more when live", (_label, ua) => {
    vi.stubEnv("NEXT_PUBLIC_APP_STORE_URL", LIVE);
    setUserAgent(ua);
    render(banner());
    expect(screen.getByRole("link", { name: t.learnMore })).toHaveAttribute(
      "href",
      "/app",
    );
    expect(
      screen.queryByRole("link", { name: t.getOnAppStore }),
    ).not.toBeInTheDocument();
  });

  it.each([
    ["coming-soon", ""],
    ["live", LIVE],
  ])("remembers the %s dismissal", (phase, url) => {
    vi.stubEnv("NEXT_PUBLIC_APP_STORE_URL", url);
    const view = render(banner());
    fireEvent.click(screen.getByRole("button", { name: t.dismiss }));
    expect(queryBanner()).not.toBeInTheDocument();
    expect(localStorage.getItem(`appLaunchBanner:${phase}`)).toBe("1");

    view.unmount();
    render(banner());
    expect(queryBanner()).not.toBeInTheDocument();
  });

  it("still shows the launch message after coming soon was dismissed", () => {
    localStorage.setItem("appLaunchBanner:coming-soon", "1");
    vi.stubEnv("NEXT_PUBLIC_APP_STORE_URL", LIVE);
    render(banner());
    expect(queryBanner()).toBeInTheDocument();
  });

  it.each([
    ["on the last day", new Date(2027, 2, 31, 23, 0), true],
    ["the day after", new Date(2027, 3, 1, 0, 1), false],
  ])("live banner %s", (_label, now, shown) => {
    vi.useFakeTimers();
    vi.setSystemTime(now);
    vi.stubEnv("NEXT_PUBLIC_APP_STORE_URL", LIVE);
    vi.stubEnv("NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL", "2027-03-31");
    render(banner());
    expect(!!queryBanner()).toBe(shown);
  });

  it("keeps showing coming soon whatever the launch end date is", () => {
    vi.stubEnv("NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL", "2000-01-01");
    render(banner());
    expect(queryBanner()).toBeInTheDocument();
  });

  it("renders Arabic right-to-left, with direction-neutral styles", () => {
    render(<div dir="rtl">{banner("ar", arMessages)}</div>);
    const node = screen.getByTestId("app-launch-banner");
    expect(node.closest("[dir]")).toHaveAttribute("dir", "rtl");
    expect(node).toHaveTextContent("قريبًا على iPhone وiPad.");
    expect(node).toHaveClass("text-start");
    expect(node.outerHTML).not.toMatch(/\b(ml|mr|pl|pr|left|right)-\d/);
    expect(
      screen.getByRole("button", { name: arMessages.AppLaunchBanner.dismiss }),
    ).toBeInTheDocument();
  });
});
