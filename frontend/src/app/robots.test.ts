import { describe, it, expect } from "vitest";
import robots from "./robots";
import sitemap from "./sitemap";

describe("robots", () => {
  it("keeps the allow-all rule and the sitemap pointer", () => {
    const r = robots();
    const rules = Array.isArray(r.rules) ? r.rules[0] : r.rules;
    expect(rules.userAgent).toBe("*");
    expect(rules.allow).toBe("/");
    expect(r.sitemap).toMatch(/\/sitemap\.xml$/);
  });

  it("disallows the internal probe page directory (BITB-424)", () => {
    const r = robots();
    const rules = Array.isArray(r.rules) ? r.rules[0] : r.rules;
    expect(rules.disallow).toContain("/ios-probe/");
  });

  it("does not list the probe page in the sitemap", () => {
    expect(sitemap().some((e) => e.url.includes("ios-probe"))).toBe(false);
  });
});
