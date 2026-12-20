#!/usr/bin/env node
/**
 * Validates frontend/content/topics.json against a RUNNING backend (BITB-301).
 *
 * For every curated reference and every translation the backend lists
 * (GET /api/v1/scripture/translations), fetches the chapter and checks that each
 * verse of the reference exists with non-empty text. Writes a Markdown review
 * table (topic, reference, translation, localized reference, text) so a human can
 * compare the verses by meaning, in particular Psalms numbering: the Russian
 * Synodal text (and some others) numbers many Psalms one lower than the English
 * Bibles. If the API does not normalise that, add a per-translation entry to
 * `overrides` in topics.json (key = canonical English reference, e.g. "Psalms 23:1").
 *
 * Usage:
 *   node scripts/validate-topics.mjs --api <base-url> --out <review.md>
 *
 * Exits 1 when any verse is missing (or a chapter cannot be fetched), 0 when all
 * references resolve in all translations, 2 on bad arguments. Not part of CI
 * (it needs a live API with scripture loaded); see BITB-459 for a scheduled run.
 */

import { readFileSync, writeFileSync } from "fs";
import { resolve, dirname } from "path";
import { fileURLToPath } from "url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const TOPICS_PATH = resolve(__dirname, "../content/topics.json");

export function parseArgs(argv) {
  const args = { api: undefined, out: undefined };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--api") args.api = argv[++i];
    else if (a === "--out") args.out = argv[++i];
    else if (a.startsWith("--api=")) args.api = a.slice("--api=".length);
    else if (a.startsWith("--out=")) args.out = a.slice("--out=".length);
    else throw new Error(`Unknown argument: ${a}`);
  }
  if (!args.api) throw new Error("Missing --api <url>");
  if (!args.out) throw new Error("Missing --out <file>");
  args.api = args.api.replace(/\/+$/, "");
  return args;
}

/** Canonical English key, e.g. "Psalms 23:1" or "Philippians 4:6-7". */
export function refKey(ref) {
  const range = ref.verseEnd !== ref.verseStart ? `-${ref.verseEnd}` : "";
  return `${ref.book} ${ref.chapter}:${ref.verseStart}${range}`;
}

/** Apply `overrides[code][refKey]` when present. */
export function resolveRef(ref, overrides, code) {
  return overrides?.[code]?.[refKey(ref)] ?? ref;
}

/** URL of the chapter endpoint for one translation. */
export function chapterUrl(api, book, chapter, code) {
  return `${api}/api/v1/scripture/chapter/${encodeURIComponent(book)}/${chapter}?translation=${encodeURIComponent(code)}`;
}

/**
 * Check one reference against a chapter response body. Returns
 * `{ ok, text, localizedRef, missing }`; `missing` lists absent verse numbers.
 */
export function checkRef(body, ref, code) {
  if (!body || body.translation !== code) {
    return {
      ok: false,
      text: "",
      localizedRef: "",
      missing: [],
      error: `API returned translation "${body?.translation}", expected "${code}"`,
    };
  }
  const byNumber = new Map((body.verses ?? []).map((v) => [v.verse, v]));
  const parts = [];
  const missing = [];
  let localizedBook = body.localized_book ?? ref.book;
  for (let n = ref.verseStart; n <= ref.verseEnd; n++) {
    const verse = byNumber.get(n);
    if (!verse || !String(verse.text ?? "").trim()) {
      missing.push(n);
      continue;
    }
    if (n === ref.verseStart && verse.localized_book) {
      localizedBook = verse.localized_book;
    }
    parts.push(String(verse.text).trim());
  }
  const range = ref.verseEnd !== ref.verseStart ? `-${ref.verseEnd}` : "";
  return {
    ok: missing.length === 0,
    text: parts.join(" "),
    localizedRef: `${localizedBook} ${ref.chapter}:${ref.verseStart}${range}`,
    missing,
  };
}

function escapeCell(text) {
  return String(text).replace(/\|/g, "\\|").replace(/\s+/g, " ").trim();
}

/** Render the Markdown review table + a failure summary. */
export function renderMarkdown(rows, failures) {
  const lines = [
    "# Topic verse review (BITB-301)",
    "",
    `${rows.length} reference/translation pairs checked, ${failures.length} failed.`,
    "",
    "Psalms rows are flagged `PSALMS`: compare each translation against the English",
    "text by meaning. Different numbering (e.g. Russian Synodal) needs an entry in",
    "`overrides` in `content/topics.json`.",
    "",
    "| Topic | Reference | Translation | Localized reference | Status | Text |",
    "| --- | --- | --- | --- | --- | --- |",
  ];
  for (const row of rows) {
    const flag = row.reference.startsWith("Psalms ") ? "PSALMS " : "";
    const status = row.ok ? `${flag}ok` : `${flag}MISSING ${row.problem}`;
    lines.push(
      `| ${escapeCell(row.topic)} | ${escapeCell(row.reference)} | ${escapeCell(row.code)} | ${escapeCell(row.localizedRef)} | ${escapeCell(status)} | ${escapeCell(row.text)} |`,
    );
  }
  if (failures.length > 0) {
    lines.push("", "## Failures", "");
    for (const f of failures) lines.push(`- ${f}`);
  }
  return lines.join("\n") + "\n";
}

async function mapLimit(items, limit, fn) {
  const results = new Array(items.length);
  let next = 0;
  async function worker() {
    while (next < items.length) {
      const index = next++;
      results[index] = await fn(items[index], index);
    }
  }
  await Promise.all(
    Array.from({ length: Math.min(limit, items.length) }, worker),
  );
  return results;
}

/** Validate every topic reference in every translation. Pure of I/O except `fetchJson`. */
export async function validateTopics({ api, topics, overrides, fetchJson }) {
  const listing = await fetchJson(`${api}/api/v1/scripture/translations`);
  const codes = (listing?.translations ?? []).map((t) => t.code);
  if (codes.length === 0) throw new Error("The API listed no translations");

  const rows = [];
  const failures = [];
  for (const code of codes) {
    const wanted = [];
    for (const [topic, refs] of Object.entries(topics)) {
      for (const ref of refs) {
        wanted.push({ topic, ref, resolved: resolveRef(ref, overrides, code) });
      }
    }
    const chapters = [
      ...new Set(wanted.map((w) => `${w.resolved.book}|${w.resolved.chapter}`)),
    ];
    const bodies = new Map();
    await mapLimit(chapters, 6, async (key) => {
      const [book, chapter] = key.split("|");
      try {
        bodies.set(key, await fetchJson(chapterUrl(api, book, chapter, code)));
      } catch (error) {
        bodies.set(key, { error: String(error.message ?? error) });
      }
    });
    for (const { topic, ref, resolved } of wanted) {
      const body = bodies.get(`${resolved.book}|${resolved.chapter}`);
      const result = body?.error
        ? {
            ok: false,
            text: "",
            localizedRef: "",
            missing: [],
            error: body.error,
          }
        : checkRef(body, resolved, code);
      const problem = result.error
        ? result.error
        : result.missing.length
          ? `verse(s) ${result.missing.join(",")}`
          : "";
      const reference = refKey(ref);
      rows.push({
        topic,
        reference,
        code,
        localizedRef: result.localizedRef,
        text: result.text,
        ok: result.ok,
        problem,
      });
      if (!result.ok)
        failures.push(`${topic}: ${reference} [${code}] ${problem}`);
    }
  }
  return { rows, failures, codes };
}

async function httpJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`HTTP ${response.status} for ${url}`);
  return response.json();
}

async function main() {
  let args;
  try {
    args = parseArgs(process.argv.slice(2));
  } catch (error) {
    console.error(`[validate-topics] ${error.message}`);
    console.error(
      "Usage: node scripts/validate-topics.mjs --api <url> --out <file>",
    );
    process.exit(2);
  }
  const data = JSON.parse(readFileSync(TOPICS_PATH, "utf-8"));
  const { rows, failures, codes } = await validateTopics({
    api: args.api,
    topics: data.topics,
    overrides: data.overrides,
    fetchJson: httpJson,
  });
  writeFileSync(args.out, renderMarkdown(rows, failures));
  console.log(
    `[validate-topics] ${rows.length} checks across ${codes.length} translations, ${failures.length} failed. Review table: ${args.out}`,
  );
  process.exit(failures.length > 0 ? 1 : 0);
}

if (
  process.argv[1] &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  main().catch((error) => {
    console.error(`[validate-topics] ${error.stack ?? error}`);
    process.exit(1);
  });
}
