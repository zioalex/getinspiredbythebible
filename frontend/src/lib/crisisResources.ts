import type { CrisisLine, CrisisResources } from "@/lib/api";

/**
 * BITB-433: turn whatever the `crisis_resources` SSE event carried into a card
 * payload that always renders. The server skips its markdown helpline text when
 * the client supports the card, so a missing / null / malformed payload must
 * still show the heading, the 112 hint and the answer (same as iOS).
 * Lossy per field: one bad field never discards the others.
 */

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function strOrNull(v: unknown): string | null {
  return typeof v === "string" ? v : null;
}

function normalizeLine(raw: unknown): CrisisLine | null {
  if (!isRecord(raw) || typeof raw.name !== "string") return null;
  return {
    name: raw.name,
    phone: strOrNull(raw.phone),
    sms: strOrNull(raw.sms),
    hours: strOrNull(raw.hours),
    url: strOrNull(raw.url),
    // Ops-only flag; kept when present so stored payloads round-trip unchanged.
    ...(typeof raw.verified === "boolean" ? { verified: raw.verified } : {}),
  };
}

export function normalizeCrisisResources(raw: unknown): CrisisResources {
  const r = isRecord(raw) ? raw : {};
  const kind =
    r.kind === "self_harm" || r.kind === "threat_to_others"
      ? r.kind
      : "self_harm";
  const emergency =
    isRecord(r.emergency) &&
    typeof r.emergency.number === "string" &&
    r.emergency.number.trim() !== ""
      ? { number: r.emergency.number }
      : null;
  const source = r.country_source;
  return {
    kind,
    country: strOrNull(r.country),
    country_source:
      source === "override" ||
      source === "ip" ||
      source === "locale" ||
      source === "language_default"
        ? source
        : "none",
    emergency,
    lines: Array.isArray(r.lines)
      ? r.lines.map(normalizeLine).filter((l): l is CrisisLine => l !== null)
      : [],
    international_url:
      typeof r.international_url === "string" ? r.international_url : "",
    available_countries: Array.isArray(r.available_countries)
      ? r.available_countries.filter((c): c is string => typeof c === "string")
      : [],
  };
}

/** The URL when it is a well-formed http(s) URL with a host, else null. */
export function usableWebUrl(raw: unknown): string | null {
  if (typeof raw !== "string") return null;
  const candidate = raw.trim();
  // URL() also accepts "https:example.org", which as an href would be a relative link.
  if (!/^https?:\/\//i.test(candidate)) return null;
  try {
    const url = new URL(candidate);
    if (url.protocol !== "http:" && url.protocol !== "https:") return null;
    return url.hostname !== "" ? candidate : null;
  } catch {
    return null;
  }
}
