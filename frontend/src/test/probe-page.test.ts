import { describe, it, expect } from "vitest";
import { readFileSync } from "fs";
import { resolve } from "path";

const dir = resolve(__dirname, "../../public/ios-probe");
const html = readFileSync(resolve(dir, "turnstile-probe.html"), "utf8");
const glue = readFileSync(resolve(dir, "turnstile-probe.js"), "utf8");
const core = readFileSync(resolve(dir, "probe-core.js"), "utf8");
const turnstileTsx = readFileSync(
  resolve(__dirname, "../lib/turnstile.tsx"),
  "utf8",
);

describe("turnstile probe page (BITB-424)", () => {
  it("is noindex,nofollow and loads the core before the glue", () => {
    expect(html).toContain('<meta name="robots" content="noindex,nofollow"');
    expect(html.indexOf("probe-core.js")).toBeLessThan(
      html.indexOf("turnstile-probe.js"),
    );
  });

  it("has the four test buttons, run-all and both copy buttons", () => {
    for (const id of [
      "t-a",
      "t-b",
      "t-c",
      "t-d",
      "t-all",
      "copy-log",
      "copy-json",
    ]) {
      expect(html).toContain(`id="${id}"`);
    }
  });

  it("only references the Turnstile script source copied from the app", () => {
    const src = /script\.src = "([^"]+)"/.exec(turnstileTsx)![1];
    expect(html).toContain(src);
    const hosts =
      [html, glue, core].join("\n").match(/https?:\/\/[^\s"'<>)]+/g) ?? [];
    for (const h of hosts) expect(h.startsWith(src)).toBe(true);
  });

  it("uses no inline event handlers", () => {
    expect(html).not.toMatch(/\son[a-z]+\s*=/i);
    expect(html).toContain('id="turnstile-api"');
    expect(html).toContain('id="rerender"');
  });

  it("contains no key-looking string or analytics", () => {
    const all = [html, glue, core].join("\n");
    expect(all).not.toMatch(/0x4[A-Za-z0-9_-]{10,}/);
    expect(all).not.toMatch(/gtag|analytics|sessionStorage|document\.cookie/i);
  });
});
