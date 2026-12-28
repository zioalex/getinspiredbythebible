import { describe, it, expect } from "vitest";

const { buildSecurityHeaders } = require("../../securityHeaders");

type Env = Record<string, string | undefined>;

function headers(env: Env): Record<string, string> {
  return Object.fromEntries(
    buildSecurityHeaders(env).map((h: { key: string; value: string }) => [
      h.key,
      h.value,
    ]),
  );
}

function directive(policy: string, name: string): string[] {
  const found = policy.split("; ").find((d) => d.split(" ")[0] === name);
  return found ? found.split(" ").slice(1) : [];
}

const PROD: Env = {
  NODE_ENV: "production",
  NEXT_PUBLIC_API_URL: "https://api.example.test/base/path",
};
const CORE = "frame-ancestors 'none'; base-uri 'self'; object-src 'none'";

describe("security headers (BITB-485)", () => {
  it("always sends the basic headers", () => {
    for (const env of [PROD, { ...PROD, CSP_ENFORCE: "true" }]) {
      const h = headers(env);
      expect(h["X-Content-Type-Options"]).toBe("nosniff");
      expect(h["Referrer-Policy"]).toBe("strict-origin-when-cross-origin");
      expect(h["Strict-Transport-Security"]).toBe("max-age=86400");
      expect(h["X-Frame-Options"]).toBe("DENY");
    }
  });

  it("by default enforces only the core directives and reports the full policy", () => {
    const h = headers(PROD);
    expect(h["Content-Security-Policy"]).toBe(CORE);
    const full = h["Content-Security-Policy-Report-Only"];
    expect(directive(full, "default-src")).toEqual(["'self'"]);
    expect(full).toContain(CORE);
  });

  it("enforces the full policy with CSP_ENFORCE=true and sends no report-only header", () => {
    const h = headers({ ...PROD, CSP_ENFORCE: "true" });
    expect(h["Content-Security-Policy-Report-Only"]).toBeUndefined();
    const full = h["Content-Security-Policy"];
    expect(full).toBe(headers(PROD)["Content-Security-Policy-Report-Only"]);
    expect(full).toContain(CORE);
    expect(directive(full, "frame-src")).toEqual([
      "https://challenges.cloudflare.com",
    ]);
    expect(directive(full, "img-src")).toEqual(["'self'", "data:", "blob:"]);
  });

  it("allows the API origin and Turnstile to be reached", () => {
    const full = headers(PROD)["Content-Security-Policy-Report-Only"];
    expect(directive(full, "connect-src")).toEqual([
      "'self'",
      "https://api.example.test",
      "https://challenges.cloudflare.com",
    ]);
    expect(directive(full, "script-src")).toContain(
      "https://challenges.cloudflare.com",
    );
  });

  it("falls back to the local API like src/lib/api.ts", () => {
    const full = headers({})["Content-Security-Policy-Report-Only"];
    expect(directive(full, "connect-src")).toContain("http://localhost:8000");
  });

  it.each(["not a url", "", "/relative-api", "javascript:alert(1)"])(
    "leaves out an unusable API URL (%j)",
    (value) => {
      const full = headers({ NEXT_PUBLIC_API_URL: value })[
        "Content-Security-Policy-Report-Only"
      ];
      expect(directive(full, "connect-src")).toEqual([
        "'self'",
        "https://challenges.cloudflare.com",
      ]);
    },
  );

  it("allows eval only in development", () => {
    const script = (env: Env) =>
      directive(
        headers(env)["Content-Security-Policy-Report-Only"],
        "script-src",
      );
    expect(script({ NODE_ENV: "development" })).toContain("'unsafe-eval'");
    expect(script(PROD)).not.toContain("'unsafe-eval'");
  });
});
