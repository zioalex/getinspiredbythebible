import { describe, it, expect, vi, beforeEach } from "vitest";
import { readFileSync } from "fs";
import { resolve } from "path";

const dir = resolve(__dirname, "../../public/ios-probe");
const html = readFileSync(resolve(dir, "turnstile-probe.html"), "utf8");
const glue = readFileSync(resolve(dir, "turnstile-probe.js"), "utf8");
const Core = require("../../public/ios-probe/probe-core.js");

const FOREIGN = "https://foreign.invalid";

function loadPage(query = "") {
  const parsed = new DOMParser().parseFromString(html, "text/html");
  parsed.querySelectorAll("script").forEach((s) => s.remove());
  document.body.innerHTML = parsed.body.innerHTML;
  window.history.pushState({}, "", "/ios-probe/turnstile-probe.html" + query);
  (window as unknown as { ProbeCore: unknown }).ProbeCore = Core;
  new Function(glue)();
}

const el = (id: string) => document.getElementById(id) as HTMLInputElement;
let fetchMock: ReturnType<typeof vi.fn>;

beforeEach(() => {
  fetchMock = vi.fn(async () => ({
    status: 200,
    json: async () => ({ security: { turnstile_site_key: "test-key" } }),
    text: async () => "",
  }));
  vi.stubGlobal("fetch", fetchMock);
});

describe("probe page DOM behaviour (jsdom)", () => {
  it("a typed foreign API base sends no request and shows the reason", async () => {
    loadPage();
    fetchMock.mockClear();
    el("api").value = FOREIGN;
    el("t-a").click();
    await vi.waitFor(() =>
      expect(el("results").textContent).toContain("rejected, nothing sent"),
    );
    expect(fetchMock).not.toHaveBeenCalled();
    expect(el("api-error").textContent).toMatch(/rejected/);
  });

  it("a userinfo trick in the API field sends nothing", async () => {
    loadPage();
    fetchMock.mockClear();
    el("api").value = "http://localhost@foreign.invalid";
    el("t-c").click();
    await vi.waitFor(() =>
      expect(el("results").textContent).toContain("nothing sent"),
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("a path that changes the origin sends nothing", async () => {
    loadPage();
    fetchMock.mockClear();
    el("path").value = "@foreign.invalid/x";
    el("t-a").click();
    await vi.waitFor(() =>
      expect(el("results").textContent).toContain("nothing sent"),
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("a rejected ?api= lure shows in the banner and the config fetch never goes there", async () => {
    loadPage("?api=" + encodeURIComponent(FOREIGN));
    expect(el("api-error").textContent).toMatch(/override rejected/);
    expect(el("log").textContent).toMatch(/override rejected/);
    expect(el("api").value).not.toContain("foreign.invalid");
    for (const c of fetchMock.mock.calls) {
      expect(String(c[0])).not.toContain("foreign.invalid");
    }
  });

  it("editing the API field clears the stale override banner on the next check", async () => {
    loadPage("?api=" + encodeURIComponent(FOREIGN));
    expect(el("api-error").textContent).toMatch(/override rejected/);
    el("api").dispatchEvent(new Event("input"));
    el("t-a").click();
    await vi.waitFor(() => expect(el("api-error").textContent).toBe(""));
    expect(el("api-error").textContent).toBe("");
  });

  it("every page fetch uses redirect error", async () => {
    loadPage();
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    for (const c of fetchMock.mock.calls) {
      expect((c[1] as RequestInit).redirect).toBe("error");
    }
  });
});
