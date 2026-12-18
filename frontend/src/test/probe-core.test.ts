import { describe, it, expect, vi } from "vitest";
const Core = require("../../public/ios-probe/probe-core.js");

type Res = { status: number; text: () => Promise<string> };

function makeHarness(opts: {
  statuses: number[];
  tokens?: (string | null)[];
  hasError?: boolean;
  errorAfterMs?: number;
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
    hasError: () =>
      !!opts.hasError ||
      (opts.errorAfterMs != null && clock >= opts.errorAfterMs),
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
    // consume+reset after the first attach; the 403 path does NOT burst a
    // second reset; consume+reset again after the retry.
    expect(h.events).toEqual(["consume", "reset", "consume", "reset"]);
    expect(h.calls[0].init.body).toBe("{}");
    expect(h.calls[1].init.body).toBe("{}");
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
    // No token was attached, so the 403 path must do the reset itself.
    expect(h.events).toEqual(["consume", "reset"]);
    expect(h.calls[0].init.body).toBe("{}");
    expect(r.firstWaitNote).toBeNull();
  });

  it("hasError turning true mid first wait stops the wait early", async () => {
    const h = makeHarness({
      statuses: [403, 403],
      tokens: [],
      errorAfterMs: 1000,
    });
    const api = Core.createInterceptor(h.deps);
    const t = await api.awaitTokenOrNull();
    expect(t).toBeNull();
    expect(h.clock()).toBeGreaterThanOrEqual(1000);
    expect(h.clock()).toBeLessThan(1500);
    const r = await Core.createInterceptor(
      makeHarness({ statuses: [403, 403], tokens: [], errorAfterMs: 1000 })
        .deps,
    ).send("POST", "x://a", "{}");
    expect(r.firstWaitNote).toMatch(/stopped early/);
  });

  it("reports the skipped first wait when the widget is already in error", async () => {
    const h = makeHarness({ statuses: [403, 403], tokens: [], hasError: true });
    const r = await Core.createInterceptor(h.deps).send("POST", "x://a", "{}");
    expect(r.firstWaitNote).toBe("widget in error, first wait skipped");
  });

  it("sends the body {} on POST", async () => {
    const h = makeHarness({ statuses: [422], tokens: ["tok-CCCCCCCCCCCC"] });
    await Core.createInterceptor(h.deps).send("POST", "x://a", "{}");
    expect(h.calls[0].init.body).toBe("{}");
    expect(h.calls[0].init.method).toBe("POST");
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

describe("detectEnvironment: Google app", () => {
  it("treats the Google app (GSA/) as an embedded web view", () => {
    const ua =
      "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 GSA/320.0 Mobile/15E148 Safari/604.1";
    expect(
      Core.detectEnvironment({ userAgent: ua }).likelyEmbeddedWebView,
    ).toBe(true);
  });
});

describe("isAllowedApiBase", () => {
  const ok = (c: string, host = "example.org", proto = "https:") =>
    Core.isAllowedApiBase(c, host, proto);

  it("allows exactly the derived API host and the page's own host", () => {
    expect(ok("https://api.example.org").ok).toBe(true);
    expect(ok("https://example.org").ok).toBe(true);
    expect(ok("https://API.Example.ORG").ok).toBe(true);
    expect(ok("https://api.example.org.").ok).toBe(true);
    expect(ok("https://api.example.org/anything").origin).toBe(
      "https://api.example.org",
    );
  });

  it("rejects any other subdomain, including nested ones", () => {
    for (const c of [
      "https://a.example.org",
      "https://a.b.example.org",
      "https://api.api.example.org",
      "https://staging.example.org",
    ]) {
      expect(ok(c).ok, c).toBe(false);
    }
  });

  it("requires the page port", () => {
    expect(ok("https://api.example.org:8443").ok).toBe(false);
    expect(
      Core.isAllowedApiBase(
        "https://api.example.org:8443",
        "example.org",
        "https:",
        "8443",
      ).ok,
    ).toBe(true);
    expect(
      Core.isAllowedApiBase(
        "https://api.example.org",
        "example.org",
        "https:",
        "8443",
      ).ok,
    ).toBe(false);
  });

  it("strips a leading www for the API host, but the page's own host stays www", () => {
    expect(ok("https://api.example.org", "www.example.org").ok).toBe(true);
    expect(ok("https://www.example.org", "www.example.org").ok).toBe(true);
    expect(ok("https://example.org", "www.example.org").ok).toBe(false);
    expect(ok("https://api.www.example.org", "www.example.org").ok).toBe(false);
  });

  it("rejects lookalikes and foreign hosts", () => {
    for (const c of [
      "https://evil-example.org",
      "https://example.org.evil.com",
      "https://evilexample.org",
      "https://example.com",
      "https://xn--exmple-cua.org",
      "https://exampIe.org",
    ]) {
      expect(ok(c).ok, c).toBe(false);
    }
  });

  it("rejects userinfo tricks", () => {
    expect(ok("https://example.org@evil.com").ok).toBe(false);
    expect(ok("https://user@api.example.org").ok).toBe(false);
    expect(ok("https://user:pw@api.example.org").ok).toBe(false);
    expect(ok("https://evil.com\\@api.example.org").ok).toBe(false);
  });

  it("rejects http on non-localhost, other schemes, IP literals, junk", () => {
    expect(ok("http://api.example.org").ok).toBe(false);
    expect(ok("ftp://api.example.org").ok).toBe(false);
    expect(ok("https://93.184.216.34").ok).toBe(false);
    expect(ok("https://[::1]").ok).toBe(false);
    expect(ok("not a url").ok).toBe(false);
    expect(ok("").ok).toBe(false);
    expect(ok("//api.example.org").ok).toBe(false);
  });

  it("allows localhost and 127.0.0.1 only when the page is on localhost over http", () => {
    expect(ok("http://localhost:8000", "localhost", "http:").ok).toBe(true);
    expect(ok("http://127.0.0.1:8000", "localhost", "http:").ok).toBe(true);
    expect(ok("http://localhost:8000", "127.0.0.1", "http:").ok).toBe(true);
    expect(ok("http://localhost:8000", "example.org").ok).toBe(false);
    expect(ok("http://127.0.0.1:8000", "example.org", "http:").ok).toBe(false);
    expect(ok("https://localhost", "example.org").ok).toBe(false);
  });

  it("on a localhost page still rejects foreign hosts", () => {
    expect(ok("https://example.org", "localhost", "http:").ok).toBe(false);
    expect(ok("http://evil.com", "localhost", "http:").ok).toBe(false);
  });

  it("gives a reason when rejecting", () => {
    expect(ok("https://evil.com").reason).toMatch(/derived API host/);
  });
});

describe("buildEndpoint", () => {
  it("joins an allowed base and a path", () => {
    const b = Core.buildEndpoint(
      "https://api.example.org",
      "/api/v1/chat",
      "example.org",
      "https:",
    );
    expect(b.ok).toBe(true);
    expect(b.url).toBe("https://api.example.org/api/v1/chat");
  });

  it("rejects a foreign base, a path without a slash, and origin-changing paths", () => {
    expect(
      Core.buildEndpoint("https://evil.com", "/x", "example.org", "https:").ok,
    ).toBe(false);
    expect(
      Core.buildEndpoint(
        "https://api.example.org",
        "@evil.com/x",
        "example.org",
        "https:",
      ).ok,
    ).toBe(false);
    expect(
      Core.buildEndpoint(
        "https://api.example.org",
        "/\\evil.com",
        "example.org",
        "https:",
      ).url,
    ).not.toMatch(/^https:\/\/evil/);
  });
});

describe("evaluateSingleUse", () => {
  it("passes only when (a) passed and the re-send is 403", () => {
    expect(Core.evaluateSingleUse(true, 403).outcome).toBe("PASS");
  });
  it("fails when (a) passed and the re-send is accepted", () => {
    expect(Core.evaluateSingleUse(true, 422).outcome).toBe("FAIL");
  });
  it("is inconclusive when (a) did not pass, even on a 403", () => {
    const r = Core.evaluateSingleUse(false, 403);
    expect(r.outcome).toBe("INCONCLUSIVE");
    expect(r.detail).toMatch(/\(a\) did not pass/);
  });
});

describe("probe-core hardening", () => {
  it("sends every fetch with redirect error", async () => {
    const h = makeHarness({
      statuses: [403, 422],
      tokens: ["stale-token-0001"],
      tokenAfterMs: 500,
    });
    await Core.createInterceptor(h.deps).send("POST", "x://a", "{}");
    expect(h.calls).toHaveLength(2);
    for (const c of h.calls)
      expect((c.init as RequestInit).redirect).toBe("error");
    const g = makeHarness({ statuses: [200], tokens: [] });
    await Core.createInterceptor(g.deps).send("GET", "x://a");
    expect((g.calls[0].init as RequestInit).redirect).toBe("error");
  });

  it("a fetch that throws after attaching a managed token consumes and resets, then rethrows", async () => {
    const h = makeHarness({ statuses: [], tokens: ["tok-DDDDDDDDDDDD"] });
    h.deps.fetch.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const api = Core.createInterceptor(h.deps);
    await expect(api.send("POST", "x://a", "{}")).rejects.toThrow(
      "Failed to fetch",
    );
    expect(h.events).toEqual(["consume", "reset"]);
    // The spent token is gone: the next run waits for a fresh one and never re-sends it.
    expect(h.deps.getToken()).toBeNull();
    h.deps.fetch.mockResolvedValueOnce({ status: 403, text: async () => "" });
    h.deps.fetch.mockResolvedValueOnce({ status: 403, text: async () => "" });
    await api.send("POST", "x://a", "{}");
    for (const c of h.calls) expect(hdr(c)).not.toBe("tok-DDDDDDDDDDDD");
  });

  it("a throw on the retry fetch also consumes and resets the fresh token", async () => {
    const h = makeHarness({
      statuses: [403],
      tokens: ["stale-token-0001"],
      tokenAfterMs: 500,
    });
    h.deps.fetch.mockImplementationOnce(async () => ({
      status: 403,
      text: async () => "",
    }));
    h.deps.fetch.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(
      Core.createInterceptor(h.deps).send("POST", "x://a", "{}"),
    ).rejects.toThrow();
    expect(h.events).toEqual(["consume", "reset", "consume", "reset"]);
  });

  it("a forced token does not touch the manager before the 403, which resets once", async () => {
    const h = makeHarness({
      statuses: [403, 422],
      tokens: ["real-token-00001"],
      tokenAfterMs: 500,
    });
    const r = await Core.createInterceptor(h.deps).send("POST", "x://a", "{}", {
      forceToken: "STALE-TOKEN-FORCED-403-PROBE",
    });
    expect(hdr(h.calls[0])).toBe("STALE-TOKEN-FORCED-403-PROBE");
    // 403 path: consume+reset once; retry: consume+reset. No burst.
    expect(h.events).toEqual(["consume", "reset", "consume", "reset"]);
    expect(r.retries).toBe(1);
    expect(r.status).toBe(422);
  });

  it("a forced token that throws leaves the manager untouched", async () => {
    const h = makeHarness({ statuses: [], tokens: ["real-token-00001"] });
    h.deps.fetch.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(
      Core.createInterceptor(h.deps).send("POST", "x://a", "{}", {
        forceToken: "STALE-X-0000000",
      }),
    ).rejects.toThrow();
    expect(h.events).toEqual([]);
  });
});

describe("evaluateTimeout", () => {
  const base = {
    status: 403,
    sentWithoutToken: true,
    retries: 1,
    firstWaitNote: null,
  };
  it("passes for a ~13s fail-open", () => {
    expect(Core.evaluateTimeout(base, 13.1).outcome).toBe("PASS");
  });
  it("fails when too fast or with a token", () => {
    expect(Core.evaluateTimeout(base, 3).outcome).toBe("FAIL");
    expect(
      Core.evaluateTimeout({ ...base, sentWithoutToken: false }, 13).outcome,
    ).toBe("FAIL");
    expect(Core.evaluateTimeout({ ...base, status: 200 }, 13).outcome).toBe(
      "FAIL",
    );
  });
  it("is INCONCLUSIVE with the note when the first wait was skipped", () => {
    const r = Core.evaluateTimeout(
      { ...base, firstWaitNote: "widget in error, first wait skipped" },
      8,
    );
    expect(r.outcome).toBe("INCONCLUSIVE");
    expect(r.detail).toContain("widget in error, first wait skipped");
  });
});
