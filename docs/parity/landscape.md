# Cross-Client Parity Landscape

> Generated from [`docs/parity/registry.yaml`](registry.yaml) (BITB-262, updated 2026-12-30) by `tools/parity-graph/render.py` — do not edit; regenerate.

38 capabilities (2 negative obligations) × 4 clients. Evidence for every cell lives in the registry; this page is the view.

## Status legend

- 🟢 **synced** — implemented, at parity with the reference behavior.
- 🔴 **drifted** — implementations diverged; a story tracks the gap.
- 🟡 **partial** — exists, open follow-ups remain.
- ⚫ **absent** — not implemented on this client (or nowhere yet).
- 🔵 **obligated** — a planned client's spec requires it (BITB-087).
- ⚪ **n/a** — does not apply to this client.

## Container diagram

Contracts live in the box that owns their source of truth; client boxes connect with their consumption status. `ios` is planned (BITB-087) — dashed.

```mermaid
flowchart LR

    subgraph API["api — FastAPI backend (contract source)"]
        c0["chat-stream-sse"]
        c1["citations-spans"]
        c4["telemetry-os-enum"]
    end

    subgraph SHARED["shared contracts (fixtures / catalog / posture)"]
        c2["verse-grammar"]
        c3["strings-catalog"]
        c5["platform-flags (not landed)"]
        c6["permissions"]
    end

    subgraph WEB["web — frontend/"]
        c7["legal-urls"]
    end

    subgraph SUB_WEB["web"]
    end

    subgraph SUB_ANDROID["android"]
    end

    subgraph SUB_IOS["ios (planned, BITB-087)"]
    end

    SUB_WEB -->|"synced"| c0
    SUB_ANDROID -->|"synced"| c0
    SUB_IOS -->|"synced"| c0
    SUB_WEB -->|"synced"| c1
    SUB_ANDROID -->|"partial"| c1
    SUB_IOS -->|"synced"| c1
    API -->|"drifted"| c2
    SUB_WEB -->|"synced"| c2
    SUB_ANDROID -->|"synced"| c2
    SUB_WEB -->|"synced"| c3
    SUB_ANDROID -->|"synced"| c3
    SUB_IOS -->|"synced"| c3
    SUB_WEB -->|"synced"| c4
    SUB_ANDROID -->|"synced"| c4
    API -->|"absent"| c5
    SUB_WEB -->|"absent"| c5
    SUB_ANDROID -->|"absent"| c5
    SUB_ANDROID -->|"synced"| c6
    SUB_IOS -->|"obligated"| c6
    SUB_WEB -->|"synced"| c7
    SUB_ANDROID -->|"synced"| c7
    SUB_IOS -->|"synced"| c7
    classDef planned stroke-dasharray: 5 5
    class SUB_IOS planned
```

## Contracts

| Contract | Source of truth | api | web | android | ios |
|---|---|---|---|---|---|
| `chat-stream-sse` | `api/chat/service.py`, `docs/parity/openapi.json`, `BITB-086` | 🟢 synced | 🟢 synced | 🟢 synced | 🟢 synced |
| `citations-spans` | `api/utils/verse_parser.py`, `api/chat/service.py:2135-2141`, `docs/DONE/BITB-086-server-emitted-citation-spans.md` | 🟢 synced | 🟢 synced (BITB-109) | 🟡 partial | 🟢 synced |
| `verse-grammar` | `tests/fixtures/verse_grammar.json`, `scripts/generate_localized_book_map.py` | 🔴 drifted (BITB-559) | 🟢 synced | 🟢 synced | ⚪ n/a |
| `strings-catalog` | `android/app/src/main/res/values/strings.xml`, `.github/workflows/android-ci.yml`, `frontend/src/test/translations.test.ts` | — | 🟢 synced | 🟢 synced | 🟢 synced |
| `telemetry-os-enum` | `api/main.py:567`, `docs/DONE/BITB-247-tts-start-failed-telemetry.md` | — | 🟢 synced | 🟢 synced | ⚪ n/a |
| `platform-flags` | `docs/BACKLOG_STORIES/BITB-242-platform-selective-feature-flags.md` | ⚫ absent | ⚫ absent | ⚫ absent | ⚪ n/a |
| `permissions` | `android/app/src/main/AndroidManifest.xml:5-6`, `docs/BACKLOG_STORIES/BITB-087-ios-app-v1-chat-parity.md` | — | ⚪ n/a | 🟢 synced | 🔵 obligated (BITB-087) |
| `legal-urls` | `frontend/src/app/[locale]/privacy/page.tsx`, `frontend/src/app/[locale]/terms/page.tsx`, `android/app/src/main/kotlin/org/voxquieta/app/utils/LegalUrls.kt` | — | 🟢 synced | 🟢 synced | 🟢 synced |

## Capability × client status matrix

| Capability | api | web | android | ios |
|---|---|---|---|---|
| **Streaming chat over SSE (request fields + metadata/content/completion events)**<br/>`chat-streaming` | ⚪ n/a | 🟢 synced | 🟢 synced | 🟢 synced |
| **Thumbs up/down feedback with optional comment**<br/>`message-feedback` | 🟢 synced | 🟢 synced | 🟢 synced | 🟢 synced (BITB-429) |
| **Feedback rethink window + maintainer-sharing notice (BITB-042)**<br/>`feedback-rethink` | ⚪ n/a | 🟢 synced (BITB-042) | 🟢 synced (BITB-042) | 🟢 synced (BITB-429) |
| **Markdown rendering of assistant answers**<br/>`markdown-rendering` | ⚪ n/a | 🟢 synced | 🟢 synced | ⚪ n/a |
| **Tappable verse references inside the message body**<br/>`inline-verse-links` | ⚪ n/a | 🟢 synced | 🟢 synced | 🟢 synced |
| **Verse-reference detection in free text (the three parsers)**<br/>`verse-reference-detection` | 🔴 drifted (BITB-559) | 🟢 synced | 🔴 drifted (BITB-560) | 🔵 obligated (BITB-087) |
| **Verses panel with Referenced / All-Related filter**<br/>`verses-panel` | ⚪ n/a | 🟢 synced | 🟢 synced | 🟢 synced (BITB-429) |
| **Chapter reading view**<br/>`chapter-reading` | 🟢 synced | 🟢 synced | 🟢 synced | 🟢 synced (BITB-429) |
| **Adaptive large-screen layout (tablet / iPad)**<br/>`large-screen-layout` | ⚪ n/a | ⚫ absent | ⚫ absent | 🟢 synced (BITB-428) |
| **Conversation history, offline-readable**<br/>`conversation-history` | ⚪ n/a | 🟢 synced | 🟢 synced | 🟢 synced |
| **Session message limit with friendly "take a break"**<br/>`session-message-limit` | 🟢 synced | 🟢 synced | 🟢 synced | 🔵 obligated (BITB-087) |
| **Turnstile token attachment + single-use + 403 retry-once**<br/>`turnstile-attestation` | 🟢 synced | 🟢 synced | 🟢 synced | 🟢 synced |
| **Backend cold-start / warm-up UX**<br/>`backend-warmup-ux` | 🟢 synced | 🟢 synced | 🟢 synced | ⚪ n/a |
| **Scroll-to-bottom affordance during streaming**<br/>`scroll-to-bottom` | ⚪ n/a | 🟢 synced | 🟢 synced | ⚪ n/a |
| **Share an assistant answer (system share / copy)**<br/>`share-message` | ⚪ n/a | 🟢 synced | 🟢 synced | 🟢 synced |
| **Read the answer aloud (Listen button)**<br/>`read-aloud` | ⚪ n/a | 🟡 partial (BITB-251) | 🟡 partial (BITB-252) | 🟡 partial (BITB-455) |
| **UI language picker across 11 locales**<br/>`ui-language-picker` | ⚪ n/a | 🟢 synced | 🟢 synced | 🔵 obligated (BITB-087) |
| **Bible translation picker**<br/>`translation-picker` | 🟢 synced | 🟢 synced | 🟢 synced | 🔵 obligated (BITB-087) |
| **Light/dark theme toggle**<br/>`theme-toggle` | ⚪ n/a | ⚫ absent | 🟢 synced | 🟢 synced (BITB-437) |
| **Settings with Privacy / Terms / About links**<br/>`settings-legal-links` | ⚪ n/a | 🟢 synced | 🟢 synced | 🔵 obligated (BITB-087) |
| **Offline / no-network handling**<br/>`offline-handling` | ⚪ n/a | 🟢 synced | 🟢 synced | 🔵 obligated (BITB-087) |
| **Splash / first-paint experience**<br/>`splash` | ⚪ n/a | 🟢 synced | 🟢 synced | 🟢 synced (BITB-437) |
| **Crisis resources card on self-harm turns**<br/>`crisis-resources-card` | 🟢 synced (BITB-255) | 🟢 synced (BITB-255) | 🟢 synced (BITB-255) | 🟢 synced (BITB-429) |
| **Suggested follow-up question chips**<br/>`follow-up-suggestions` | 🟢 synced | 🟢 synced | 🟢 synced | 🟢 synced (BITB-438) |
| **Recover chips and verse references when a chat stream ends early (BITB-320)**<br/>`chat-stream-recovery` | 🟢 synced (BITB-320) | 🟢 synced (BITB-320) | 🟢 synced (BITB-320) | 🔵 obligated (BITB-087) |
| **Church finder**<br/>`church-finder` | 🟢 synced | 🟢 synced | 🟢 synced | 🟢 synced (BITB-439) |
| **Contact form**<br/>`contact-form` | 🟢 synced | 🟢 synced | 🟢 synced | 🟢 synced (BITB-439) |
| **In-app changelog**<br/>`in-app-changelog` | ⚪ n/a | 🟢 synced | 🟢 synced | ⚪ n/a |
| **"What's New" spotlight sheet**<br/>`whats-new-sheet` | ⚪ n/a | 🟢 synced | 🟢 synced | 🟢 synced |
| **About / intro sheet**<br/>`about-intro` | ⚪ n/a | 🟢 synced | 🟢 synced | 🟢 synced |
| **First-launch spotlight tour**<br/>`app-tour` | ⚪ n/a | ⚪ n/a | 🟢 synced | 🟢 synced |
| **Language-mismatch switch banner**<br/>`language-mismatch-banner` | 🟢 synced | 🟢 synced | 🟢 synced | 🟢 synced (BITB-438) |
| **Diagnostic report export**<br/>`diagnostic-report` | ⚪ n/a | ⚫ absent | 🟢 synced | 🟢 synced (BITB-439) |
| **App install landing page**<br/>`app-install-cta` | ⚪ n/a | 🟢 synced | ⚪ n/a | ⚪ n/a |
| **PWA installability (service worker + shell)**<br/>`pwa-installability` | ⚪ n/a | 🟢 synced | ⚪ n/a | ⚪ n/a |
| **Ask by voice (speech input)**<br/>`ask-by-voice` | ⚪ n/a | ⚫ absent (BITB-120) | ⚫ absent (BITB-120) | ⚪ n/a |
| **iOS ships NO verse-reference regex** *(negative obligation)*<br/>`ios-no-verse-regex` | ⚪ n/a | ⚪ n/a | ⚪ n/a | 🔵 obligated (BITB-087) |
| **iOS ships NO donate entry point** *(negative obligation)*<br/>`ios-no-donate-entry` | ⚪ n/a | ⚪ n/a | ⚪ n/a | 🔵 obligated (BITB-087) |

## Drift watch

The rows below are the registry's payload, not CI failures — each stays visible until its story closes. Drifted rows are the loudest; partial and absent are the backlog's shape.

## Drifted (2)

- 🔴 **`verse-reference-detection`** · android — **BITB-560**
  - No start boundary: links `John` in the letter-glued `abcJohn 3:16`, which backend and web reject.
  - evidence: `android/app/src/main/kotlin/org/voxquieta/app/presentation/components/ChatMessageItem.kt:218`
  - evidence: `android/app/src/test/kotlin/org/voxquieta/app/components/VerseCorpusParityTest.kt`
  - evidence: `android/app/src/test/kotlin/org/voxquieta/app/components/VerseRefLinkTest.kt`
- 🔴 **`verse-reference-detection`** · api — **BITB-559**
  - Finds references after punctuation (BITB-524) like web/Android; the whitelist lookbehind still misses them after `|` `>` `/` `&` `#` `+` `=` `~` `～`.
  - evidence: `api/utils/verse_parser.py:361`
  - evidence: `docs/BACKLOG_STORIES/BITB-559-backend-misses-references-after-symbols.md`

## Partial (3)

- 🟡 **`read-aloud`** · android — **BITB-252**
  - Shipped; the TTS-never-starts/stays-on-pause defect is open (BITB-252).
  - evidence: `android/app/src/main/kotlin/org/voxquieta/app/tts/SpeechEngine.kt`
  - evidence: `android/app/src/main/kotlin/org/voxquieta/app/tts/SpeakableText.kt`
- 🟡 **`read-aloud`** · ios — **BITB-455**
  - BITB-455: AVSpeechSynthesizer Listen / Pause / Resume on the rail, one answer at a time, voice per UI language. Not yet the localized verse-speech normalization fixture (speaks the plain answer text).
  - evidence: `ios/App/VoxQuieta/Presentation/Support/SpeechController.swift`
  - evidence: `ios/App/VoxQuieta/Presentation/Views/MessageActionRail.swift`
  - evidence: `ios/App/VoxQuietaTests/MessageActionRailTests.swift`
- 🟡 **`read-aloud`** · web — **BITB-251**
  - Shipped (PR #1132 review round) with the telemetry funnel (BITB-247); fallback-voice choice remains open (BITB-251).
  - evidence: `frontend/src/components/ListenButton.tsx`
  - evidence: `frontend/src/components/ChatMessage.listen.test.tsx`

## Absent (6)

- ⚫ **`ask-by-voice`** · android — **BITB-120**
  - Planned for Android (BITB-120, Todo); no RecognizerIntent/RECORD_AUDIO in the app.
- ⚫ **`ask-by-voice`** · web — **BITB-120**
  - Planned for web (BITB-120, Todo); the web's current voice UI is read-aloud OUTPUT.
- ⚫ **`diagnostic-report`** · web
  - No web diagnostic export exists (browser devtools are the web's equivalent).
- ⚫ **`large-screen-layout`** · android
  - Re-verified 2026-12-20: no WindowSizeClass use and no sw600dp resources; tablets get the phone layout.
- ⚫ **`large-screen-layout`** · web
  - The history sidebar is an overlay drawer (ConversationSidebar.tsx) and a chapter opens in a modal (ChapterModal.tsx); there is no persistent multi-pane layout.
- ⚫ **`theme-toggle`** · web
  - The web ships a single light theme — no dark mode and no in-app toggle.

## Status rollup

| Status | Cells |
|---|---|
| 🟢 synced | 93 |
| 🔴 drifted | 2 |
| 🟡 partial | 3 |
| ⚫ absent | 6 |
| 🔵 obligated | 9 |
| ⚪ n/a | 39 |

---

Regenerate with `python tools/parity-graph/render.py` (or `make parity-registry-check` to freshness-check). Part of the cross-client parity knowledge graph (BITB-260 stage 2).
