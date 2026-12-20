import type { MetadataRoute } from "next";
import { routing } from "@/i18n/routing";
import { SITE_URL } from "@/lib/seo";
import { TOPIC_SLUGS } from "@/lib/topics";
import lastmod from "@/generated/lastmod.json";

// Routes that exist under every locale. Keep in sync with the app router and
// with SOURCES in scripts/generate-lastmod.mjs.
// `/tester` is intentionally omitted: the beta funnel is kept reachable by URL
// but no longer advertised to crawlers now that the official app is published.
// BITB-301: the topics index plus one landing page per curated topic.
const PATHS = [
  "",
  "/app",
  "/about",
  "/privacy",
  "/terms",
  "/changelog",
  "/topics",
  ...TOPIC_SLUGS.map((slug) => `/topics/${slug}`),
];

// path -> ISO date of the last git commit touching that page (generated at
// build time by scripts/generate-lastmod.mjs). A path with no entry gets no
// <lastmod> at all: an honest omission beats a fake "now" on every URL.
const LASTMOD = lastmod as Record<string, string | undefined>;

export default function sitemap(): MetadataRoute.Sitemap {
  return PATHS.flatMap((path) => {
    // Topic pages share the lastmod of the topic sources (pages + topics.json).
    const date =
      LASTMOD[path] ??
      (path.startsWith("/topics/") ? LASTMOD["/topics"] : undefined);
    return routing.locales.map((locale) => ({
      url: `${SITE_URL}/${locale}${path}`,
      ...(date ? { lastModified: new Date(date) } : {}),
      alternates: {
        languages: Object.fromEntries(
          routing.locales.map((l) => [l, `${SITE_URL}/${l}${path}`]),
        ),
      },
    }));
  });
}
