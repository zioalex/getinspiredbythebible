import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi, afterEach } from "vitest";

vi.mock("next-intl/server", () => ({
  setRequestLocale: vi.fn(),
  getTranslations: vi.fn(async ({ locale }: { locale: string }) => {
    const ns = catalogs[locale].App;
    return (key: string) => ns[key];
  }),
}));

vi.mock("@/i18n/navigation", () => ({
  Link: ({ children, ...props }: React.PropsWithChildren) => (
    <a {...props}>{children}</a>
  ),
}));

vi.mock("@/i18n/routing", () => ({
  routing: {
    locales: ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"],
    defaultLocale: "en",
  },
}));

// Platform behaviour lives client-side in AppInstallCta (see its own tests);
// this page only has to hand it the right strings and links.
vi.mock("@/components/AppInstallCta", () => ({
  default: (props: Record<string, string | null>) => (
    <div data-testid="app-install-cta">{JSON.stringify(props)}</div>
  ),
}));

import AppStoryPage, { generateMetadata } from "./page";

const catalogs = Object.fromEntries(
  Object.entries(
    import.meta.glob("../../../../messages/*.json", {
      eager: true,
      import: "default",
    }) as Record<string, unknown>,
  ).map(([path, mod]) => [path.match(/([a-z]+)\.json$/)![1], mod]),
) as Record<string, { App: Record<string, string> }>;

const LIVE = "https://apps.apple.com/app/vox-quieta/id1234567890";

const PHASES = [
  ["coming soon", "", "ComingSoon", null],
  ["live", LIVE, "Live", LIVE],
] as const;

describe.each(PHASES)("AppStoryPage (%s)", (_phase, url, suffix, storeUrl) => {
  afterEach(() => vi.unstubAllEnvs());

  it.each(Object.keys(catalogs))(
    "renders the phase copy and metadata for %s",
    async (locale) => {
      vi.stubEnv("NEXT_PUBLIC_APP_STORE_URL", url);
      const params = Promise.resolve({ locale });
      const t = catalogs[locale].App;

      render(await AppStoryPage({ params }));

      expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
        t[`title${suffix}`],
      );
      expect(screen.getByText(t[`label${suffix}`])).toBeInTheDocument();
      expect(screen.getByText(t[`storyBody2${suffix}`])).toBeInTheDocument();

      const cta = screen.getByTestId("app-install-cta");
      expect(JSON.parse(cta.textContent ?? "{}")).toEqual({
        locale,
        iconAlt: t.iconAlt,
        ctaSub: t.ctaSub,
        iosCtaTitle: t.iosCtaTitle,
        iosCtaBody: t.iosCtaBody,
        comingSoonCaption: t.iosComingSoon,
        appStoreAlt: t.appStoreBadgeAlt,
        playAlt: t.playBadgeAlt,
        playStoreUrl:
          "https://play.google.com/store/apps/details?id=org.voxquieta",
        appStoreUrl: storeUrl,
      });

      const meta = await generateMetadata({ params });
      expect(meta.title).toBe(t[`metaTitle${suffix}`]);
      expect(meta.description).toBe(t[`metaDescription${suffix}`]);
      expect(meta.alternates?.canonical).toBe(`/${locale}/app`);
    },
  );
});
