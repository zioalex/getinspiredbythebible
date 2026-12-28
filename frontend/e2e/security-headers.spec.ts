/**
 * BITB-485: browser security headers, and the app working under an enforced
 * Content-Security-Policy.
 *
 * The header tests run against any production build. The other tests need a server built with
 * CSP_ENFORCE=true (as in CI) and are skipped otherwise; see e2e/README.md. The chat backend
 * and Turnstile are mocked with `page.route`, as in read-aloud.spec.ts.
 */
import { test, expect, type Page, type Route } from "@playwright/test";

const TURNSTILE = "https://challenges.cloudflare.com";
const OUTSIDE = "https://outside.example.test";
const API_ORIGIN =
  /^https?:\/\/(localhost|127\.0\.0\.1)(:8000\/|:3000\/e2e-api\/)/;
const API_PREFIX = /^\/e2e-api(?=\/)/;
const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "*",
  "access-control-allow-methods": "GET,POST,OPTIONS",
};
const ANSWER = `God is close to the brokenhearted. ![a dove](${OUTSIDE}/dove.png)`;

// Stands in for Cloudflare's api.js: renders an iframe from the same origin and hands out a
// token, which is what the policy has to allow.
const TURNSTILE_STUB = `
  (() => {
    let options;
    window.turnstile = {
      render(container, opts) {
        options = opts;
        const frame = document.createElement("iframe");
        frame.src = "${TURNSTILE}/e2e-frame";
        container.appendChild(frame);
        setTimeout(() => options.callback("e2e-token"), 0);
        return "e2e-widget";
      },
      reset() { setTimeout(() => options.callback("e2e-token"), 0); },
      remove() {},
    };
  })();
`;

function json(route: Route, body: unknown) {
  return route.fulfill({
    status: 200,
    headers: CORS,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

/** Mocks the backend and Turnstile; returns the tokens sent with the chat requests. */
async function mockServices(page: Page) {
  const tokens: (string | undefined)[] = [];
  await page.route(`${TURNSTILE}/**`, (route) => {
    const path = new URL(route.request().url()).pathname;
    return path.endsWith("/api.js")
      ? route.fulfill({
          contentType: "application/javascript",
          body: TURNSTILE_STUB,
        })
      : route.fulfill({
          contentType: "text/html",
          body: "<!doctype html><body>e2e frame</body>",
        });
  });
  await page.route(API_ORIGIN, async (route) => {
    const request = route.request();
    if (request.method() === "OPTIONS") {
      return route.fulfill({ status: 204, headers: CORS });
    }
    const pathname = new URL(request.url()).pathname.replace(API_PREFIX, "");
    if (pathname === "/config") {
      return json(route, {
        chat: { max_message_length: 2000, session_max_requests: 100 },
        security: {
          turnstile_enabled: true,
          turnstile_site_key: "e2e-site-key",
        },
        features: { tts_enabled: true },
      });
    }
    if (pathname.startsWith("/health")) return json(route, { status: "ok" });
    if (pathname === "/api/v1/chat/stream") {
      tokens.push(request.headers()["x-turnstile-token"]);
      const chunks = [
        {
          type: "metadata",
          message_id: "e2e-answer",
          scripture_context: { verses: [] },
          provider: "mock",
          model: "mock",
        },
        { type: "content", content: ANSWER },
        { type: "completion", verses_cited: [], resolved_verses: [] },
      ];
      return route.fulfill({
        status: 200,
        headers: { ...CORS, "cache-control": "no-cache" },
        contentType: "text/event-stream",
        body:
          chunks.map((c) => `data: ${JSON.stringify(c)}\n\n`).join("") +
          "data: [DONE]\n\n",
      });
    }
    if (pathname === "/api/v1/scripture/translations") {
      return json(route, { translations: [] });
    }
    if (pathname === "/api/v1/scripture/book-names") {
      return json(route, { localized_to_english: {}, multi_word_names: [] });
    }
    return json(route, {});
  });
  return tokens;
}

/** Records CSP violations of the page from its first script on. */
async function recordViolations(page: Page) {
  await page.addInitScript(() => {
    const store: string[] = [];
    Object.assign(window, { __cspViolations: store });
    document.addEventListener("securitypolicyviolation", (e) => {
      store.push(`${e.violatedDirective} ${e.blockedURI}`);
    });
    // The first-visit intro modal would cover the page.
    try {
      localStorage.setItem("vq:aboutIntroSeen", "1");
    } catch {
      // storage blocked: nothing to seed
    }
  });
}

function violations(page: Page): Promise<string[]> {
  return page.evaluate(
    () => (window as unknown as { __cspViolations: string[] }).__cspViolations,
  );
}

test.describe("response headers", () => {
  const PAGES = [
    { path: "/en", status: 200, dir: "ltr" },
    { path: "/ar", status: 200, dir: "rtl" },
    { path: "/hi", status: 200, dir: "ltr" },
    // The 404 shell's server HTML has no reliable lang/dir (BITB-324).
    { path: "/en/no-such-page", status: 404, dir: null },
  ];

  for (const { path, status, dir } of PAGES) {
    test(`are sent on ${path}`, async ({ page }) => {
      const response = await page.goto(path);
      expect(response!.status()).toBe(status);
      if (dir) {
        await expect(page.locator("html")).toHaveAttribute("dir", dir);
      }
      const headers = response!.headers();
      expect(headers["x-content-type-options"]).toBe("nosniff");
      expect(headers["referrer-policy"]).toBe(
        "strict-origin-when-cross-origin",
      );
      expect(headers["strict-transport-security"]).toBe("max-age=86400");
      expect(headers["x-frame-options"]).toBe("DENY");

      const enforced = headers["content-security-policy"];
      expect(enforced).toContain("frame-ancestors 'none'");
      const reportOnly = headers["content-security-policy-report-only"];
      // Either the full policy is enforced, or it is the report-only one.
      const full = reportOnly ?? enforced;
      expect(full).toContain("default-src 'self'");
      expect(full).toContain(TURNSTILE);
      if (reportOnly) expect(enforced).not.toContain("default-src");
    });
  }
});

test.describe("with the policy enforced", () => {
  test.beforeEach(async ({ page, request }) => {
    const headers = (await request.get("/en")).headers();
    test.skip(
      !headers["content-security-policy"]?.includes("default-src"),
      "server was not built with CSP_ENFORCE=true",
    );
    await recordViolations(page);
  });

  test.describe("mocked chat", () => {
    test.use({
      serviceWorkers: "block",
      permissions: ["clipboard-read", "clipboard-write"],
    });

    test("chat, Turnstile and sharing work without violations", async ({
      page,
    }) => {
      const tokens = await mockServices(page);
      await page.goto("/en");
      await expect(
        page.frameLocator(`iframe[src^="${TURNSTILE}"]`).locator("body"),
      ).toHaveText("e2e frame");

      await page
        .getByPlaceholder(/Share what's on your heart/i)
        .fill("How can I find peace today?");
      const submit = page.locator('form button[type="submit"]');
      await expect(submit).toBeEnabled({ timeout: 10_000 });
      await submit.click();

      const answer = page.getByTestId("assistant-message").last();
      await expect(answer).toContainText("God is close to the brokenhearted");
      await expect(answer).toContainText("a dove");
      await expect(answer.locator("img")).toHaveCount(0);
      expect(tokens).toEqual(["e2e-token"]);

      await page.getByRole("button", { name: "Share", exact: true }).click();
      await page.getByRole("button", { name: "Copy to clipboard" }).click();
      await expect(page.getByRole("button", { name: "Copied!" })).toBeVisible();

      expect(await violations(page)).toEqual([]);
    });

    test("an image from an outside host is blocked", async ({ page }) => {
      await mockServices(page);
      let requests = 0;
      await page.route(`${OUTSIDE}/**`, (route) => {
        requests += 1;
        return route.abort();
      });
      await page.goto("/en");

      await page.evaluate((src) => {
        const image = document.createElement("img");
        image.src = src;
        document.body.appendChild(image);
      }, `${OUTSIDE}/dove.png`);

      await expect
        .poll(() => violations(page))
        .toContainEqual(`img-src ${OUTSIDE}/dove.png`);
      expect(requests).toBe(0);
    });
  });

  test("the service worker registers", async ({ page }) => {
    await page.goto("/en");
    const script = await page.evaluate(async () => {
      const registration = await navigator.serviceWorker.ready;
      return registration.active?.scriptURL;
    });
    expect(script).toContain("/sw.js");
    expect(await violations(page)).toEqual([]);
  });
});
