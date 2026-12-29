---
id: BITB-471
status: done
priority: P1
kind: fix
milestone: R2
size: M
created: 2026-12-23
prs: [1490, 1554]
follow_ups: []
depends_on: []
---

# BITB-471: iPhone and Android Show the 10-Message Limit Although the User Sent Fewer

## Bug report

Owner, 2026-12-23: the iPhone showed the "take a break" limit without 10 messages having been sent.
Also: the limit was reworked on Android and web; why is the iPhone different?

## Cause

iOS (`AppPreferences.interactionCount`) and Android (`SessionPreferences`) store the message count
on the device and only reset it on a new chat or "continue". It never expires, so messages from
earlier days add up. The server forgets a session after about an hour idle, and the web has no
local count. iOS also shows one "New session" button (which keeps the chat) and hardcodes 10.

## Spec (owner decisions, 2026-12-23)

1. Android and iOS: when the last counted message is one hour or more old, reset the count and take
   a new session id (so the server quota is fresh too). A stored count with no timestamp is expired.
   Checked at app start, on return to the foreground, and before counting or sending.
2. iOS limit state shows "Continue this conversation" (primary, keeps the chat) and "Start new
   session" (clears it), as Android and web do.
3. iOS reads `chat.session_max_requests` from `GET /config`, falling back to 10.

## Acceptance Criteria

- [x] A count older than one hour resets on both platforms; a younger one is kept (tests with a fake clock)
- [x] A count saved before this change (no timestamp) is treated as expired (tests)
- [x] The limit screen unlocks after an hour without restarting the app (tests)
- [x] iOS shows both buttons with existing translations in all 11 languages (translations tested; the layout is checked in the owner step)
- [x] iOS uses the server's limit and falls back to 10 when the request fails (tests)
- [x] Owner step: on a TestFlight and an Android build, check the limit no longer appears after a pause of over an hour (owner confirmed 2026-12-29)

## Out of Scope

Changing the limit of 10; the server's purge interval (BITB-156 part D); the web.
