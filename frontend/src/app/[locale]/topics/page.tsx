import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ArrowLeft } from "lucide-react";
import { Link } from "@/i18n/navigation";
import { routing } from "@/i18n/routing";
import { getOgImageAlt } from "@/lib/ogImage";
import { pageMetadata } from "@/lib/seo";
import { TOPIC_SLUGS } from "@/lib/topics";
import { topicsIndexJsonLd } from "@/lib/topicsJsonLd";

export function generateStaticParams() {
  return routing.locales.map((locale) => ({ locale }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "Topics.index" });

  return pageMetadata({
    locale,
    path: "/topics",
    title: t("metaTitle"),
    description: t("metaDescription"),
    ogImageAlt: await getOgImageAlt(locale),
  });
}

export default async function TopicsIndexPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);

  const t = await getTranslations({ locale, namespace: "Topics" });
  const jsonLd = topicsIndexJsonLd(locale, {
    home: t("breadcrumbHome"),
    topics: t("breadcrumbTopics"),
  });

  return (
    <main className="max-w-3xl mx-auto px-4 py-12">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: jsonLd }}
      />
      <Link
        href="/"
        className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-primary-700 transition-colors mb-8"
      >
        <ArrowLeft className="w-4 h-4 rtl:rotate-180" aria-hidden="true" />
        {t("breadcrumbHome")}
      </Link>

      <h1 className="text-3xl font-bold text-primary-900 mb-4">
        {t("index.h1")}
      </h1>
      <p className="text-lg text-gray-700 mb-10 leading-relaxed">
        {t("index.intro")}
      </p>

      <ul className="grid gap-3 sm:grid-cols-2">
        {TOPIC_SLUGS.map((slug) => (
          <li key={slug}>
            <Link
              href={`/topics/${slug}`}
              className="block rounded-lg border border-gray-200 bg-white px-4 py-3 text-primary-800 hover:border-primary-400 hover:text-primary-700 transition-colors"
            >
              {t(`topics.${slug}.name`)}
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
