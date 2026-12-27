import { vi } from "vitest";
import IntlMessageFormat from "intl-messageformat";

const LOCALES = [
  "en",
  "it",
  "de",
  "es",
  "fr",
  "pt",
  "ar",
  "ru",
  "zh",
  "hi",
  "ko",
];

/** All 11 catalogs, loaded once (tests mock next-intl/server with these). */
export const catalogs: Record<string, Record<string, unknown>> = {};
export async function loadCatalogs() {
  for (const locale of LOCALES) {
    catalogs[locale] = (await import(`../../messages/${locale}.json`)).default;
  }
}

function lookup(obj: unknown, path: string): unknown {
  return path
    .split(".")
    .reduce<unknown>(
      (acc, key) =>
        acc && typeof acc === "object"
          ? (acc as Record<string, unknown>)[key]
          : undefined,
      obj,
    );
}

/** A faithful stand-in for next-intl/server's getTranslations (real ICU formatting). */
export async function fakeGetTranslations({
  locale,
  namespace,
}: {
  locale: string;
  namespace: string;
}) {
  return (key: string, values?: Record<string, string | number>) => {
    const raw = lookup(catalogs[locale], `${namespace}.${key}`);
    if (typeof raw !== "string") {
      throw new Error(`Missing message ${namespace}.${key} [${locale}]`);
    }
    return new IntlMessageFormat(raw, locale).format(values) as string;
  };
}

export const notFoundMock = vi.fn(() => {
  throw new Error("NEXT_NOT_FOUND");
});

export function readJsonLd(container: HTMLElement) {
  const scripts = container.querySelectorAll(
    'script[type="application/ld+json"]',
  );
  return Array.from(scripts).map((s) => JSON.parse(s.textContent ?? ""));
}
