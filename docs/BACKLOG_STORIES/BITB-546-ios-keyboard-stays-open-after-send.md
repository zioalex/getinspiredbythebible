---
id: BITB-546
status: done
priority: P2
kind: fix
milestone: R2
size: XS
created: 2026-12-29
prs: [1563]
depends_on: []
---

# BITB-546: The iPhone Keyboard Stays Open After Sending A Message

## Problem

Owner report (2026-12-29): the keyboard stays open after a message is sent, which hides part of the reply. Android
already closes it (`ChatInputField.kt`, `clearFocus`).

## Fix

Sending with the send button or the keyboard's submit clears the input focus. A hardware Return keeps it.

## Acceptance criteria

- [x] Sending from the screen closes the keyboard; a hardware Return keeps the focus (unit test of the rule).
