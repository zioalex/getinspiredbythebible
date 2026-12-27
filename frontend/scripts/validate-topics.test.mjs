import { describe, expect, it } from "vitest";
import {
  checkRef,
  chapterUrl,
  parseArgs,
  refKey,
  renderMarkdown,
  resolveRef,
  validateTopics,
} from "./validate-topics.mjs";

const API = "API_BASE"; // opaque placeholder: the helpers only concatenate it

function chapterBody(code, verses, extra = {}) {
  return {
    translation: code,
    localized_book: `L-${code}`,
    verses: verses.map((n) => ({
      verse: n,
      text: `${code} v${n}`,
      localized_book: `L-${code}`,
    })),
    ...extra,
  };
}

describe("parseArgs", () => {
  it("reads --api and --out in both spellings and trims trailing slashes", () => {
    expect(parseArgs(["--api", `${API}//`, "--out", "r.md"])).toEqual({
      api: API,
      out: "r.md",
    });
    expect(parseArgs([`--api=${API}`, "--out=r.md"]).out).toBe("r.md");
  });

  it("rejects missing or unknown arguments", () => {
    expect(() => parseArgs(["--out", "r.md"])).toThrow(/--api/);
    expect(() => parseArgs(["--api", API])).toThrow(/--out/);
    expect(() => parseArgs(["--api", API, "--out", "x", "--nope"])).toThrow(
      /Unknown/,
    );
  });
});

describe("refKey / resolveRef / chapterUrl", () => {
  const single = { book: "Psalms", chapter: 23, verseStart: 1, verseEnd: 1 };
  const range = { book: "1 John", chapter: 4, verseStart: 7, verseEnd: 8 };

  it("builds canonical keys", () => {
    expect(refKey(single)).toBe("Psalms 23:1");
    expect(refKey(range)).toBe("1 John 4:7-8");
  });

  it("applies overrides only for the matching translation", () => {
    const moved = { ...single, chapter: 22 };
    const overrides = { synodal: { "Psalms 23:1": moved } };
    expect(resolveRef(single, overrides, "synodal")).toBe(moved);
    expect(resolveRef(single, overrides, "web")).toBe(single);
    expect(resolveRef(single, undefined, "web")).toBe(single);
  });

  it("URL-encodes numbered books and the translation code", () => {
    expect(chapterUrl(API, "1 John", 4, "web")).toBe(
      `${API}/api/v1/scripture/chapter/1%20John/4?translation=web`,
    );
  });
});

describe("checkRef", () => {
  const ref = { book: "Philippians", chapter: 4, verseStart: 6, verseEnd: 7 };

  it("joins a verse range and reports the localized reference", () => {
    const r = checkRef(chapterBody("ita1927", [6, 7]), ref, "ita1927");
    expect(r).toMatchObject({
      ok: true,
      text: "ita1927 v6 ita1927 v7",
      localizedRef: "L-ita1927 4:6-7",
      missing: [],
    });
  });

  it("lists missing verses", () => {
    const r = checkRef(chapterBody("web", [6]), ref, "web");
    expect(r.ok).toBe(false);
    expect(r.missing).toEqual([7]);
  });

  it("treats blank text as missing", () => {
    const body = chapterBody("web", [6, 7]);
    body.verses[1].text = "   ";
    expect(checkRef(body, ref, "web").missing).toEqual([7]);
  });

  it("fails when the API answers in another translation", () => {
    const r = checkRef(chapterBody("kjv", [6, 7]), ref, "web");
    expect(r.ok).toBe(false);
    expect(r.error).toMatch(/expected "web"/);
  });
});

describe("validateTopics", () => {
  const topics = {
    anxiety: [{ book: "Psalms", chapter: 23, verseStart: 1, verseEnd: 1 }],
    peace: [{ book: "Psalms", chapter: 23, verseStart: 2, verseEnd: 2 }],
  };

  function makeFetch({ missing = {}, fail = {} } = {}) {
    const calls = [];
    const fetchJson = async (url) => {
      calls.push(url);
      if (url.endsWith("/translations")) {
        return { translations: [{ code: "web" }, { code: "synodal" }] };
      }
      const code = url.match(/translation=([^&]+)/)[1];
      if (fail[code]) throw new Error("HTTP 500");
      const verses = [1, 2, 3].filter(
        (n) => !(missing[code] ?? []).includes(n),
      );
      return chapterBody(code, verses);
    };
    return { fetchJson, calls };
  }

  it("checks every reference in every listed translation, one fetch per chapter", async () => {
    const { fetchJson, calls } = makeFetch();
    const { rows, failures, codes } = await validateTopics({
      api: API,
      topics,
      overrides: {},
      fetchJson,
    });
    expect(codes).toEqual(["web", "synodal"]);
    expect(rows).toHaveLength(4);
    expect(failures).toEqual([]);
    // 1 listing + 1 chapter per translation (Psalms 23 is shared by both topics).
    expect(calls).toHaveLength(3);
  });

  it("reports a missing verse as a failure", async () => {
    const { fetchJson } = makeFetch({ missing: { synodal: [2] } });
    const { failures } = await validateTopics({
      api: API,
      topics,
      overrides: {},
      fetchJson,
    });
    expect(failures).toEqual(["peace: Psalms 23:2 [synodal] verse(s) 2"]);
  });

  it("reports a failing chapter fetch instead of throwing", async () => {
    const { fetchJson } = makeFetch({ fail: { web: true } });
    const { failures } = await validateTopics({
      api: API,
      topics,
      overrides: {},
      fetchJson,
    });
    expect(failures).toHaveLength(2);
    expect(failures[0]).toContain("HTTP 500");
  });

  it("uses overrides when fetching for that translation", async () => {
    const { fetchJson, calls } = makeFetch();
    await validateTopics({
      api: API,
      topics,
      overrides: {
        synodal: {
          "Psalms 23:1": {
            book: "Psalms",
            chapter: 22,
            verseStart: 1,
            verseEnd: 1,
          },
        },
      },
      fetchJson,
    });
    expect(
      calls.some((u) => u.includes("/Psalms/22?translation=synodal")),
    ).toBe(true);
  });

  it("fails fast when the API lists no translations", async () => {
    await expect(
      validateTopics({
        api: API,
        topics,
        overrides: {},
        fetchJson: async () => ({ translations: [] }),
      }),
    ).rejects.toThrow(/no translations/);
  });
});

describe("renderMarkdown", () => {
  it("writes a table, flags Psalms rows, escapes pipes and lists failures", () => {
    const md = renderMarkdown(
      [
        {
          topic: "anxiety",
          reference: "Psalms 23:1",
          code: "web",
          localizedRef: "Psalms 23:1",
          text: "a | b",
          ok: true,
          problem: "",
        },
        {
          topic: "peace",
          reference: "John 14:27",
          code: "kjv",
          localizedRef: "",
          text: "",
          ok: false,
          problem: "verse(s) 27",
        },
      ],
      ["peace: John 14:27 [kjv] verse(s) 27"],
    );
    expect(md).toContain("| Topic | Reference | Translation |");
    expect(md).toContain("PSALMS ok");
    expect(md).toContain("a \\| b");
    expect(md).toContain("MISSING verse(s) 27");
    expect(md).toContain("## Failures");
    expect(md.endsWith("\n")).toBe(true);
  });
});
