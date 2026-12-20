import { SITE_URL } from "@/lib/seo";

/** Escape `<` so a value can never close the surrounding <script> element. */
export function safeJsonLd(value: unknown): string {
  return JSON.stringify(value).replace(/</g, "\\u003c");
}

interface Crumb {
  name: string;
  path: string;
}

function breadcrumbList(locale: string, crumbs: Crumb[]) {
  return {
    "@type": "BreadcrumbList",
    itemListElement: crumbs.map((crumb, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name: crumb.name,
      item: `${SITE_URL}/${locale}${crumb.path}`,
    })),
  };
}

/** BreadcrumbList for the topics index (Home > Topics). */
export function topicsIndexJsonLd(
  locale: string,
  names: { home: string; topics: string },
): string {
  return safeJsonLd({
    "@context": "https://schema.org",
    "@graph": [
      breadcrumbList(locale, [
        { name: names.home, path: "" },
        { name: names.topics, path: "/topics" },
      ]),
    ],
  });
}

/**
 * BreadcrumbList (Home > Topics > Topic) + ItemList with one ListItem per verse
 * (its localized reference as `name`). No FAQPage: the pages carry no Q&A.
 */
export function topicJsonLd({
  locale,
  slug,
  names,
  topicName,
  references,
}: {
  locale: string;
  slug: string;
  names: { home: string; topics: string };
  topicName: string;
  references: string[];
}): string {
  return safeJsonLd({
    "@context": "https://schema.org",
    "@graph": [
      breadcrumbList(locale, [
        { name: names.home, path: "" },
        { name: names.topics, path: "/topics" },
        { name: topicName, path: `/topics/${slug}` },
      ]),
      {
        "@type": "ItemList",
        name: topicName,
        numberOfItems: references.length,
        itemListElement: references.map((reference, index) => ({
          "@type": "ListItem",
          position: index + 1,
          name: reference,
        })),
      },
    ],
  });
}
