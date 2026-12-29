"use client";

import { useState, useRef, useEffect, useMemo } from "react";
import {
  Send,
  Book,
  Loader2,
  RefreshCw,
  Filter,
  BookOpen,
  X,
  ChevronDown,
  Square,
  Smartphone,
  ArrowRight,
} from "lucide-react";
import Image from "next/image";
import { useTranslations, useLocale } from "next-intl";
import { Link } from "@/i18n/navigation";
import ChatFooterLinks from "@/components/ChatFooterLinks";
import ChatMessage from "@/components/ChatMessage";
import VerseCard from "@/components/VerseCard";
import ChapterModal from "@/components/ChapterModal";
import ChurchFinderBanner from "@/components/ChurchFinderBanner";
import AppLaunchBanner from "@/components/AppLaunchBanner";
import { appStoreState } from "@/lib/appLinks";
import ChurchFinderInlinePrompt from "@/components/ChurchFinderInlinePrompt";
import FollowUpSuggestions from "@/components/FollowUpSuggestions";
import CrisisResourcesCard from "@/components/CrisisResourcesCard";
import { followUpsEnabled } from "@/lib/featureFlags";
import {
  stripTrailer,
  FINALIZE_RETRY_DELAY_MS,
  MAX_FINALIZE_ASSISTANT_CHARS,
} from "@/lib/streamRecovery";
import ChurchFinderModal from "@/components/ChurchFinderModal";
import ContactForm from "@/components/ContactForm";
import ContactModal from "@/components/ContactModal";
import LanguageSwitcher, { localeLabels } from "@/components/LanguageSwitcher";
import MainMenu from "@/components/MainMenu";
import LanguageSwitchSuggestion from "@/components/LanguageSwitchSuggestion";
import {
  streamMessage,
  finalizeMessage,
  FinalizeReason,
  Message,
  Verse,
  getChapter,
  getTranslations,
  getBookNames,
  TranslationInfo,
  submitFeedback,
  FeedbackRequest,
  generateSessionId,
  getOrCreateSessionId,
  resetSessionId,
  ColdStartError,
  ContentBlockedError,
  SessionLimitError,
  StreamTimeoutError,
  MessageTooLongError,
  VerificationError,
  checkBackendReady,
  warmupBackend,
  StreamChunk,
  StreamMetadata,
  CrisisResources,
  getCrisisResources,
} from "@/lib/api";

import {
  extractVerseReferences,
  isVerseReferenced,
  updateBookNames,
} from "@/lib/verseExtraction";
import { updateMultiWordNames } from "@/lib/versePatterns";
import { CitationSpan } from "@/lib/citationSpans";
import { normalizeCrisisResources } from "@/lib/crisisResources";
import { mergeVerses } from "@/lib/mergeVerses";
import { useTurnstile } from "@/lib/turnstile";
import { useServerConfig } from "@/lib/serverConfig";
import { isSmokeMode } from "@/lib/smoke";
import { useStopSpeechOnChange } from "@/lib/useStopSpeechOnChange";
import { useKeyboardAwareViewport } from "@/lib/useKeyboardAwareViewport";
import { useRouter, usePathname } from "@/i18n/navigation";
import ConversationSidebar from "@/components/ConversationSidebar";
import {
  latestConversationForLanguage,
  consumeFreshChat,
  markFreshChat,
  getMessages,
  storedToChatMessage,
  saveFullConversation,
} from "@/lib/conversationStore";
import {
  getTranslationPreference,
  setTranslationPreference,
  migrateLegacyTranslationPreference,
} from "@/lib/translationPreference";

// Extended message type with message_id for feedback tracking
interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  messageId?: string; // Only present for assistant messages
  userMessage?: string; // User message that prompted this response
  versesCited?: string[];
  // BITB-254: the chips shown under this assistant message. Persisted and sent
  // back in conversation_history so the model sees its own earlier trailers.
  follow_ups?: string[];
  // Live-render-only (BITB-109): deliberately not persisted to conversation
  // history/storage, so a restored conversation falls back to the regex
  // linkifier — correct, since offsets are only valid for the response that
  // produced them.
  citations?: CitationSpan[];
  model?: string;
  // BITB-255: crisis contacts card, shown above this assistant bubble. Unlike
  // citations this IS persisted, so the card stays attached to the saved turn.
  crisisResources?: CrisisResources;
  // BITB-320: the reply was cut off (stream ended early and the server could
  // not confirm it complete). Live-only; shows a note + Continue button.
  interrupted?: boolean;
  // BITB-398: ms from sending the request to the end of the stream; sent with
  // feedback so a bad answer can be traced. Live-only (not persisted).
  responseTimeMs?: number;
}

export default function ChatIsland({
  heroContent,
}: {
  heroContent?: React.ReactNode;
}) {
  const locale = useLocale();
  const router = useRouter();
  const pathname = usePathname();
  const tHeader = useTranslations("Header");
  const tWelcome = useTranslations("Welcome");
  const tChat = useTranslations("Chat");
  const tVerses = useTranslations("Verses");
  const tFeedback = useTranslations("Feedback");
  const {
    isReady: turnstileReady,
    isEnabled: turnstileEnabled,
    configLoaded: turnstileConfigLoaded,
  } = useTurnstile();
  const { maxMessageLength, sessionMaxRequests } = useServerConfig();
  // Block submissions until /config has resolved: until then we don't yet
  // know whether Turnstile is enabled, and a fast click could fire a POST
  // without an X-Turnstile-Token header and get bounced as 403.
  // BITB-064: under the browser smoke test the backend bypasses Turnstile via
  // the injected smoke secret, so don't leave the send button disabled waiting
  // for a token a headless bot can't earn.
  const turnstileBlocked =
    !isSmokeMode() &&
    (!turnstileConfigLoaded || (turnstileEnabled && !turnstileReady));

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isWarmingUp, setIsWarmingUp] = useState(false);
  // null = checking, true = ready, false = warming up
  const [backendReady, setBackendReady] = useState<boolean | null>(null);
  const [relevantVerses, setRelevantVerses] = useState<Verse[]>([]);
  const [showOnlyReferenced, setShowOnlyReferenced] = useState(true);
  // BITB-080: suggested follow-up questions for the LATEST assistant message
  // only. Deliberately not part of the ChatMessage interface below -- that
  // interface is persisted to local history and restored on load, and stale
  // chips from a past session would be wrong.
  const [followUps, setFollowUps] = useState<string[]>([]);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  // BITB-547: the view follows a new reply only until its top is reached.
  const replyRef = useRef<HTMLDivElement>(null);
  const pinRef = useRef({
    count: 0,
    scrolled: false,
    done: false,
    card: false,
  });
  const versesEndRef = useRef<HTMLDivElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  // BITB-340: false once the island unmounts, so an in-flight submitMessage
  // does not touch state (or log) after navigation / test teardown.
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
      abortControllerRef.current?.abort();
    };
  }, []);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // BITB-301: the topic landing pages link here with `?prompt=<text>`. Read it
  // once on mount, prefill the composer WITHOUT sending, and always strip the
  // parameter (keeping any other params and the hash) so a reload or a shared
  // URL does not replay it. Values longer than the server's message limit are
  // ignored (but still stripped). Uses `window` rather than useSearchParams so
  // the page stays statically renderable.
  useEffect(() => {
    try {
      const url = new URL(window.location.href);
      if (!url.searchParams.has("prompt")) return;
      const prompt = (url.searchParams.get("prompt") ?? "").trim();
      url.searchParams.delete("prompt");
      window.history.replaceState(
        window.history.state,
        "",
        `${url.pathname}${url.search}${url.hash}`,
      );
      if (prompt && prompt.length <= maxMessageLength) {
        setInput(prompt);
        textareaRef.current?.focus();
      }
    } catch {
      // Malformed URL / blocked history API: skip the prefill, never break the chat.
    }
    // Mount-only by design.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Smart auto-scroll state
  const [isUserNearBottom, setIsUserNearBottom] = useState(true);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const SCROLL_THRESHOLD = 100; // px from bottom to consider "near bottom"

  // Feedback state
  const [feedbackGiven, setFeedbackGiven] = useState<
    Record<string, "positive" | "negative">
  >({});
  const [feedbackError, setFeedbackError] = useState<string | null>(null);

  // Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [modalChapter, setModalChapter] = useState<{
    book: string;
    localized_book?: string;
    chapter: number;
    verses: Verse[];
    highlightVerse?: number;
    translation?: string;
    translationName?: string;
  } | null>(null);
  const [modalLoading, setModalLoading] = useState(false);
  const [modalError, setModalError] = useState(false);

  // Track detected translation from chat
  const [detectedTranslation, setDetectedTranslation] = useState<string | null>(
    null,
  );

  // Language-mismatch suggestion (backend detected a different language than
  // the active UI locale). null = no suggestion.
  const [languageSuggestion, setLanguageSuggestion] = useState<string | null>(
    null,
  );
  const [languageSuggestionDismissed, setLanguageSuggestionDismissed] =
    useState(false);

  // Church finder state
  const [interactionCount, setInteractionCount] = useState(0);
  const [churchFinderDismissed, setChurchFinderDismissed] = useState(false);
  const [churchFinderModalOpen, setChurchFinderModalOpen] = useState(false);
  const [inlinePromptShown, setInlinePromptShown] = useState(false);
  const [inlinePromptDismissed, setInlinePromptDismissed] = useState(false);
  // Track at which message index the inline prompt should appear (randomly decided)
  const [inlinePromptIndex, setInlinePromptIndex] = useState<number | null>(
    null,
  );

  // Mobile verses panel
  const [mobileVersesOpen, setMobileVersesOpen] = useState(false);

  // Session limit state
  const [showSessionLimitButton, setShowSessionLimitButton] = useState(false);

  // Persistent session ID for DAU/MAU tracking (survives page refreshes)
  const [sessionId, setSessionId] = useState<string>(() =>
    getOrCreateSessionId(),
  );
  // Conversation ID resets on "New Chat" for per-conversation tracking
  const [conversationId, setConversationId] = useState<string>(() =>
    generateSessionId(),
  );

  // Local (privacy-first) conversation history: sidebar visibility + a counter
  // bumped after each save so the sidebar re-reads the store. History lives
  // only in the browser (IndexedDB) and is never sent to the server.
  const [historyOpen, setHistoryOpen] = useState(false);
  const [contactOpen, setContactOpen] = useState(false);
  // #1224: keep the composer above the iOS on-screen keyboard.
  useKeyboardAwareViewport();
  const [historyRefresh, setHistoryRefresh] = useState(0);

  // Only one promo/suggestion element in the sticky bottom region at a time,
  // so it never crowds the composer off a small screen (BITB-079).
  const showLanguageSuggestion =
    !!languageSuggestion &&
    !languageSuggestionDismissed &&
    !showSessionLimitButton;

  // Show church finder banner after 3+ messages and not dismissed
  const showChurchFinderBanner =
    interactionCount >= 3 &&
    !churchFinderDismissed &&
    messages.length > 0 &&
    !showSessionLimitButton &&
    !showLanguageSuggestion;

  // Translation preference
  const [translations, setTranslations] = useState<TranslationInfo[]>([]);
  const [selectedTranslation, setSelectedTranslation] = useState<string>("");

  // Active translation code (manual selection wins over auto-detected)
  const activeTranslationCode =
    selectedTranslation ||
    (translations.some((t) => t.code === detectedTranslation)
      ? (detectedTranslation as string)
      : "");

  const activeTranslation = useMemo(
    () => translations.find((t) => t.code === activeTranslationCode),
    [translations, activeTranslationCode],
  );

  // Load translations and saved preference on mount
  useEffect(() => {
    const loadTranslations = async () => {
      try {
        const availableTranslations = await getTranslations();
        setTranslations(availableTranslations);

        // One-time migration of the pre-BITB-115 global preference, then load
        // the preference scoped to the active UI locale.
        migrateLegacyTranslationPreference(availableTranslations);
        const saved = getTranslationPreference(locale);
        if (saved && availableTranslations.some((t) => t.code === saved)) {
          setSelectedTranslation(saved);
        } else {
          // No stored choice for this locale — clear any value carried over in
          // memory from a previous locale (this effect now reruns on `locale`
          // change, not just on mount).
          setSelectedTranslation("");
        }
      } catch (error) {
        console.error("Failed to load translations:", error);
      }
    };

    const loadBookNames = async () => {
      try {
        const data = await getBookNames();
        updateBookNames(data.localized_to_english);
        updateMultiWordNames(data.multi_word_names);
      } catch (error) {
        // Silently fail — bundled fallback data is sufficient
        console.error("Failed to load book names:", error);
      }
    };

    loadTranslations();
    loadBookNames();
  }, [locale]);

  // Pre-warm backend on mount so cold-start scaling begins immediately
  useEffect(() => {
    warmupBackend(
      () => setBackendReady(true),
      () => setBackendReady(false),
    );
  }, []);

  // Restore a conversation on mount (BITB-331).
  //   1. After a language switch (one-shot `vq_fresh_chat` flag set by the
  //      LanguageSwitcher / suggestion banner) open a NEW chat: rotate the
  //      session id and resume nothing. The old chat stays in history.
  //   2. Otherwise resume the most-recently-updated conversation held in the
  //      ACTIVE UI language from the browser-local store (IndexedDB). Other
  //      languages and legacy rows without a language are never auto-resumed.
  //      History never leaves the device.
  const freshChatRef = useRef<boolean | null>(null);
  // Messages just loaded from history: viewing must not re-save (and so must
  // not re-tag or bump) the stored conversation.
  const restoredMessagesRef = useRef<ChatMessage[] | null>(null);
  useEffect(() => {
    let cancelled = false;
    void (async () => {
      // StrictMode runs this effect twice; the flag is one-shot, so remember
      // the decision (and rotate the session only once) in a ref.
      if (freshChatRef.current === null) {
        freshChatRef.current = consumeFreshChat();
        if (freshChatRef.current) setSessionId(resetSessionId());
      }
      if (freshChatRef.current) return;

      try {
        const latest = await latestConversationForLanguage(locale);
        if (cancelled || !latest) return;
        const stored = await getMessages(latest.id);
        if (cancelled || stored.length === 0) return;
        const restored = stored.map(storedToChatMessage);
        restoredMessagesRef.current = restored;
        setMessages(restored);
        setConversationId(latest.id);
      } catch {
        // No usable local history: start fresh.
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- mount-only restore
  }, []);

  // Auto-save the active conversation to browser-local history whenever a turn
  // completes. Runs only when not streaming so we persist finished exchanges
  // (with their cited verses) rather than partial tokens. Idempotent: the store
  // replaces the thread wholesale, keyed by conversationId.
  useEffect(() => {
    if (isLoading || messages.length === 0) return;
    if (messages === restoredMessagesRef.current) return;
    const firstUser = messages.find((m) => m.role === "user");
    const title = (firstUser?.content ?? "").trim().slice(0, 60) || "…";
    void saveFullConversation(
      conversationId,
      title,
      messages.map((m) => ({
        role: m.role,
        content: m.content,
        versesCited: m.versesCited,
        crisisResources: m.crisisResources,
        follow_ups: m.follow_ups,
      })),
      locale,
    ).then(() => {
      // BITB-340: the IndexedDB write can settle after unmount / jsdom
      // teardown; a setState then throws "window is not defined".
      if (isMountedRef.current) setHistoryRefresh((n) => n + 1);
    });
  }, [messages, isLoading, conversationId, locale]);

  // Save preference, scoped to the active UI locale, when changed (BITB-115).
  const handleTranslationChange = (code: string) => {
    setSelectedTranslation(code);
    setTranslationPreference(locale, code || null);
  };

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  // BITB-255: the user picked another country in a crisis card. Re-fetch that
  // country's numbers and swap them into the message in place (the persistence
  // effect then saves the new card with the conversation). Resolves false on any
  // failure so the card keeps its old numbers and shows the "next message" note.
  const handleCrisisRegionChange = async (
    index: number,
    region: string,
  ): Promise<boolean> => {
    const current = messages[index]?.crisisResources;
    if (!current) return false;
    try {
      const fresh = await getCrisisResources(region, locale, current.kind);
      setMessages((prev) =>
        prev.map((m, i) =>
          i === index
            ? { ...m, crisisResources: normalizeCrisisResources(fresh) }
            : m,
        ),
      );
      return true;
    } catch {
      return false;
    }
  };

  const handleScrollToBottomClick = () => {
    pinRef.current.done = true;
    setIsUserNearBottom(true);
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  const scrollVersesToBottom = () => {
    versesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  // Scroll detection - track if user is near bottom
  useEffect(() => {
    const container = messagesContainerRef.current;
    if (!container) return;

    const handleScroll = () => {
      const { scrollTop, scrollHeight, clientHeight } = container;
      const distanceFromBottom = scrollHeight - scrollTop - clientHeight;
      setIsUserNearBottom(distanceFromBottom < SCROLL_THRESHOLD);
    };

    // BITB-547: any scroll by the user ends the follow of the current reply.
    const release = () => {
      pinRef.current.done = true;
    };
    const gestures = ["wheel", "touchstart", "pointerdown", "keydown"];

    container.addEventListener("scroll", handleScroll, { passive: true });
    gestures.forEach((g) =>
      container.addEventListener(g, release, { passive: true }),
    );
    return () => {
      container.removeEventListener("scroll", handleScroll);
      gestures.forEach((g) => container.removeEventListener(g, release));
    };
  }, []);

  useEffect(() => {
    // BITB-547 / BITB-542: a reply is brought to the top of the view once, so
    // it can be read from the start. After that, or as soon as the user
    // scrolls (also while waiting for it), the view is left alone. A crisis
    // card is still brought into view once when it arrives. None of this
    // depends on isUserNearBottom: the scroll started by sending clears it.
    const newTurn = pinRef.current.count !== messages.length;
    if (newTurn) {
      pinRef.current = {
        count: messages.length,
        scrolled: false,
        done: false,
        card: false,
      };
    }
    const pin = pinRef.current;
    const last = messages[messages.length - 1];
    const hasReply =
      last?.role === "assistant" &&
      (last.content !== "" || !!last.crisisResources);
    if (!hasReply) {
      if (!pin.done && (newTurn || isUserNearBottom)) scrollToBottom();
      return;
    }
    if (last.crisisResources && !pin.card) {
      pin.card = true;
      pin.scrolled = false;
      pin.done = false;
    }
    const reply = replyRef.current;
    const box = messagesContainerRef.current;
    if (!reply || !box) return;
    const atTop =
      reply.getBoundingClientRect().top <= box.getBoundingClientRect().top + 4;
    if (pin.scrolled && atTop) pin.done = true;
    if (pin.done) {
      // The reply grows under a resting view without any scroll event.
      setIsUserNearBottom(
        box.scrollHeight - box.scrollTop - box.clientHeight < SCROLL_THRESHOLD,
      );
      return;
    }
    pin.scrolled = true;
    reply.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [messages, isUserNearBottom]);

  useEffect(() => {
    scrollVersesToBottom();
  }, [relevantVerses]);

  // Extract verse references mentioned in chat messages
  // Use the pre-computed versesCited field if available (set after streaming completes),
  // otherwise fall back to extracting from content for backwards compatibility
  const referencedVerses = useMemo(() => {
    const allRefs = messages
      .filter((m) => m.role === "assistant")
      .flatMap((m) => {
        // Prefer pre-computed versesCited (more reliable after streaming)
        if (m.versesCited && m.versesCited.length > 0) {
          return m.versesCited;
        }
        // Fallback: extract from content (for older messages or non-streaming)
        return Array.from(extractVerseReferences(m.content));
      });

    return new Set(allRefs);
  }, [messages]);

  // Filter verses based on the toggle
  const displayedVerses = useMemo(() => {
    if (!showOnlyReferenced) {
      return relevantVerses;
    }

    return relevantVerses.filter((verse) =>
      isVerseReferenced(verse, referencedVerses),
    );
  }, [relevantVerses, referencedVerses, showOnlyReferenced]);

  const handleVerseClick = async (
    book: string,
    chapter: number,
    verse: number,
    translation?: string,
  ) => {
    // Priority: provided > user preference > detected > auto
    const useTranslation =
      translation || selectedTranslation || detectedTranslation || undefined;

    setModalError(false);
    setModalOpen(true);
    setModalLoading(true);
    setModalChapter({ book, chapter, verses: [], highlightVerse: verse });

    try {
      const chapterData = await getChapter(
        book,
        chapter,
        useTranslation,
        locale,
      );
      setModalChapter({
        book: chapterData.book,
        localized_book: chapterData.localized_book,
        chapter: chapterData.chapter,
        verses: chapterData.verses,
        highlightVerse: verse,
        translation: chapterData.translation,
        translationName: chapterData.translation_name,
      });
    } catch (error) {
      console.error("Failed to fetch chapter:", error);
      setModalError(true);
    } finally {
      setModalLoading(false);
    }
  };

  const handleCloseModal = () => {
    setModalOpen(false);
    setModalChapter(null);
    setModalError(false);
  };

  const submitMessage = async (content: string) => {
    if (!content.trim() || isLoading) return;

    const userMessageContent = content.trim();
    const userMessage: ChatMessage = {
      role: "user",
      content: userMessageContent,
    };

    setMessages((prev) => [...prev, userMessage]);
    setIsUserNearBottom(true); // Reset auto-scroll when user sends a new message
    setInput("");
    setIsLoading(true);
    setFollowUps([]); // BITB-080: clear chips from the previous turn immediately
    setIsWarmingUp(false);
    setBackendReady(true); // Streaming doesn't have cold start issues with min_replicas=1

    const controller = new AbortController();
    const requestStartedAt = Date.now(); // BITB-398
    abortControllerRef.current = controller;

    // Hoisted out of the try so the catch block can replace the placeholder
    // assistant bubble in place (e.g. on a stall timeout) instead of appending
    // a second bubble next to an empty one.
    let streamedContent = "";
    let assistantMessageIndex = -1;

    try {
      // Convert messages to the API format (without extra fields)
      const apiMessages: Message[] = messages.map((m) => ({
        role: m.role,
        content: m.content,
        ...(m.role === "assistant" && m.follow_ups?.length
          ? { follow_ups: m.follow_ups }
          : {}),
      }));

      // Streaming metadata and content
      let metadata: StreamMetadata | null = null;
      let receivedCompletion = false;

      // Create a placeholder assistant message that will be updated as content streams
      const placeholderMessage: ChatMessage = {
        role: "assistant",
        content: "",
        userMessage: userMessageContent,
      };

      // Add placeholder to messages immediately
      setMessages((prev) => {
        assistantMessageIndex = prev.length; // Will be the index of the new message
        return [...prev, placeholderMessage];
      });

      // Merge the end-of-turn fields into the assistant message. Used for the
      // stream's `completion` event and for a BITB-320 finalize recovery.
      const applyCompletion = (
        done: Pick<
          StreamChunk,
          | "corrected_message"
          | "verses_cited"
          | "resolved_verses"
          | "follow_ups"
          | "citations"
        >,
      ) => {
        // If grounding rewrote a fabricated/mismatched verse quote, swap the
        // streamed text for the authoritative corrected body.
        if (done.corrected_message) {
          streamedContent = done.corrected_message;
          setMessages((prev) => {
            const updated = [...prev];
            const msg = updated[assistantMessageIndex];
            if (msg && msg.role === "assistant") {
              updated[assistantMessageIndex] = {
                ...msg,
                content: streamedContent,
              };
            }
            return updated;
          });
        }
        if (done.verses_cited) {
          const serverCited = (done.verses_cited as string[]).map((v: string) =>
            v.toLowerCase(),
          );
          setMessages((prev) => {
            const updated = [...prev];
            const msg = updated[assistantMessageIndex];
            if (msg && msg.role === "assistant") {
              updated[assistantMessageIndex] = {
                ...msg,
                versesCited: serverCited,
              };
            }
            return updated;
          });
        }
        // Merge the backend-resolved cited verses into the pool so the
        // "Cited" filter surfaces them even when they fell outside the
        // semantic search (common on follow-up questions).
        if (done.resolved_verses?.length) {
          setRelevantVerses((prev) => mergeVerses(prev, done.resolved_verses));
        }
        // BITB-080: absent when suppressed (crisis/off-topic/error turns) or
        // on an older backend -- render nothing rather than an empty row.
        if (done.follow_ups?.length) {
          const turnFollowUps = done.follow_ups;
          setFollowUps(turnFollowUps);
          setMessages((prev) => {
            const updated = [...prev];
            const msg = updated[assistantMessageIndex];
            if (msg && msg.role === "assistant") {
              updated[assistantMessageIndex] = {
                ...msg,
                follow_ups: turnFollowUps,
              };
            }
            return updated;
          });
        }
        if (done.citations) {
          setMessages((prev) => {
            const updated = [...prev];
            const msg = updated[assistantMessageIndex];
            if (msg && msg.role === "assistant") {
              updated[assistantMessageIndex] = {
                ...msg,
                citations: done.citations,
              };
            }
            return updated;
          });
        }
      };

      const updateAssistant = (patch: Partial<ChatMessage>) => {
        setMessages((prev) => {
          const updated = [...prev];
          const msg = updated[assistantMessageIndex];
          if (msg && msg.role === "assistant") {
            updated[assistantMessageIndex] = { ...msg, ...patch };
          }
          return updated;
        });
      };

      // BITB-320: the stream ended without `completion` but some text arrived.
      // Keep the text and ask the server for the missing chips/verses: one
      // attempt plus one silent retry. Never called after a user Stop.
      const recoverCompletion = async (reason: FinalizeReason) => {
        const finalizeBase = {
          message: userMessageContent,
          assistantText: streamedContent,
          history: apiMessages,
          preferredTranslation: selectedTranslation || undefined,
          language: locale,
          sessionId,
          messageId: metadata?.message_id,
          reason,
          signal: controller.signal,
        };
        let result: Awaited<ReturnType<typeof finalizeMessage>> | null = null;
        if (streamedContent.length <= MAX_FINALIZE_ASSISTANT_CHARS) {
          for (let attempt = 0; attempt < 2 && !result; attempt++) {
            if (attempt > 0) {
              await new Promise((r) => setTimeout(r, FINALIZE_RETRY_DELAY_MS));
            }
            if (controller.signal.aborted) return;
            try {
              result = await finalizeMessage(finalizeBase);
            } catch {
              result = null;
            }
          }
        }
        if (controller.signal.aborted) return;
        if (result) {
          applyCompletion(result);
          if (result.truncated) updateAssistant({ interrupted: true });
          return;
        }
        // Finalize failed: keep the text, hide any trailer, and offer Continue.
        streamedContent = stripTrailer(streamedContent);
        updateAssistant({
          content: streamedContent,
          versesCited: Array.from(extractVerseReferences(streamedContent)),
          interrupted: true,
        });
      };

      // Why the stream ended without a completion event (BITB-320).
      let recoveryReason: FinalizeReason = "eof";

      // Send the active UI locale so the backend replies in it. If the user
      // types in a different language the backend returns a language_suggestion
      // and we surface a dismissible switch banner.
      try {
        for await (const chunk of streamMessage(
          userMessageContent,
          apiMessages,
          {
            preferredTranslation: selectedTranslation || undefined,
            sessionId,
            language: locale,
            signal: controller.signal,
          },
        )) {
          if (controller.signal.aborted) break;
          if (chunk.type === "error") {
            // BITB-320: an error after content keeps the text and recovers.
            if (streamedContent.trim() !== "") {
              recoveryReason = "error_event";
              break;
            }
            throw new Error(chunk.error || "Stream error");
          }

          if (chunk.type === "crisis_resources") {
            // BITB-255: first event of a crisis turn. Attach to the placeholder
            // assistant message; it is spread-preserved by every later update,
            // including the stop/error paths, so the card never disappears.
            // BITB-433: a missing / null / malformed payload still shows the
            // card (heading + 112 hint), because the server relies on it.
            const resources = normalizeCrisisResources(chunk.resources);
            setMessages((prev) => {
              const updated = [...prev];
              const msg = updated[assistantMessageIndex];
              if (msg && msg.role === "assistant") {
                updated[assistantMessageIndex] = {
                  ...msg,
                  crisisResources: resources,
                };
              }
              return updated;
            });
          } else if (chunk.type === "metadata") {
            // Received metadata - update state with verses and message_id
            metadata = {
              message_id: chunk.message_id!,
              scripture_context: chunk.scripture_context,
              provider: chunk.provider!,
              model: chunk.model!,
              detected_translation: chunk.detected_translation,
              translation_info: chunk.translation_info,
              language_suggestion: chunk.language_suggestion ?? null,
            };

            // Surface a language-switch suggestion when the backend detected a
            // different (and supported) language than the active UI locale.
            if (
              chunk.language_suggestion &&
              chunk.language_suggestion !== locale &&
              localeLabels[chunk.language_suggestion]
            ) {
              setLanguageSuggestion(chunk.language_suggestion);
              setLanguageSuggestionDismissed(false);
            }

            // Update detected translation
            if (chunk.detected_translation) {
              setDetectedTranslation(chunk.detected_translation);
            }

            // Append relevant verses immediately (verses appear before text starts)
            if (chunk.scripture_context?.verses) {
              setRelevantVerses((prev) => [
                ...prev,
                ...(chunk.scripture_context?.verses || []),
              ]);
            }

            // Update the placeholder message with metadata (immutable update)
            setMessages((prev) => {
              const updated = [...prev];
              const msg = updated[assistantMessageIndex];
              if (msg && msg.role === "assistant") {
                updated[assistantMessageIndex] = {
                  ...msg,
                  messageId: metadata!.message_id,
                  model: metadata!.model,
                };
              }
              return updated;
            });
          } else if (chunk.type === "content") {
            // Received content chunk - append to streaming message
            streamedContent += chunk.content || "";

            // Update the message content in real-time using immutable update
            // so React detects the change and referencedVerses useMemo re-runs
            setMessages((prev) => {
              const updated = [...prev];
              const msg = updated[assistantMessageIndex];
              if (msg && msg.role === "assistant") {
                updated[assistantMessageIndex] = {
                  ...msg,
                  content: streamedContent,
                };
              }
              return updated;
            });
          } else if (chunk.type === "completion") {
            receivedCompletion = true;
            applyCompletion(chunk);
          }
        }
      } catch (streamError) {
        // BITB-320: network/timeout failure AFTER content was received is
        // recoverable. Aborts, deliberate server rejections and no-content
        // failures keep their existing handling in the outer catch.
        const recoverable =
          !controller.signal.aborted &&
          streamedContent.trim() !== "" &&
          !(
            streamError instanceof DOMException &&
            streamError.name === "AbortError"
          ) &&
          !(streamError instanceof ContentBlockedError) &&
          !(streamError instanceof SessionLimitError) &&
          !(streamError instanceof MessageTooLongError) &&
          !(streamError instanceof VerificationError);
        if (!recoverable) throw streamError;
        recoveryReason =
          streamError instanceof StreamTimeoutError
            ? "timeout"
            : "network_error";
      }

      // BITB-340: unmounted mid-stream — nothing left to update.
      if (!isMountedRef.current) return;

      // BITB-398: record how long the answer took, for feedback metadata.
      updateAssistant({ responseTimeMs: Date.now() - requestStartedAt });

      // Resilience guard: the stream completed without error but no content
      // arrived (empty LLM output, or chunks lost upstream). Don't leave the
      // user staring at a blank assistant bubble — replace it with a clear,
      // warm message inviting them to try again. A user-initiated stop is
      // excluded: that keeps whatever (possibly empty) partial text silently.
      if (!controller.signal.aborted && streamedContent.trim() === "") {
        setMessages((prev) => {
          const updated = [...prev];
          const msg = updated[assistantMessageIndex];
          if (msg && msg.role === "assistant") {
            updated[assistantMessageIndex] = {
              ...msg,
              content: tChat("errorConnection"),
            };
          }
          return updated;
        });
        abortControllerRef.current = null;
        setIsLoading(false);
        return;
      }

      // BITB-320: no completion event. A user Stop keeps the partial text as is
      // (client-side verse refs only); anything else asks the server to finalize.
      if (!receivedCompletion) {
        if (controller.signal.aborted) {
          updateAssistant({
            versesCited: Array.from(extractVerseReferences(streamedContent)),
          });
        } else {
          await recoverCompletion(recoveryReason);
        }
      }

      if (!isMountedRef.current) return;

      // Stream complete - increment interaction count for church finder
      setInteractionCount((prev) => {
        const newCount = prev + 1;
        // After 3-5 exchanges, randomly decide to show inline prompt
        if (
          !inlinePromptShown &&
          !inlinePromptDismissed &&
          newCount >= 3 &&
          inlinePromptIndex === null
        ) {
          const chance = Math.min(0.4 + (newCount - 3) * 0.2, 0.8);
          if (Math.random() < chance) {
            setInlinePromptIndex(messages.length + 1);
            setInlinePromptShown(true);
          }
        }
        return newCount;
      });

      abortControllerRef.current = null;
      setIsLoading(false);
    } catch (error) {
      abortControllerRef.current = null;
      // BITB-340: unmounted (navigation / teardown) — skip all state updates
      // and the error log; the abort or stream failure is expected.
      if (!isMountedRef.current) return;
      // User-initiated cancellation: keep partial content, don't show an error.
      if (
        controller.signal.aborted ||
        (error instanceof DOMException && error.name === "AbortError")
      ) {
        setIsWarmingUp(false);
        setIsLoading(false);
        return;
      }
      console.error("Failed to send message:", error);
      setIsWarmingUp(false);

      // Surface an error to the user. If an empty placeholder assistant bubble
      // is already on screen (the common case — the error fires before or
      // mid-stream), replace it in place so the user never sees a blank bubble
      // sitting next to an error bubble; otherwise append a fresh message.
      const showError = (content: string) => {
        setMessages((prev) => {
          const existing = prev[assistantMessageIndex];
          if (
            existing &&
            existing.role === "assistant" &&
            existing.content === ""
          ) {
            const updated = [...prev];
            updated[assistantMessageIndex] = { ...existing, content };
            return updated;
          }
          return [...prev, { role: "assistant", content }];
        });
      };

      // Handle session limit error specifically
      if (error instanceof SessionLimitError) {
        showError(
          tChat("sessionLimitMessage", {
            max: error.limit ?? sessionMaxRequests,
          }),
        );
        setShowSessionLimitButton(true);
        setIsLoading(false);
        return;
      }

      // Safety system blocked the message — show a warm notification
      // inviting the user to rephrase and to get in touch if something feels wrong.
      if (error instanceof ContentBlockedError) {
        showError(tChat("contentBlockedMessage"));
        setIsLoading(false);
        return;
      }

      // Stream stalled (no data within the inactivity window) — tell the user
      // it was interrupted rather than leaving them on a silent empty bubble.
      if (error instanceof StreamTimeoutError) {
        showError(tChat("errorTimeout"));
        setIsLoading(false);
        return;
      }

      // Backend rejected an over-long message (422) — tell the user to shorten
      // it instead of showing a misleading connection error.
      if (error instanceof MessageTooLongError) {
        showError(tChat("messageTooLong", { max: maxMessageLength }));
        setIsLoading(false);
        return;
      }

      // Turnstile couldn't verify the request (403) even after a retry — tell
      // the user it's a verification hiccup that a quick retry usually fixes,
      // rather than a generic connection failure.
      if (error instanceof VerificationError) {
        showError(tChat("errorVerification"));
        setIsLoading(false);
        return;
      }

      showError(tChat("errorConnection"));
      setIsLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitMessage(input);
  };

  const handleStop = () => {
    abortControllerRef.current?.abort();
  };

  // Auto-resize the chat textarea up to a cap so multi-line input grows
  // naturally as the user types and shrinks back when content is removed.
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    const max = 160; // ~8 lines
    el.style.height = `${Math.min(el.scrollHeight, max)}px`;
  }, [input]);

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    // Enter sends, Shift+Enter inserts a newline. Don't interfere while the IME
    // is composing (e.g. CJK input) — that Enter is for the composer to commit.
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (!isLoading) {
        void submitMessage(input);
      }
    }
  };

  // BITB-119: starting or switching conversation silences any answer being read
  // aloud (messages are keyed by index, so their unmount cleanup alone is not enough).
  useStopSpeechOnChange(conversationId);

  const handleNewChat = () => {
    setMessages([]);
    setRelevantVerses([]);
    setFollowUps([]); // BITB-080: no stale chips across a chat/session switch
    setDetectedTranslation(null);
    setLanguageSuggestion(null);
    setLanguageSuggestionDismissed(false);
    setInteractionCount(0);
    setChurchFinderDismissed(false);
    setInlinePromptShown(false);
    setInlinePromptDismissed(false);
    setInlinePromptIndex(null);
    setFeedbackGiven({});
    setFeedbackError(null);
    setMobileVersesOpen(false);
    setShowSessionLimitButton(false);
    setConversationId(generateSessionId()); // New conversation, same persistent session
  };

  // Open a past conversation from local history. Loads its messages and resets
  // the transient UI state, mirroring handleNewChat but keeping the thread.
  const handleSelectConversation = async (id: string) => {
    if (id === conversationId) return;
    const stored = await getMessages(id);
    // Another conversation may hold as many messages: follow it afresh.
    pinRef.current.count = -1;
    setRelevantVerses([]);
    setFollowUps([]); // BITB-080: no stale chips across a chat/session switch
    setDetectedTranslation(null);
    setLanguageSuggestion(null);
    setLanguageSuggestionDismissed(false);
    setInteractionCount(0);
    setChurchFinderDismissed(false);
    setInlinePromptShown(false);
    setInlinePromptDismissed(false);
    setInlinePromptIndex(null);
    setFeedbackGiven({});
    setFeedbackError(null);
    setMobileVersesOpen(false);
    setShowSessionLimitButton(false);
    setConversationId(id);
    const restored = stored.map(storedToChatMessage);
    restoredMessagesRef.current = restored;
    setMessages(restored);
  };

  // BITB-118: the non-destructive default for a session-limit hit. Rotates
  // only the rate-limit key (a fresh session_id gets a fresh server-side
  // quota) — unlike handleNewSession below, it deliberately does NOT touch
  // messages/conversationId/verses/etc., so the visible thread survives and
  // the very next send just works (no more 429).
  const handleContinueConversation = () => {
    const newSessionId = resetSessionId(); // generate + persist new ID
    setSessionId(newSessionId); // update state so next API call uses it
    setShowSessionLimitButton(false);
  };

  const handleNewSession = () => {
    const newSessionId = resetSessionId(); // generate + persist new ID
    setSessionId(newSessionId); // update state so next API call uses it
    setMessages([]);
    setRelevantVerses([]);
    setFollowUps([]); // BITB-080: no stale chips across a chat/session switch
    setDetectedTranslation(null);
    setLanguageSuggestion(null);
    setLanguageSuggestionDismissed(false);
    setInteractionCount(0);
    setChurchFinderDismissed(false);
    setInlinePromptShown(false);
    setInlinePromptDismissed(false);
    setInlinePromptIndex(null);
    setFeedbackGiven({});
    setFeedbackError(null);
    setMobileVersesOpen(false);
    setShowSessionLimitButton(false);
    setConversationId(generateSessionId()); // Reset conversation and session
  };

  const handleLanguageSwitch = () => {
    if (!languageSuggestion) return;
    markFreshChat(); // BITB-331: new language, new chat
    router.replace(pathname, { locale: languageSuggestion });
  };

  const handleLanguageSuggestionDismiss = () => {
    setLanguageSuggestionDismissed(true);
  };

  // Handle feedback submission. Called once per rating by FeedbackControls,
  // after the inline rethink window elapses (or the user sends a comment).
  const handleFeedbackSubmit = async (
    messageId: string,
    rating: "positive" | "negative",
    comment: string,
    reason?: string,
  ) => {
    const message = messages.find((m) => m.messageId === messageId);
    if (!message || message.role !== "assistant") return;

    try {
      const feedbackRequest: FeedbackRequest = {
        message_id: messageId,
        rating,
        comment: comment || undefined,
        user_message: message.userMessage || "",
        assistant_response: message.content,
        verses_cited: message.versesCited,
        model_used: message.model,
        response_time_ms: message.responseTimeMs,
        session_id: sessionId,
        reason,
      };

      await submitFeedback(feedbackRequest);

      // Mark feedback as given for this message
      setFeedbackGiven((prev) => ({ ...prev, [messageId]: rating }));
    } catch (error) {
      console.error("Failed to submit feedback:", error);
      // Show error but still mark as given to prevent duplicate attempts
      setFeedbackError(tFeedback("toastError"));
      setFeedbackGiven((prev) => ({ ...prev, [messageId]: rating }));
      // Auto-dismiss error after 5 seconds
      setTimeout(() => setFeedbackError(null), 5000);
    }
  };

  // Handle inline church finder prompt actions
  const handleInlinePromptClick = () => {
    setChurchFinderModalOpen(true);
    setInlinePromptDismissed(true);
  };

  const handleInlinePromptDismiss = () => {
    setInlinePromptDismissed(true);
  };

  // Determine if inline prompt should be visible
  const showInlinePrompt =
    inlinePromptIndex !== null &&
    !inlinePromptDismissed &&
    messages.length >= inlinePromptIndex;

  const [suggestedPrompts, setSuggestedPrompts] = useState<string[]>([]);
  useEffect(() => {
    const allPrompts = Array.from({ length: 100 }, (_, i) =>
      tWelcome(`prompt${i + 1}`),
    );
    const shuffled = [...allPrompts];
    for (let i = shuffled.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
    }
    setSuggestedPrompts(shuffled.slice(0, 4));
  }, [tWelcome]);

  return (
    <main
      className="flex h-dvh"
      // #1224: follows the visual viewport while the iOS keyboard is open
      // (falls back to 100dvh everywhere else), so the message list scrolls,
      // not the page.
      style={{ height: "var(--chat-viewport-height, 100dvh)" }}
    >
      {/* Main Chat Area */}
      <div className="flex-1 min-w-0 w-full flex flex-col max-w-4xl mx-auto overflow-x-clip">
        {/* Header */}
        <header className="sticky top-0 z-10 bg-white/80 backdrop-blur-sm border-b border-primary-100 px-3 py-3 sm:px-6 sm:py-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 sm:gap-3 min-w-0">
              <MainMenu
                onOpenHistory={() => setHistoryOpen(true)}
                onOpenChurchFinder={() => setChurchFinderModalOpen(true)}
                translations={translations}
                activeTranslationCode={activeTranslationCode}
                onSelectTranslation={handleTranslationChange}
                onOpenContact={() => setContactOpen(true)}
              />
              <Book className="w-8 h-8 text-primary-600 hidden sm:block shrink-0" />
              <div className="min-w-0">
                <p
                  dir="ltr"
                  className="text-lg sm:text-xl font-semibold text-gray-800 truncate"
                >
                  {tHeader("title")}
                </p>
                <p className="text-sm text-gray-500 hidden sm:block">
                  {tHeader("subtitle")}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2 sm:gap-3 shrink-0">
              {/* Official app on Google Play — primary call to action */}
              <Link
                href="/app"
                title={tHeader("appCta")}
                className="relative flex items-center gap-1.5 sm:gap-2 px-3 sm:px-4 py-2 text-sm font-semibold text-white bg-teal-600 hover:bg-teal-700 rounded-full shadow-xs hover:shadow-sm transition-all"
              >
                <Smartphone className="w-4 h-4 shrink-0" />
                <span className="hidden sm:inline">{tHeader("appCta")}</span>
              </Link>

              {/* Language Switcher — hidden on mobile (also in the hamburger menu) */}
              <div
                className="hidden sm:flex"
                data-testid="header-language-switcher"
              >
                <LanguageSwitcher />
              </div>

              {/* Bible Version Chip — prominent amber badge; click opens native translation dropdown */}
              <div
                className={`relative inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1.5 focus-within:ring-2 focus-within:ring-amber-400 ${
                  translations.length === 0
                    ? "border-gray-200 bg-gray-100 cursor-not-allowed"
                    : "border-amber-300 bg-amber-50 hover:bg-amber-100 cursor-pointer"
                }`}
                title={tHeader("bibleVersion")}
              >
                <Book
                  className={`w-3.5 h-3.5 shrink-0 ${translations.length === 0 ? "text-gray-400" : "text-amber-700"}`}
                />
                <span
                  className={`text-xs font-medium max-w-[5rem] sm:max-w-[8rem] truncate ${translations.length === 0 ? "text-gray-400" : "text-amber-800"}`}
                >
                  {activeTranslation
                    ? activeTranslation.short_name
                    : tHeader("bibleVersion")}
                </span>
                <ChevronDown
                  className={`w-3 h-3 shrink-0 ${translations.length === 0 ? "text-gray-400" : "text-amber-600"}`}
                />
                {/* Native select is invisible but handles click-to-open and keyboard navigation */}
                <select
                  value={activeTranslationCode}
                  onChange={(e) => handleTranslationChange(e.target.value)}
                  disabled={translations.length === 0}
                  aria-label={tHeader("bibleVersion")}
                  className="absolute inset-0 w-full h-full opacity-0 cursor-pointer disabled:cursor-not-allowed"
                >
                  <option value="">{tHeader("bibleVersion")}</option>
                  {translations.map((t) => (
                    <option key={t.code} value={t.code}>
                      {t.language} - {t.short_name}
                    </option>
                  ))}
                </select>
              </div>
              <button
                onClick={handleNewChat}
                aria-label={tHeader("newChat")}
                className="flex items-center gap-2 px-2 sm:px-3 py-2 text-sm text-gray-600 hover:text-gray-800 hover:bg-gray-100 rounded-lg transition-colors"
              >
                <RefreshCw className="w-4 h-4" />
                <span className="hidden md:inline">{tHeader("newChat")}</span>
              </button>
            </div>
          </div>
        </header>

        {/* Backend warming-up notification */}
        {backendReady === false && (
          <div className="mx-3 sm:mx-6 mt-3 bg-amber-50 border border-amber-200 text-amber-800 px-4 py-3 rounded-lg flex items-center gap-3">
            <Loader2 className="w-4 h-4 animate-spin shrink-0" />
            <span className="text-sm">{tChat("backendWarmingUp")}</span>
          </div>
        )}

        {/* Messages Area */}
        <div
          ref={messagesContainerRef}
          className="flex-1 overflow-y-auto px-3 py-4 sm:px-6 sm:py-6"
        >
          {messages.length === 0 ? (
            // min-h-full, not h-full: with the launch banner a short screen
            // overflows, and a fixed height would clip the top of the column.
            <div className="flex flex-col items-center justify-center min-h-full text-center">
              <AppLaunchBanner />
              <Book className="w-16 h-16 text-primary-300 mb-4" />
              {heroContent ?? (
                <>
                  <h1 className="text-2xl font-serif text-gray-700 mb-2">
                    {tWelcome("heading")}
                  </h1>
                  <p className="text-gray-500 max-w-md mb-8">
                    {tWelcome("description")}
                  </p>
                </>
              )}

              {/* Security check loading indicator */}
              {turnstileBlocked && (
                <div className="flex items-center gap-2 text-sm text-gray-400 mb-4">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Preparing secure connection...</span>
                </div>
              )}

              {/* Suggested Prompts */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 w-full max-w-lg">
                {suggestedPrompts.map((prompt, index) => (
                  <button
                    key={index}
                    onClick={() => submitMessage(prompt)}
                    disabled={turnstileBlocked}
                    className="text-start px-4 py-3 bg-white border border-primary-200 rounded-lg text-sm text-gray-700 hover:border-primary-400 hover:bg-primary-50 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {prompt}
                  </button>
                ))}
              </div>

              {/* Official app invitation, linking to the store badges on /app */}
              <Link
                href="/app"
                className="group mt-8 flex items-center gap-3 sm:gap-4 max-w-lg mx-auto px-4 py-3 sm:px-5 sm:py-4 bg-teal-50 border border-teal-200 rounded-xl hover:border-teal-400 hover:bg-teal-100/70 transition-colors text-start"
              >
                <Image
                  src="/app-icon.png"
                  alt={tWelcome("appTitle")}
                  width={40}
                  height={40}
                  className="shrink-0 w-10 h-10 rounded-xl"
                />
                <span className="flex-1 min-w-0">
                  <span className="block font-semibold text-teal-900">
                    {tWelcome("appTitle")}
                  </span>
                  <span className="block text-sm text-teal-700">
                    {tWelcome(
                      appStoreState() === "live"
                        ? "appBodyLive"
                        : "appBodyComingSoon",
                    )}
                  </span>
                </span>
                <ArrowRight className="w-5 h-5 text-teal-600 shrink-0 group-hover:translate-x-0.5 transition-transform" />
              </Link>
            </div>
          ) : (
            <div className="space-y-6">
              {messages.map((message, index) => (
                <div
                  key={index}
                  ref={
                    index === messages.length - 1 &&
                    message.role === "assistant"
                      ? replyRef
                      : undefined
                  }
                >
                  {/* BITB-255: crisis contacts pinned ABOVE the reply. */}
                  {message.role === "assistant" && message.crisisResources && (
                    <CrisisResourcesCard
                      resources={message.crisisResources}
                      onRegionChange={(region) =>
                        handleCrisisRegionChange(index, region)
                      }
                    />
                  )}
                  <ChatMessage
                    message={{
                      role: message.role,
                      content: message.content,
                      citations: message.citations,
                    }}
                    messageId={message.messageId}
                    isStreaming={isLoading && index === messages.length - 1}
                    userMessage={message.userMessage}
                    onVerseClick={handleVerseClick}
                    onSubmitFeedback={
                      message.messageId
                        ? (rating, comment, reason) =>
                            handleFeedbackSubmit(
                              message.messageId!,
                              rating,
                              comment,
                              reason,
                            )
                        : undefined
                    }
                    feedbackGiven={
                      message.messageId
                        ? feedbackGiven[message.messageId] || null
                        : null
                    }
                  />
                  {/* Show inline church finder prompt after the designated message */}
                  {showInlinePrompt && index + 1 === inlinePromptIndex && (
                    <ChurchFinderInlinePrompt
                      onFindChurch={handleInlinePromptClick}
                      onDismiss={handleInlinePromptDismiss}
                    />
                  )}
                  {/* BITB-320: the reply was cut off; offer to continue it. */}
                  {message.role === "assistant" && message.interrupted && (
                    <div
                      role="status"
                      data-testid="interrupted-note"
                      className="mt-2 flex flex-wrap items-center gap-3 text-sm text-gray-600 dark:text-gray-400"
                    >
                      <span>{tChat("interruptedNote")}</span>
                      {index === messages.length - 1 && !isLoading && (
                        <button
                          type="button"
                          onClick={() =>
                            void submitMessage(tChat("continuePrompt"))
                          }
                          disabled={turnstileBlocked}
                          className="min-h-[44px] min-w-[44px] rounded-lg border border-indigo-600 px-4 py-2 font-medium text-indigo-700 hover:bg-indigo-50 disabled:opacity-50 dark:border-indigo-400 dark:text-indigo-300 dark:hover:bg-gray-800"
                        >
                          {tChat("continueButton")}
                        </button>
                      )}
                    </div>
                  )}
                  {/* BITB-080: chips under the LATEST assistant message only --
                      structural via the index check, not extra per-message state. */}
                  {index === messages.length - 1 &&
                    message.role === "assistant" &&
                    !isLoading &&
                    followUpsEnabled() && (
                      <FollowUpSuggestions
                        suggestions={followUps}
                        onSelect={(suggestion) =>
                          void submitMessage(suggestion)
                        }
                        disabled={turnstileBlocked}
                        label={tChat("followUpsLabel")}
                      />
                    )}
                </div>
              ))}

              {isLoading && (
                <div className="flex items-center gap-3 text-gray-500">
                  <Loader2 className="w-5 h-5 animate-spin" />
                  <span>
                    {isWarmingUp
                      ? tChat("loadingWarmup")
                      : tChat("loadingSearch")}
                  </span>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>
          )}
        </div>

        {/* Input Area — below lg the composer is the last thing on screen
            (#1224): the disclaimer and Church Finder banner are reordered
            above it, and the footer links / contact form move to the menu. */}
        <div
          data-testid="chat-input-area"
          className="sticky bottom-0 flex flex-col bg-white border-t border-gray-200 px-3 py-3 sm:px-6 sm:py-4"
        >
          {/* Session Limit Buttons: "Continue" (non-destructive, keeps the
              visible thread) is the primary default; "Start New Session"
              (wipes the thread) stays available as a secondary, explicit
              opt-in for a genuine clean slate. */}
          {showSessionLimitButton && (
            <div className="mb-4 flex flex-col sm:flex-row justify-center gap-2">
              <button
                onClick={handleContinueConversation}
                className="px-6 py-3 bg-primary-600 text-white rounded-xl hover:bg-primary-700 transition-colors flex items-center gap-2 justify-center"
              >
                <RefreshCw className="w-5 h-5" />
                {tChat("continueConversation")}
              </button>
              <button
                onClick={handleNewSession}
                className="px-6 py-3 bg-white border border-gray-300 text-gray-700 rounded-xl hover:bg-gray-50 transition-colors flex items-center gap-2 justify-center"
              >
                <RefreshCw className="w-5 h-5" />
                {tChat("startNewSession")}
              </button>
            </div>
          )}

          {/* Language-mismatch suggestion */}
          {showLanguageSuggestion && (
            <LanguageSwitchSuggestion
              suggestedLocale={languageSuggestion}
              onSwitch={handleLanguageSwitch}
              onDismiss={handleLanguageSuggestionDismiss}
            />
          )}

          <form onSubmit={handleSubmit} className="flex gap-3 items-end">
            <textarea
              ref={textareaRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleInputKeyDown}
              placeholder={tChat("inputPlaceholder")}
              rows={1}
              maxLength={maxMessageLength}
              className="flex-1 px-4 py-3 border border-gray-300 rounded-xl focus:outline-hidden focus:ring-2 focus:ring-primary-500 focus:border-transparent resize-none overflow-y-auto leading-6"
              disabled={showSessionLimitButton}
            />
            {isLoading ? (
              <button
                type="button"
                onClick={handleStop}
                aria-label={tChat("stopGenerating")}
                title={tChat("stopGenerating")}
                className="px-6 py-3 bg-gray-700 text-white rounded-xl hover:bg-gray-800 transition-colors flex items-center gap-2"
              >
                <Square className="w-5 h-5" fill="currentColor" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={
                  !input.trim() || showSessionLimitButton || turnstileBlocked
                }
                className="px-6 py-3 bg-primary-600 text-white rounded-xl hover:bg-primary-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
              >
                <Send className="w-5 h-5" />
              </button>
            )}
          </form>
          {/* Character counter — surfaces only as the user nears the limit so
              they understand why a long message can't grow further. */}
          {input.length >= maxMessageLength * 0.8 && (
            <p
              className={`text-xs mt-1 text-end ${
                input.length >= maxMessageLength
                  ? "text-red-500"
                  : "text-gray-400"
              }`}
              aria-live="polite"
            >
              {input.length}/{maxMessageLength}
            </p>
          )}
          <p
            data-testid="chat-disclaimer"
            className="order-first mb-2 lg:order-none lg:mb-0 lg:mt-2 text-xs text-gray-400 text-center"
          >
            {tChat("disclaimer")}
          </p>

          {/* Church Finder Banner — above the composer below lg */}
          {showChurchFinderBanner && (
            <div className="order-first mb-2 lg:order-none lg:mb-0 [&>div]:mt-0 lg:[&>div]:mt-3">
              <ChurchFinderBanner
                onFindChurch={() => setChurchFinderModalOpen(true)}
                onDismiss={() => setChurchFinderDismissed(true)}
              />
            </div>
          )}

          {/* Desktop only (#1224): compact footer link row (BITB-079) and the
              inline contact form. Below lg both live in the main menu so they
              are not tapped by accident right under the composer. */}
          <div data-testid="chat-desktop-extras" className="hidden lg:block">
            <ChatFooterLinks />
            <ContactForm />
          </div>
        </div>
      </div>

      {/* Sidebar - Relevant Verses */}
      {relevantVerses.length > 0 && (
        <aside className="hidden lg:flex lg:flex-col w-80 border-s border-gray-200 bg-white/50">
          <div className="p-4 border-b border-gray-200">
            <div className="flex items-center justify-between mb-2">
              <h3 className="font-semibold text-gray-700">
                {tVerses("scriptureReferences")}
              </h3>
              <span className="text-xs text-gray-400">
                {tVerses("verseCount", { count: displayedVerses.length })}
              </span>
            </div>
            {/* Filter Toggle */}
            <div className="flex items-center gap-2">
              <button
                onClick={() => setShowOnlyReferenced(true)}
                className={`flex-1 text-xs px-2 py-1.5 rounded-s-md border transition-colors ${
                  showOnlyReferenced
                    ? "bg-primary-100 border-primary-300 text-primary-700 font-medium"
                    : "bg-white border-gray-200 text-gray-500 hover:bg-gray-50"
                }`}
              >
                {tVerses("referenced")}
              </button>
              <button
                onClick={() => setShowOnlyReferenced(false)}
                className={`flex-1 text-xs px-2 py-1.5 rounded-e-md border-t border-e border-b transition-colors ${
                  !showOnlyReferenced
                    ? "bg-primary-100 border-primary-300 text-primary-700 font-medium"
                    : "bg-white border-gray-200 text-gray-500 hover:bg-gray-50"
                }`}
              >
                {tVerses("allRelated", { count: relevantVerses.length })}
              </button>
            </div>
          </div>
          <div className="flex-1 overflow-y-auto p-4">
            {displayedVerses.length > 0 ? (
              <div className="space-y-3">
                {displayedVerses.map((verse, index) => (
                  <VerseCard
                    key={index}
                    verse={verse}
                    onClick={() =>
                      handleVerseClick(
                        verse.book,
                        verse.chapter,
                        verse.verse,
                        verse.translation,
                      )
                    }
                  />
                ))}
                <div ref={versesEndRef} />
              </div>
            ) : (
              <div className="text-center text-gray-500 text-sm py-8">
                <Filter className="w-8 h-8 mx-auto mb-2 text-gray-300" />
                <p>{tVerses("noVersesReferenced")}</p>
                <p className="text-xs mt-1">
                  {tVerses("noVersesReferencedHint")}
                </p>
                {relevantVerses.length > 0 && (
                  <button
                    className="mt-3 text-xs text-amber-600 hover:text-amber-700 underline"
                    onClick={() => setShowOnlyReferenced(false)}
                  >
                    {tVerses("allRelated", { count: relevantVerses.length })}
                  </button>
                )}
              </div>
            )}
          </div>
        </aside>
      )}

      {/* Scroll to bottom button - appears when user scrolls up during streaming */}
      {!isUserNearBottom && messages.length > 0 && (
        <button
          onClick={handleScrollToBottomClick}
          className="fixed bottom-[calc(8rem+env(safe-area-inset-bottom))] lg:bottom-24 left-1/2 -translate-x-1/2 z-30 flex items-center gap-2 px-4 py-2 bg-gray-800/90 text-white rounded-full shadow-lg hover:bg-gray-900 transition-colors backdrop-blur-sm"
          aria-label={tChat("scrollToBottom")}
        >
          <ChevronDown className="w-4 h-4" />
          <span className="text-sm font-medium">{tChat("scrollToBottom")}</span>
        </button>
      )}

      {/* Mobile FAB for verse references — sits just above the pinned input
          area (its old bottom-28 slot was the footer-link gutter, #1224). */}
      {relevantVerses.length > 0 && (
        <button
          onClick={() => setMobileVersesOpen(true)}
          className="lg:hidden fixed bottom-[calc(8rem+env(safe-area-inset-bottom))] end-4 z-40 flex items-center gap-2 px-4 py-3 bg-primary-600 text-white rounded-full shadow-lg hover:bg-primary-700 transition-colors"
          aria-label={tVerses("showScriptureReferences")}
        >
          <BookOpen className="w-5 h-5" />
          <span className="text-sm font-medium">{displayedVerses.length}</span>
        </button>
      )}

      {/* Mobile slide-over panel for verses */}
      {mobileVersesOpen && (
        <div className="lg:hidden fixed inset-0 z-40">
          {/* Backdrop */}
          <div
            className="absolute inset-0 bg-black/30"
            onClick={() => setMobileVersesOpen(false)}
          />
          {/* Panel */}
          <div className="absolute end-0 top-0 bottom-0 w-80 max-w-[85vw] bg-white shadow-xl flex flex-col animate-in slide-in-from-right duration-200">
            <div className="p-4 border-b border-gray-200">
              <div className="flex items-center justify-between mb-2">
                <h3 className="font-semibold text-gray-700">
                  {tVerses("scriptureReferences")}
                </h3>
                <button
                  onClick={() => setMobileVersesOpen(false)}
                  className="p-1.5 hover:bg-gray-100 rounded-lg transition-colors"
                  aria-label={tVerses("close")}
                >
                  <X className="w-5 h-5 text-gray-500" />
                </button>
              </div>
              <span className="text-xs text-gray-400">
                {tVerses("verseCount", { count: displayedVerses.length })}
              </span>
              {/* Filter Toggle */}
              <div className="flex items-center gap-2 mt-2">
                <button
                  onClick={() => setShowOnlyReferenced(true)}
                  className={`flex-1 text-xs px-2 py-1.5 rounded-s-md border transition-colors ${
                    showOnlyReferenced
                      ? "bg-primary-100 border-primary-300 text-primary-700 font-medium"
                      : "bg-white border-gray-200 text-gray-500 hover:bg-gray-50"
                  }`}
                >
                  {tVerses("referenced")}
                </button>
                <button
                  onClick={() => setShowOnlyReferenced(false)}
                  className={`flex-1 text-xs px-2 py-1.5 rounded-e-md border-t border-e border-b transition-colors ${
                    !showOnlyReferenced
                      ? "bg-primary-100 border-primary-300 text-primary-700 font-medium"
                      : "bg-white border-gray-200 text-gray-500 hover:bg-gray-50"
                  }`}
                >
                  {tVerses("allRelated", { count: relevantVerses.length })}
                </button>
              </div>
            </div>
            <div className="flex-1 overflow-y-auto p-4">
              {displayedVerses.length > 0 ? (
                <div className="space-y-3">
                  {displayedVerses.map((verse, index) => (
                    <VerseCard
                      key={index}
                      verse={verse}
                      onClick={() => {
                        handleVerseClick(
                          verse.book,
                          verse.chapter,
                          verse.verse,
                          verse.translation,
                        );
                        setMobileVersesOpen(false);
                      }}
                    />
                  ))}
                </div>
              ) : (
                <div className="text-center text-gray-500 text-sm py-8">
                  <Filter className="w-8 h-8 mx-auto mb-2 text-gray-300" />
                  <p>{tVerses("noVersesReferenced")}</p>
                  <p className="text-xs mt-1">
                    {tVerses("noVersesReferencedHint")}
                  </p>
                  {relevantVerses.length > 0 && (
                    <button
                      className="mt-3 text-xs text-amber-600 hover:text-amber-700 underline"
                      onClick={() => setShowOnlyReferenced(false)}
                    >
                      {tVerses("allRelated", { count: relevantVerses.length })}
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Chapter Modal */}
      {modalChapter && (
        <ChapterModal
          isOpen={modalOpen}
          onClose={handleCloseModal}
          book={modalChapter.book}
          chapter={modalChapter.chapter}
          verses={modalChapter.verses}
          highlightVerse={modalChapter.highlightVerse}
          isLoading={modalLoading}
          translationName={modalChapter.translationName}
          localized_book={modalChapter.localized_book}
          error={modalError}
          onPrevChapter={
            modalChapter.chapter > 1
              ? () =>
                  handleVerseClick(
                    modalChapter.book,
                    modalChapter.chapter - 1,
                    1,
                  )
              : undefined
          }
          onNextChapter={() =>
            handleVerseClick(modalChapter.book, modalChapter.chapter + 1, 1)
          }
          hasPrevChapter={modalChapter.chapter > 1}
          hasNextChapter={true}
        />
      )}

      <ContactModal
        isOpen={contactOpen}
        onClose={() => setContactOpen(false)}
      />

      {/* Church Finder Modal */}
      <ChurchFinderModal
        isOpen={churchFinderModalOpen}
        onClose={() => setChurchFinderModalOpen(false)}
      />

      <ConversationSidebar
        isOpen={historyOpen}
        onClose={() => setHistoryOpen(false)}
        activeConversationId={conversationId}
        onSelectConversation={(id) => void handleSelectConversation(id)}
        onNewConversation={handleNewChat}
        refreshSignal={historyRefresh}
      />

      {/* Toast notification for errors */}
      {feedbackError && (
        <div className="fixed bottom-4 end-4 z-50 animate-in slide-in-from-bottom-2">
          <div className="bg-amber-50 border border-amber-200 text-amber-800 px-4 py-3 rounded-lg shadow-lg flex items-center gap-3">
            <span className="text-sm">{feedbackError}</span>
            <button
              onClick={() => setFeedbackError(null)}
              className="text-amber-600 hover:text-amber-800"
            >
              &times;
            </button>
          </div>
        </div>
      )}
    </main>
  );
}
