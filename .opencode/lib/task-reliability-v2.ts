/**
 * task-reliability on OpenCode 2 (BITB-472). The V1 adapter is
 * `../plugin/task-reliability.ts`; both share `task-reliability-helpers.ts`.
 * This file lives outside `.opencode/plugin/` because V2 loads every .ts file
 * there as a plugin. No runtime import of `@opencode/plugin`: V2 accepts a
 * plain `{ id, setup }` object, and the types below are structural.
 *
 * Verified against the OpenCode v2.6.7 source:
 *   - events are `{ type, data }` (V1: `{ type, properties }`);
 *   - a subagent is started by the `subagent` tool (V1: `task`), which returns
 *     at once; the child's result comes later as a background-result message;
 *   - a run ends with `session.execution.succeeded|failed|interrupted`
 *     (`session.idle` is declared but never published);
 *   - a question is a form: `form.created` with `metadata.kind: "question"`;
 *   - `ctx.session.interrupt` replaces `client.session.abort`.
 *
 * Not ported: the hint appended to a cancelled task result. No subagent tool
 * result is cancelled in V2 (an interrupted call skips `execute.after`).
 *
 * Inert by design: nothing here may break a tool call or startup.
 */

import { homedir } from "node:os";
import { join } from "node:path";

import {
  appendRegistryLine,
  detectStuckChildren,
  detectStreamStalls,
  readStreamIdleSeconds,
  readStuckSeconds,
  recordActivity,
  sweepIntervalMs,
  trackChild,
  untrackChild,
} from "./task-reliability-helpers.ts";

import type { RegistryLine, RegistryStatus, WatchdogState } from "./task-reliability-helpers.ts";

/** Also how the description hook knows it has already run. */
export const PROTOCOL_MARK = "[task-reliability protocol]";

/** The V2 subagent tool name (packages/core/src/tool/plugin/subagent.ts). */
export const V2_SUBAGENT_TOOL = "subagent";

/**
 * Events that show a child is doing work. They re-arm the stream-idle clock.
 */
const STREAM_EVENTS = [
  "session.step.started",
  "session.step.first-token",
  "session.step.streamed",
  "session.step.ended",
  "session.step.failed",
  "session.text.started",
  "session.text.delta",
  "session.text.ended",
  "session.reasoning.started",
  "session.reasoning.delta",
  "session.reasoning.ended",
  "session.tool.input.started",
  "session.tool.input.delta",
  "session.tool.input.ended",
  "session.tool.called",
  "session.tool.progress",
  "session.tool.success",
  "session.tool.failed",
  "session.compaction.started",
  "session.compaction.delta",
  "session.compaction.ended",
  "session.compaction.failed",
  "session.retry.scheduled",
];

/** Everything the plugin subscribes to. */
export const V2_EVENT_TYPES = [
  "session.created",
  "session.deleted",
  "session.execution.started",
  "session.execution.succeeded",
  "session.execution.failed",
  "session.execution.interrupted",
  "form.created",
  ...STREAM_EVENTS,
];

export interface V2State {
  watchdog: WatchdogState;
  /** Every subagent session seen; a follow-up can run a finished one again. */
  children: Set<string>;
  /** childID → ids of its tool calls being written or run (they can be parallel). */
  tools: Map<string, Set<string>>;
}

export function createV2State(): V2State {
  return {
    watchdog: {
      lastActivity: new Map(),
      stuckMarked: new Set(),
      lastStreamActivity: new Map(),
      toolInFlight: new Set(),
      streamMarked: new Set(),
    },
    children: new Set(),
    tools: new Map(),
  };
}

/**
 * `/workspace` (the V1 default) is the old pod's volume and may not be
 * writable elsewhere, so V2 defaults to the user's state directory.
 * TASK_RELIABILITY_REGISTRY overrides, as in V1.
 */
export function readV2RegistryPath(): string {
  try {
    const fromEnv = process.env.TASK_RELIABILITY_REGISTRY;
    if (fromEnv) return fromEnv;
    const stateHome = process.env.XDG_STATE_HOME || join(homedir(), ".local", "state");
    return join(stateHome, "opencode", "task-registry.jsonl");
  } catch {
    return join(".opencode-state", "task-registry.jsonl");
  }
}

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function text(value: unknown): string | undefined {
  return typeof value === "string" && value.length > 0 ? value : undefined;
}

function sameLocation(a: unknown, b: unknown): boolean {
  return record(a).directory === record(b).directory && record(a).workspaceID === record(b).workspaceID;
}

/**
 * Pure V2 event → registry-lines reducer. Mutates only `state`; never touches
 * the filesystem and never throws.
 */
export function handleV2Event(
  state: V2State,
  event: unknown,
  nowMs: number,
  location?: unknown,
): RegistryLine[] {
  const lines: RegistryLine[] = [];
  try {
    const envelope = record(event);
    const type = text(envelope.type);
    if (type === undefined) return lines;
    const data = record(envelope.data);
    const form = record(data.form);
    const childID = text(data.sessionID) ?? text(form.sessionID);
    if (childID === undefined) return lines;
    const ts = new Date(nowMs).toISOString();

    if (type === "session.created") {
      const parentID = text(data.parentID);
      if (parentID === undefined) return lines; // not a subagent
      // A server with several directories open delivers every location's events to
      // every instance: watch only the children of this one.
      if (location !== undefined && !sameLocation(data.location, location)) return lines;
      const agent = text(data.agent);
      const title = text(data.title);
      state.children.add(childID);
      trackChild(state.watchdog, childID, nowMs);
      lines.push({
        ts,
        kind: "created",
        childID,
        parentID,
        ...(agent !== undefined ? { agent } : {}),
        ...(title !== undefined ? { title } : {}),
      });
      return lines;
    }

    if (!state.children.has(childID)) return lines;

    const finish = (status: RegistryStatus): void => {
      lines.push({ ts, kind: "status", childID, status });
      untrackChild(state.watchdog, childID);
      state.tools.delete(childID);
    };

    switch (type) {
      case "session.execution.started":
        state.tools.delete(childID);
        trackChild(state.watchdog, childID, nowMs);
        return lines;
      case "session.execution.succeeded":
        finish("idle"); // same meaning as V1: the result is collectable
        return lines;
      case "session.execution.failed":
        finish("error");
        return lines;
      case "session.execution.interrupted":
        // "superseded": another run of the same child takes over at once.
        if (data.reason !== "superseded") finish("stop");
        return lines;
      case "session.deleted":
        finish("deleted");
        state.children.delete(childID);
        return lines;
    }

    // Only a running child is watched.
    if (!state.watchdog.lastActivity.has(childID)) return lines;
    recordActivity(state.watchdog, childID, nowMs);

    if (type === "form.created") {
      if (record(form.metadata).kind === "question") {
        lines.push({ ts, kind: "status", childID, status: "asking" });
      }
      return lines;
    }

    if (!STREAM_EVENTS.includes(type)) return lines;
    // A scheduled retry waits until `at`; that wait is not a stalled stream.
    const at = type === "session.retry.scheduled" && typeof data.at === "number" ? data.at : 0;
    state.watchdog.lastStreamActivity.set(childID, Math.max(nowMs, at));
    state.watchdog.streamMarked.delete(childID);

    // V2 publishes nothing while a tool call's arguments are generated (no
    // `tool.input.delta`), so the call counts as in flight from `input.started`,
    // as a `pending` tool part does in V1. A new step drops calls never run.
    if (type === "session.step.started") {
      state.tools.delete(childID);
      state.watchdog.toolInFlight.delete(childID);
    }
    const callID = text(data.id);
    if (callID !== undefined) {
      const running = state.tools.get(childID) ?? new Set<string>();
      if (type === "session.tool.input.started" || type === "session.tool.called") {
        running.add(callID);
      }
      if (type === "session.tool.success" || type === "session.tool.failed") running.delete(callID);
      state.tools.set(childID, running);
      if (running.size > 0) state.watchdog.toolInFlight.add(childID);
      else state.watchdog.toolInFlight.delete(childID);
    }
  } catch {
    // never break the event loop
  }
  return lines;
}

export function v2ToolDescriptionProtocol(registryPath: string): string {
  return (
    `\n\n${PROTOCOL_MARK} Prefix every dispatch description with a unique token ` +
    `(e.g. "[T-169A]"). If a child is reported failed or interrupted, or never reports back, ` +
    `do NOT start a new one: read ${registryPath} for its session id and send it a follow-up ` +
    `by calling this tool with that sessionID. Start a new child only if none was recorded.`
  );
}

/** The parts of the V2 plugin context this adapter uses. */
export interface V2Context {
  location?: { directory: string; workspaceID?: string };
  event: {
    subscribe: (options: { types: string[]; signal: AbortSignal }) => AsyncIterable<unknown>;
  };
  tool: {
    transform: (
      callback: (editor: {
        update: (id: string, change: (tool: { description: string }) => void) => void;
      }) => void,
    ) => Promise<unknown>;
  };
  session: { interrupt: (input: { sessionID: string }) => Promise<unknown> };
}

/** Marks stuck and stalled children, records them and interrupts them. */
export function sweepV2(
  state: V2State,
  nowMs: number,
  registryPath: string,
  interrupt: (sessionID: string) => unknown,
): void {
  try {
    const ts = new Date(nowMs).toISOString();
    const found: [string, RegistryStatus][] = [
      ...detectStuckChildren(state.watchdog, nowMs, readStuckSeconds()).map(
        (id): [string, RegistryStatus] => [id, "stuck"],
      ),
      ...detectStreamStalls(state.watchdog, nowMs, readStreamIdleSeconds()).map(
        (id): [string, RegistryStatus] => [id, "stalled-stream"],
      ),
    ];
    for (const [childID, status] of found) {
      appendRegistryLine(registryPath, { ts, kind: "status", childID, status });
      try {
        void Promise.resolve(interrupt(childID)).catch(() => {});
      } catch {
        // the registry line is still written
      }
    }
  } catch {
    // never break the timer
  }
}

/**
 * V2 entry. Each instance owns its state: V2 loads a plugin once per location.
 * Returns the cleanup.
 */
export async function setupV2(context: unknown): Promise<() => void> {
  const state = createV2State();
  const controller = new AbortController();
  let timer: ReturnType<typeof setInterval> | undefined;
  const cleanup = (): void => {
    controller.abort();
    if (timer !== undefined) clearInterval(timer);
  };

  const ctx = context as V2Context;
  const registryPath = readV2RegistryPath();
  const interrupt = (sessionID: string): unknown => ctx.session.interrupt({ sessionID });

  try {
    await ctx.tool.transform((editor) => {
      try {
        editor.update(V2_SUBAGENT_TOOL, (tool) => {
          if (tool.description.includes(PROTOCOL_MARK)) return;
          tool.description += v2ToolDescriptionProtocol(registryPath);
        });
      } catch {
        // never break tool registration
      }
    });
  } catch {
    // no tool domain: the watchdog still works
  }

  try {
    timer = setInterval(
      () => sweepV2(state, Date.now(), registryPath, interrupt),
      Math.min(sweepIntervalMs(readStuckSeconds()), sweepIntervalMs(readStreamIdleSeconds())),
    );
    (timer as { unref?: () => void }).unref?.();

    // Not awaited: the stream only ends when the plugin unloads.
    void (async () => {
      try {
        const events = ctx.event.subscribe({ types: V2_EVENT_TYPES, signal: controller.signal });
        for await (const event of events) {
          const now = Date.now();
          for (const line of handleV2Event(state, event, now, ctx.location)) {
            appendRegistryLine(registryPath, line);
          }
          sweepV2(state, now, registryPath, interrupt);
        }
      } catch {
        // the event stream failed: stay inert
      }
    })();
  } catch {
    // never break plugin load
  }

  return cleanup;
}
