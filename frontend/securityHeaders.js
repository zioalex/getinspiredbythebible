/**
 * Browser security headers for every web response (BITB-485), used by next.config.js.
 * Evaluated at build time, so NEXT_PUBLIC_API_URL and CSP_ENFORCE are build args.
 * See docs/SECURITY.md, "Browser security headers".
 */

const TURNSTILE_ORIGIN = "https://challenges.cloudflare.com";

/** Always enforced. Browsers ignore frame-ancestors in a report-only policy. */
const CORE_DIRECTIVES = [
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "object-src 'none'",
];

/** Origin of the API, or null when it cannot be an outside origin ('self' covers that). */
function apiOrigin(env) {
  // Same fallback as src/lib/api.ts.
  const value = env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:"
      ? url.origin
      : null;
  } catch {
    return null;
  }
}

function fullPolicy(env) {
  const api = apiOrigin(env);
  // Pages are static, so per-request nonces are not possible: Next.js inline
  // scripts need 'unsafe-inline'. 'unsafe-eval' is for the dev server only.
  const scripts = ["'self'", "'unsafe-inline'", TURNSTILE_ORIGIN];
  if (env.NODE_ENV === "development") scripts.push("'unsafe-eval'");
  return [
    "default-src 'self'",
    `script-src ${scripts.join(" ")}`,
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    ["connect-src 'self'", api, TURNSTILE_ORIGIN].filter(Boolean).join(" "),
    `frame-src ${TURNSTILE_ORIGIN}`,
    "worker-src 'self'",
    "manifest-src 'self'",
    "media-src 'self' blob:",
    "form-action 'self'",
    ...CORE_DIRECTIVES,
  ].join("; ");
}

function buildSecurityHeaders(env = process.env) {
  const headers = [
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    // One day at first, raised in BITB-525: browsers remember it, so a certificate problem would
    // lock visitors out for that long. No includeSubDomains or preload: they affect other hosts.
    { key: "Strict-Transport-Security", value: "max-age=86400" },
    { key: "X-Frame-Options", value: "DENY" },
  ];
  if (env.CSP_ENFORCE === "true") {
    headers.push({ key: "Content-Security-Policy", value: fullPolicy(env) });
  } else {
    headers.push(
      { key: "Content-Security-Policy", value: CORE_DIRECTIVES.join("; ") },
      { key: "Content-Security-Policy-Report-Only", value: fullPolicy(env) },
    );
  }
  return headers;
}

module.exports = { buildSecurityHeaders };
