import { describe, it, expect, vi } from "vitest";
const Core = require("../../public/ios-probe/probe-core.js");

type Res = { status: number; text: () => Promise<string> };

function makeHarness(opts: {
  statuses: number[];
  tokens?: (string | null)[];
  hasError?: boolean;
  tokenAfterMs?: number | null;
}) {
  let clock = 0;
  let token: string | null = opts.tokens?.[0] ?? null;
  const queue = [...(opts.tokens ?? [])];
  const calls: { url: string; init: RequestInit }[] = [];
  const statuses = [...opts.statuses];
  const events: string[] = [];
  const deps = {
    fetch: vi.fn(async (url: string, init: RequestInit): Promise<Res> => {
      calls.push({ url, init });
      return {
        status: statuses.shift() ?? 200,
        text: async () => "body",
      };
    }),
    sleep: async (ms: number) => {
      clock += ms;
      if (opts.tokenAfterMs != null && clock >= opts.tokenAfterMs && !token) {
        token = "fresh-token-from-widget-123456";
      }
    },
    now: () => clock,
    getToken: () => token,
    hasError: () => !!opts.hasError,
    consumeToken: () => {
      events.push("consume");
      token = null;
    },
    resetWidget: () => {
      events.push("reset");
      queue.shift();
      if (queue.length && opts.tokenAfterMs == null) token = queue[0];
    },
    log: vi.fn(),
  };
  return { deps, calls, events, clock: () => clock };
}

const hdr = (c: { init: RequestInit }) =>
  (c.init.headers as Record<string, string>)["X-Turnstile-Token"];

describe("probe-core interceptor", () => {
  it("attaches the token on POST and consumes it", async () => {
    const h = makeHarness({ statuses: [422], tokens: ["tok-AAAAAAAAAAAA"] });
    const r = await Core.createInterceptor(h.deps).send("POST", "x://a", "{}");
    expect(r.status).toBe(422);
    expect(hdr(h.calls[0])).toBe("tok-AAAAAAAAAAAA");
    expect(h.events).toEqual(["consume", "reset"]);
    expect(r.retries).toBe(0);
  });

  it("does not touch GET: no header, no wait, no consume", async () => {
    const h = makeHarness({ statuses: [200], tokens: ["tok-AAAAAAAAAAAA"] });
    const r = await Core.createInterceptor(h.deps).send("GET", "x://a");
    expect(hdr(h.calls[0])).toBeUndefined();
    expect(h.events).toEqual([]);
    expect(h.clock()).toBe(0);
    expect(r.sentWithoutToken).toBe(true);
  });

  it("consumes on every attached request regardless of status", async () => {
    for (const status of [200, 422, 500]) {
      const h = makeHarness({
        statuses: [status],
        tokens: ["tok-BBBBBBBBBBBB"],
      });
      await Core.createInterceptor(h.deps).send("POST", "x://a", "{}");
      expect(h.events).toContain("consume");
    }
  });

  it("on 403: resets, waits, retries exactly once with the fresh token", async () => {
    const h = makeHarness({
      statuses: [403, 422],
      tokens: ["stale-token-0001"],
      tokenAfterMs: 1500,
    });
    const r = await Core.createInterceptor(h.deps).send("POST", "x://a", "{}");
    expect(h.calls).toHaveLength(2);
    expect(hdr(h.calls[0])).toBe("stale-token-0001");
    expect(hdr(h.calls[1])).toBe("fresh-token-from-widget-123456");
    expect(r.retries).toBe(1);
    expect(r.firstStatus).toBe(403);
    expect(r.status).toBe(422);
  });

  it("a second 403 surfaces without a second retry", async () => {
    const h = makeHarness({
      statuses: [403, 403, 200],
      tokens: ["stale-token-0001"],
      tokenAfterMs: 500,
    });
    const r = await Core.createInterceptor(h.deps).send("POST", "x://a", "{}");
    expect(h.calls).toHaveLength(2);
    expect(r.status).toBe(403);
    expect(r.retries).toBe(1);
  });

  it("retry:false surfaces a 403 with no reset-and-retry", async () => {
    const h = makeHarness({ statuses: [403], tokens: ["spent-token-0001"] });
    const r = await Core.createInterceptor(h.deps).send("POST", "x://a", "{}", {
      forceToken: "spent-token-0001",
      consume: false,
      retry: false,
    });
    expect(h.calls).toHaveLength(1);
    expect(r.retries).toBe(0);
    expect(h.events).toEqual([]);
  });

  it("times out failing open: 5s then 8s waits, no token sent, no hang", async () => {
    const h = makeHarness({ statuses: [403, 403], tokens: [] });
    const r = await Core.createInterceptor(h.deps).send("POST", "x://a", "{}");
    expect(h.calls).toHaveLength(2);
    expect(hdr(h.calls[0])).toBeUndefined();
    expect(hdr(h.calls[1])).toBeUndefined();
    expect(h.clock()).toBeGreaterThanOrEqual(13000);
    expect(h.clock()).toBeLessThan(13500);
    expect(r.sentWithoutToken).toBe(true);
    expect(r.retries).toBe(1);
    expect(r.status).toBe(403);
  });

  it("hasError skips the initial wait but not the retry wait", async () => {
    const h = makeHarness({ statuses: [403, 403], tokens: [], hasError: true });
    const api = Core.createInterceptor(h.deps);
    const t0 = h.clock();
    await api.awaitTokenOrNull();
    expect(h.clock() - t0).toBe(0);
    await api.send("POST", "x://a", "{}");
    expect(h.clock()).toBeGreaterThanOrEqual(8000);
    expect(h.clock()).toBeLessThan(8500);
  });

  it("never logs a full token", async () => {
    const full = "SECRETTOKEN-0123456789-abcdefghijklmnop";
    const h = makeHarness({ statuses: [422], tokens: [full] });
    await Core.createInterceptor(h.deps).send("POST", "x://a", "{}");
    const all = h.deps.log.mock.calls
      .map((c: unknown[]) => String(c[0]))
      .join("\n");
    expect(all).not.toContain(full);
    expect(all).toContain("SECRETTO");
  });
});

describe("probe-core helpers", () => {
  it("truncateToken keeps 8 chars plus length", () => {
    const t = "abcdefghijklmnopqrstuvwxyz";
    const out = Core.truncateToken(t);
    expect(out).toContain("abcdefgh");
    expect(out).toContain("26");
    expect(out).not.toContain("abcdefghi");
    expect(Core.truncateToken(null)).toBe("(none)");
  });

  it("deriveApiBase prefixes the api label and drops www", () => {
    expect(Core.deriveApiBase("example.org", "", "https:")).toBe(
      "https://api.example.org",
    );
    expect(Core.deriveApiBase("www.example.org", "", "https:")).toBe(
      "https://api.example.org",
    );
    expect(Core.deriveApiBase("example.org", "8443", "https:")).toBe(
      "https://api.example.org:8443",
    );
    expect(Core.deriveApiBase("localhost", "3000", "http:")).toBe(
      "http://localhost:3000",
    );
  });

  const SAFARI =
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1";
  const WKWEBVIEW =
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148";
  const CHROME_IOS =
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/126.0 Mobile/15E148 Safari/604.1";

  it("detects iOS Safari as not embedded", () => {
    const e = Core.detectEnvironment({ userAgent: SAFARI });
    expect(e.isIOS).toBe(true);
    expect(e.hasSafariToken).toBe(true);
    expect(e.likelyEmbeddedWebView).toBe(false);
  });

  it("detects a bare WKWebView UA as embedded", () => {
    const e = Core.detectEnvironment({ userAgent: WKWEBVIEW });
    expect(e.isIOS).toBe(true);
    expect(e.hasSafariToken).toBe(false);
    expect(e.likelyEmbeddedWebView).toBe(true);
  });

  it("detects in-app browsers that keep the Safari token", () => {
    const e = Core.detectEnvironment({
      userAgent: SAFARI + " Instagram 330.0",
    });
    expect(e.likelyEmbeddedWebView).toBe(true);
  });

  it("treats iOS Chrome as a browser, and desktop as non-iOS", () => {
    expect(
      Core.detectEnvironment({ userAgent: CHROME_IOS }).likelyEmbeddedWebView,
    ).toBe(false);
    const d = Core.detectEnvironment({
      userAgent: "Mozilla/5.0 (X11; Linux x86_64) Chrome/120 Safari/537.36",
    });
    expect(d.isIOS).toBe(false);
    expect(d.likelyEmbeddedWebView).toBe(false);
  });
});
