/**
 * OpenCode 2 adapter tests (BITB-472). Event shapes follow
 * packages/schema/src/{session-event,form}.ts of OpenCode v2.6.7:
 * `{ id, type, created, data }`.
 *
 * Run with: node --experimental-strip-types --test .opencode/lib/task-reliability-v2.test.ts
 */

import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

import { detectStuckChildren, detectStreamStalls, readRegistryLines } from "./task-reliability-helpers.ts";
import {
  PROTOCOL_MARK,
  V2_EVENT_TYPES,
  createV2State,
  handleV2Event,
  readV2RegistryPath,
  setupV2,
  sweepV2,
  type V2State,
} from "./task-reliability-v2.ts";

const T0 = 1_000_000;
const HOUR = 3_600_000;

const event = (type: string, data: Record<string, unknown>): unknown => ({
  id: "evt_1",
  type,
  created: T0,
  data,
});

const created = (sessionID = "ses_c", parentID?: string): unknown =>
  event("session.created", {
    sessionID,
    projectID: "prj_1",
    location: { directory: "/repo" },
    slug: "quiet-river",
    ...(parentID === undefined ? {} : { parentID, agent: "verifier", title: "[T-1] check" }),
    version: "2.6.7",
  });

const child = (): V2State => {
  const state = createV2State();
  handleV2Event(state, created("ses_c", "ses_p"), T0);
  return state;
};

const tool = (type: string, id: string): unknown =>
  event(type, { sessionID: "ses_c", assistantMessageID: "msg_1", id });

const stalls = (state: V2State, now: number): string[] => detectStreamStalls(state.watchdog, now, 180);
const statuses = (lines: { kind: string; status?: string }[]): unknown[] => lines.map((l) => l.status);

test("session.created with a parent records the child; without one it is ignored", () => {
  const state = createV2State();
  assert.deepEqual(handleV2Event(state, created("ses_top"), T0), []);
  assert.deepEqual(handleV2Event(state, created("ses_c", "ses_p"), T0), [
    {
      ts: new Date(T0).toISOString(),
      kind: "created",
      childID: "ses_c",
      parentID: "ses_p",
      agent: "verifier",
      title: "[T-1] check",
    },
  ]);
});

test("each run outcome maps to a registry status and ends watching", () => {
  const cases: [string, Record<string, unknown>, string][] = [
    ["session.execution.succeeded", {}, "idle"],
    ["session.execution.failed", { error: { type: "unknown", message: "boom" } }, "error"],
    ["session.execution.interrupted", { reason: "user" }, "stop"],
    ["session.deleted", {}, "deleted"],
  ];
  for (const [type, extra, expected] of cases) {
    const state = child();
    const lines = handleV2Event(state, event(type, { sessionID: "ses_c", ...extra }), T0);
    assert.deepEqual(statuses(lines), [expected], type);
    assert.deepEqual(detectStuckChildren(state.watchdog, T0 + 10 * HOUR, 1200), [], type);
    assert.deepEqual(stalls(state, T0 + 10 * HOUR), [], type);
  }
});

test("a superseded run is not recorded and stays watched", () => {
  const state = child();
  const lines = handleV2Event(
    state,
    event("session.execution.interrupted", { sessionID: "ses_c", reason: "superseded" }),
    T0,
  );
  assert.deepEqual(lines, []);
  assert.deepEqual(stalls(state, T0 + HOUR), ["ses_c"]);
});

test("a follow-up run of a finished child is watched again", () => {
  const state = child();
  handleV2Event(state, event("session.execution.succeeded", { sessionID: "ses_c" }), T0);
  handleV2Event(state, event("session.execution.started", { sessionID: "ses_c" }), T0 + HOUR);
  assert.deepEqual(stalls(state, T0 + 2 * HOUR), ["ses_c"]);
});

test("a question form from a child is recorded as asking; other forms are not", () => {
  const form = (sessionID: string, kind: string): unknown =>
    event("form.created", {
      form: { id: "frm_1", sessionID, title: "Questions", metadata: { kind }, fields: [] },
    });
  const state = child();
  assert.deepEqual(statuses(handleV2Event(state, form("ses_c", "question"), T0)), ["asking"]);
  assert.deepEqual(handleV2Event(state, form("ses_c", "mcp"), T0), []);
  assert.deepEqual(handleV2Event(state, form("ses_top", "question"), T0), []);
});

test("deltas keep the stream alive", () => {
  const state = child();
  handleV2Event(
    state,
    event("session.text.delta", { sessionID: "ses_c", assistantMessageID: "msg_1", ordinal: 0, delta: "a" }),
    T0 + HOUR,
  );
  assert.deepEqual(stalls(state, T0 + HOUR + 179_999), []);
  assert.deepEqual(stalls(state, T0 + HOUR + 180_000), ["ses_c"]);
});

test("running tools guard the stream watchdog until the last one ends", () => {
  const state = child();
  handleV2Event(state, tool("session.tool.called", "call_1"), T0);
  handleV2Event(state, tool("session.tool.called", "call_2"), T0);
  handleV2Event(state, tool("session.tool.success", "call_1"), T0);
  assert.deepEqual(stalls(state, T0 + HOUR), []);
  handleV2Event(state, tool("session.tool.failed", "call_2"), T0 + HOUR);
  assert.deepEqual(stalls(state, T0 + 2 * HOUR), ["ses_c"]);
});

test("a scheduled retry is not a stall", () => {
  const state = child();
  handleV2Event(
    state,
    event("session.retry.scheduled", { sessionID: "ses_c", attempt: 1, at: T0 + HOUR }),
    T0,
  );
  assert.deepEqual(stalls(state, T0 + HOUR), []);
});

test("malformed and unrelated events are ignored", () => {
  const state = child();
  for (const bad of [null, 1, {}, { type: "session.text.delta" }, event("form.created", { form: 3 })]) {
    assert.deepEqual(handleV2Event(state, bad, T0), []);
  }
});

test("registry path: env override, else the user state directory", () => {
  const saved = { ...process.env };
  try {
    delete process.env.TASK_RELIABILITY_REGISTRY;
    delete process.env.XDG_STATE_HOME;
    assert.equal(readV2RegistryPath(), join(homedir(), ".local", "state", "opencode", "task-registry.jsonl"));
    process.env.XDG_STATE_HOME = "/state";
    assert.equal(readV2RegistryPath(), join("/state", "opencode", "task-registry.jsonl"));
    process.env.TASK_RELIABILITY_REGISTRY = "/elsewhere.jsonl";
    assert.equal(readV2RegistryPath(), "/elsewhere.jsonl");
  } finally {
    process.env = saved;
  }
});

test("sweepV2 records a stall once and interrupts, even if interrupt rejects", () => {
  const dir = mkdtempSync(join(tmpdir(), "tr-v2-"));
  const path = join(dir, "registry.jsonl");
  const interrupted: string[] = [];
  try {
    const state = child();
    const interrupt = (id: string): unknown => {
      interrupted.push(id);
      return Promise.reject(new Error("nope"));
    };
    sweepV2(state, T0 + 200_000, path, interrupt);
    sweepV2(state, T0 + 201_000, path, interrupt);
    assert.deepEqual(statuses(readRegistryLines(path)), ["stalled-stream"]);
    assert.deepEqual(interrupted, ["ses_c"]);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("setup adds the protocol to the subagent tool once, records events, and cleans up", async () => {
  const dir = mkdtempSync(join(tmpdir(), "tr-v2-"));
  const path = join(dir, "registry.jsonl");
  const saved = process.env.TASK_RELIABILITY_REGISTRY;
  process.env.TASK_RELIABILITY_REGISTRY = path;
  try {
    const subagent = { description: "Spawns an agent." };
    let signal: AbortSignal | undefined;
    let types: string[] = [];
    const cleanup = await setupV2({
      tool: {
        transform: async (callback: (editor: unknown) => void) => {
          const editor = {
            update: (id: string, change: (t: typeof subagent) => void) => {
              assert.equal(id, "subagent");
              change(subagent);
            },
          };
          callback(editor);
          callback(editor); // transforms are replayable
        },
      },
      event: {
        subscribe: async function* (options: { types: string[]; signal: AbortSignal }) {
          signal = options.signal;
          types = options.types;
          yield created("ses_c", "ses_p");
          yield event("session.execution.succeeded", { sessionID: "ses_c" });
        },
      },
      session: { interrupt: async () => ({ interrupted: true }) },
    });
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(subagent.description.split(PROTOCOL_MARK).length, 2);
    assert.ok(subagent.description.includes(path));
    assert.deepEqual(types, V2_EVENT_TYPES);
    assert.deepEqual(
      readRegistryLines(path).map((l) => l.kind),
      ["created", "status"],
    );
    cleanup();
    assert.equal(signal?.aborted, true);
  } finally {
    if (saved === undefined) delete process.env.TASK_RELIABILITY_REGISTRY;
    else process.env.TASK_RELIABILITY_REGISTRY = saved;
    rmSync(dir, { recursive: true, force: true });
  }
});

test("setup with an unusable context does not throw", async () => {
  const cleanup = await setupV2({});
  cleanup();
});

test("writing a long tool call is not a stall, and a new step drops an unfinished call", () => {
  const state = child();
  handleV2Event(state, tool("session.tool.input.started", "call_1"), T0);
  assert.deepEqual(stalls(state, T0 + HOUR), []);
  handleV2Event(state, event("session.step.started", { sessionID: "ses_c" }), T0 + HOUR);
  assert.deepEqual(stalls(state, T0 + 2 * HOUR), ["ses_c"]);
});

test("a child of another location is not watched", () => {
  const state = createV2State();
  assert.deepEqual(handleV2Event(state, created("ses_c", "ses_p"), T0, { directory: "/other" }), []);
  assert.equal(state.children.size, 0);
  assert.equal(handleV2Event(state, created("ses_c", "ses_p"), T0, { directory: "/repo" }).length, 1);
});
