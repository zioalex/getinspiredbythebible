---
id: BITB-557
status: done
priority: P2
kind: fix
milestone: R2
size: XS
created: 2026-12-29
prs: [1571, 1576]
depends_on: [BITB-439]
---

# BITB-557: The iPhone Diagnostic Report Has An Empty Log

## Bug report

Owner report (2026-12-29, iPhone14,6, iOS 27.2.1, build 291): the screen was blank after a response, and the
diagnostic report sent about it held only the `launch` line.

## Root cause

The log recorded launch, failed requests and church/contact outcomes. A reply that arrived normally left no line, so
a problem seen on screen could not be traced.

## Requirements

1. Each chat reply logs: requested, first text, how it ended, length, duration, completion, follow-up count and
   error event. Never any message text, and never that a crisis card was shown.
2. The log records background and foreground, memory warnings and the keyboard showing and hiding.
3. No new strings; the report format and its 5000-character limit stay as they are.

Out of scope: the blank screen and the scrolling (BITB-554 work), and logging scroll positions.

## Acceptance criteria

- [x] A normal and an empty reply are logged with their sizes and without their text (unit tests).
- [x] Keyboard and memory warning events are logged (unit test).
- [x] iOS CI `app-tests` pass (green on the merge of #1571).
- [x] Owner step (confirmed 2026-12-29, report correct and the scrolling evidence is logged too): on the next TestFlight build, send a message, then check that the diagnostic report lists the reply.
