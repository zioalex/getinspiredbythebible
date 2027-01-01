import { renderToString } from "react-dom/server";
import { describe, it, expect, vi, afterEach } from "vitest";

// layout.tsx's component tree pulls in next-intl's client navigation
// (@/i18n/navigation, via FooterGate/WhatsNewModal), which this test has no
// need to exercise — we only assert on the statically-exported `viewport`
// object. Mock it out so importing the module doesn't require a full
// next-intl/next runtime.
vi.mock("@/i18n/navigation", () => ({
  Link: () => null,
  usePathname: () => "/",
  useRouter: () => ({}),
  redirect: vi.fn(),
}));

vi.mock("next-intl", async (importOriginal) => ({
  ...(await importOriginal<typeof import("next-intl")>()),
  NextIntlClientProvider: ({ children }: React.PropsWithChildren) => children,
}));
vi.mock("./providers", () => ({
  Providers: ({ children }: React.PropsWithChildren) => children,
}));
vi.mock("@/components/FooterGate", () => ({ default: () => null }));
vi.mock("@/components/WhatsNewModal", () => ({ default: () => null }));

// Real per-locale catalogs back the mocked server translator so we can assert
// on the actual shipped copy for every locale.
vi.mock("next-intl/server", () => ({
  getTranslations: vi.fn(
    async ({ locale, namespace }: { locale: string; namespace: string }) => {
      const ns = (catalogs[locale] as Record<string, Record<string, string>>)[
        namespace
      ];
      return (key: string) => ns[key];
    },
  ),
  getMessages: vi.fn(),
  setRequestLocale: vi.fn(),
}));

import LocaleLayout, { generateMetadata, viewport } from "./layout";
import { routing } from "@/i18n/routing";

const catalogs = Object.fromEntries(
  Object.entries(
    import.meta.glob("../../../messages/*.json", {
      eager: true,
      import: "default",
    }) as Record<string, unknown>,
  ).map(([path, mod]) => [path.match(/([a-z]+)\.json$/)![1], mod]),
) as Record<string, unknown>;

describe("viewport", () => {
  it("covers the safe area and keeps pinch-zoom enabled", () => {
    expect(viewport.viewportFit).toBe("cover");
    expect(viewport.maximumScale).toBe(5);
  });

  it("lets the Android keyboard resize the layout viewport (#1224)", () => {
    expect(viewport.interactiveWidget).toBe("resizes-content");
  });
});

describe("generateMetadata (home page)", () => {
  it.each(routing.locales)(
    "uses a 120-155 char homeDescription distinct from the title for %s",
    async (locale) => {
      const md = await generateMetadata({
        params: Promise.resolve({ locale }),
      });
      const description = md.description as string;
      const defaultTitle = (md.title as { default: string }).default;

      // CJK glyphs render ~2x as wide as Latin ones, so search engines
      // truncate zh/ko snippets by pixel width at far fewer characters.
      const [min, max] = ["zh", "ko"].includes(locale) ? [40, 155] : [120, 155];
      expect(description.length).toBeGreaterThanOrEqual(min);
      expect(description.length).toBeLessThanOrEqual(max);
      expect(description).not.toBe(defaultTitle);
      expect(defaultTitle).not.toContain(description);
      // The short tagline stays in the title only.
      const tagline = (
        catalogs[locale] as { Metadata: { description: string } }
      ).Metadata.description;
      expect(description).not.toBe(tagline);
      expect(md.openGraph?.description).toBe(description);
      expect(md.twitter?.description).toBe(description);
    },
  );
});

describe("store app announcements in <head>", () => {
  afterEach(() => vi.unstubAllEnvs());

  const LIVE = "https://apps.apple.com/app/vox-quieta/id1234567890";

  async function render(locale: string, url: string) {
    vi.stubEnv("NEXT_PUBLIC_APP_STORE_URL", url);
    const html = renderToString(
      await LocaleLayout({
        children: null,
        params: Promise.resolve({ locale }),
      }),
    );
    const doc = new DOMParser().parseFromString(html, "text/html");
    const graph = JSON.parse(
      doc.querySelector('script[type="application/ld+json"]')!.textContent!,
    )["@graph"] as Record<string, unknown>[];
    return {
      doc,
      apps: graph.filter((n) => n["@type"] === "MobileApplication"),
    };
  }

  it("coming soon: Android node only, no Smart App Banner", async () => {
    const { doc, apps } = await render("en", "");
    expect(doc.querySelector('meta[name="apple-itunes-app"]')).toBeNull();
    expect(apps).toEqual([
      {
        "@type": "MobileApplication",
        name: "Vox Quieta",
        operatingSystem: "Android",
        applicationCategory: "LifestyleApplication",
        offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
        installUrl:
          "https://play.google.com/store/apps/details?id=org.voxquieta",
      },
    ]);
  });

  it("live: Smart App Banner and an iOS node", async () => {
    const { doc, apps } = await render("en", LIVE);
    expect(
      doc
        .querySelector('meta[name="apple-itunes-app"]')
        ?.getAttribute("content"),
    ).toBe("app-id=1234567890");
    expect(apps.map((n) => n.operatingSystem)).toEqual([
      "Android",
      "iOS, iPadOS",
    ]);
    expect(apps[1].installUrl).toBe(LIVE);
  });

  it("renders Arabic right-to-left", async () => {
    const { doc } = await render("ar", "");
    expect(doc.documentElement.getAttribute("dir")).toBe("rtl");
  });
});
