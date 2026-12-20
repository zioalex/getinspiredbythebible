import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ArrowLeft, MessageCircle } from "lucide-react";
import { Link } from "@/i18n/navigation";
import { getOgImageAlt } from "@/lib/ogImage";
import { pageMetadata } from "@/lib/seo";
import { TOPIC_SLUGS, fetchTopicVerses, isTopicSlug } from "@/lib/topics";
import { topicJsonLd } from "@/lib/topicsJsonLd";

// BITB-301: on-demand ISR. The Docker build has no API access, so no topic page
// is pre-rendered; the first request renders it and the result is cached for a
// day. If the scripture fetch throws, Next keeps serving the last good page.
export function generateStaticParams() {
  return [];
}
export const dynamicParams = true;
// Must be a literal (Next analyses it statically); the page test pins it to
// TOPIC_REVALIDATE_SECONDS, which the scripture fetches use.
export const revalidate = 86400;

type Params = Promise<{ locale: string; slug: string }>;

export async function generateMetadata({
  params,
}: {
  params: Params;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  if (!isTopicSlug(slug)) notFound();
  const t = await getTranslations({ locale, namespace: "Topics.topics" });

  return pageMetadata({
    locale,
    path: `/topics/${slug}`,
    title: t(`${slug}.h1`),
    description: t(`${slug}.metaDescription`),
    ogImageAlt: await getOgImageAlt(locale),
  });
}

export default async function TopicPage({ params }: { params: Params }) {
  const { locale, slug } = await params;
  // Unknown slug: 404 before any scripture fetch.
  if (!isTopicSlug(slug)) notFound();
  setRequestLocale(locale);

  const [t, { translation, verses }] = await Promise.all([
    getTranslations({ locale, namespace: "Topics" }),
    fetchTopicVerses(slug, locale),
  ]);

  const topicName = t(`topics.${slug}.name`);
  const h1 = t(`topics.${slug}.h1`);
  const prompt = t("talkPrompt", { topic: topicName });
  const jsonLd = topicJsonLd({
    locale,
    slug,
    names: { home: t("breadcrumbHome"), topics: t("breadcrumbTopics") },
    topicName: h1,
    references: verses.map((v) => v.reference),
  });

  return (
    <main className="max-w-3xl mx-auto px-4 py-12">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: jsonLd }}
      />
      <Link
        href="/topics"
        className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-primary-700 transition-colors mb-8"
      >
        <ArrowLeft className="w-4 h-4 rtl:rotate-180" aria-hidden="true" />
        {t("breadcrumbTopics")}
      </Link>

      <h1 className="text-3xl font-bold text-primary-900 mb-4">{h1}</h1>
      <p className="text-lg text-gray-700 mb-4 leading-relaxed">
        {t(`topics.${slug}.intro`)}
      </p>
      <p className="text-sm text-gray-500 mb-8">
        {t("translationLabel", { name: translation.name })}
      </p>

      <div className="space-y-6 mb-10">
        {verses.map((verse, index) => (
          <blockquote
            key={`${verse.reference}-${index}`}
            className="border-s-4 border-primary-300 ps-4 text-gray-800 leading-relaxed"
          >
            <p>{verse.text}</p>
            <cite className="mt-1 block text-sm not-italic text-gray-500">
              {verse.reference}
            </cite>
          </blockquote>
        ))}
      </div>

      <Link
        href={`/?prompt=${encodeURIComponent(prompt)}`}
        className="inline-flex items-center gap-2 rounded-lg bg-primary-600 px-5 py-3 text-white font-medium hover:bg-primary-700 transition-colors"
      >
        <MessageCircle className="w-4 h-4" aria-hidden="true" />
        {t("talkAboutThis")}
      </Link>

      <nav aria-label={t("otherTopics")} className="mt-12">
        <h2 className="text-lg font-semibold text-gray-800 mb-3">
          {t("otherTopics")}
        </h2>
        <ul className="flex flex-wrap gap-2">
          {TOPIC_SLUGS.filter((s) => s !== slug).map((s) => (
            <li key={s}>
              <Link
                href={`/topics/${s}`}
                className="inline-block rounded-full border border-gray-200 bg-white px-3 py-1 text-sm text-primary-800 hover:border-primary-400 transition-colors"
              >
                {t(`topics.${s}.name`)}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </main>
  );
}
