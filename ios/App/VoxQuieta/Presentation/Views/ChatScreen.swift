import SwiftUI
import UIKit
import VoxQuietaCore

/// The main screen: message list, input bar, banners, and the sheets for history, settings and
/// verses. All layout uses leading/trailing and the system safe areas.
@MainActor
struct ChatScreen: View {
    let environment: AppEnvironment
    @State private var model: ChatViewModel
    @State private var showHistory = false
    @State private var showLanguages = false
    @State private var showTranslations = false
    @State private var showChurchFinder = false
    @State private var churchHandoff = ChurchFinderHandoff()
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    @State private var showVerses = false
    @State private var verseTarget: VerseTarget?
    /// Frames of the spotlight tour's targets, and the running tour (nil while it is not shown).
    @State private var tourTargets = TourTargets()
    @State private var tour: TourFlow?
    /// Reads answers aloud, one at a time (BITB-455). Stopped when the thread changes, the language
    /// changes or the screen goes away.
    @State private var speech = SpeechController(engine: SystemSpeechEngine())
    /// Shows the "Copied" confirmation after the Copy button.
    @State private var showCopied = false
    @Environment(\.scenePhase) private var scenePhase

    init(environment: AppEnvironment) {
        self.environment = environment
        _model = State(initialValue: ChatViewModel(
            api: environment.chatAPI,
            store: environment.store,
            preferences: environment.preferences
        ))
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                if !environment.network.isOnline {
                    OfflineBanner()
                }
                MessageList(
                    model: model,
                    languageCode: environment.preferences.languageCode,
                    onCitationTap: { verseTarget = $0 },
                    onPrompt: { model.sendPrompt($0) },
                    onFollowUp: { model.sendFollowUp($0) },
                    speech: speech,
                    onCopied: { confirmCopied() },
                    onFindChurch: { openChurchFinder() }
                )
                if let error = model.errorMessage {
                    ErrorBanner(text: error, onDismiss: { model.dismissError() })
                }
                if let code = LanguageSuggestion.visibleCode(
                    suggestion: model.languageSuggestion,
                    currentLanguage: environment.preferences.languageCode
                ) {
                    LanguageSwitchBannerView(
                        languageName: LanguageSuggestion.displayName(forCode: code),
                        onSwitch: {
                            model.acceptLanguageSuggestion { environment.preferences.applyLanguageSelection($0) }
                        },
                        onDismiss: { model.dismissLanguageSuggestion() }
                    )
                }
                // The church-finder banner shows above the input after the third exchange (Android).
                if model.churchPrompt.showsBanner {
                    ChurchFinderBannerView(
                        onFind: { openChurchFinder() },
                        onDismiss: { model.dismissChurchFinder() }
                    )
                }
                if model.isSessionLimitReached {
                    BreakBanner(onNewSession: { model.continueSession() })
                        .onAppear { tourTargets.clear(.input) }
                } else {
                    InputBar(model: model)
                        .tourTarget(.input, in: tourTargets)
                }
            }
            .background(Theme.background.ignoresSafeArea())
            // At accessibility text sizes the title goes first, so the five icons never overflow.
            .navigationTitle(dynamicTypeSize.isAccessibilitySize ? "" : L10n.appName)
            .navigationBarTitleDisplayMode(.inline)
            .vqNavigationBar()
            .toolbar {
                // Header like Android: history on the left; related verses (with a count, only once
                // there are some), Bible version, language and new chat on the right. The right
                // buttons live in ONE trailing item: iOS folds separate trailing items into an
                // inert "..." overflow on a narrow iPhone (BITB-446). 44 + title + 4 x 40 fits 375pt.
                // Settings lives in the history sheet's toolbar.
                ToolbarItem(placement: .topBarLeading) {
                    Button { showHistory = true } label: {
                        Image(systemName: "line.3.horizontal")
                            .frame(minWidth: 44, minHeight: 44)
                            .tourTarget(.history, in: tourTargets)
                    }
                    .accessibilityLabel(L10n.history)
                }
                ToolbarItem(placement: .topBarTrailing) {
                    HStack(spacing: 0) {
                        ForEach(HeaderButtons.trailing(hasRelatedVerses: !model.versesPanel.allRelated.isEmpty), id: \.self) { button in
                            headerButton(button)
                        }
                    }
                    .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
                }
            }
        }
        .vqScreen()
        .background(turnstileHost)
        .overlay(alignment: .bottom) {
            if showCopied {
                Text(L10n.messageCopied)
                    .font(.subheadline.weight(.semibold))
                    .foregroundStyle(Theme.onPrimary)
                    .padding(.horizontal, 16)
                    .padding(.vertical, 10)
                    .background(Theme.primary, in: Capsule())
                    .padding(.bottom, 96)
                    .transition(.opacity)
                    .accessibilityHidden(true)
            }
        }
        .onChange(of: model.messages.map { $0.id }) { _, ids in
            speech.reconcile(presentMessageIds: ids)
        }
        .onChange(of: environment.preferences.languageCode) { _, _ in
            speech.stop()
        }
        .onChange(of: scenePhase) { _, phase in
            if phase != .active { speech.pauseIfSpeaking() }
        }
        .onDisappear { speech.stop() }
        .sheet(isPresented: $showHistory, onDismiss: {
            // The Settings row asked for the finder: it opens only once the menu is gone.
            if churchHandoff.menuDidDismiss() { openChurchFinder() }
        }) {
            ConversationsView(
                model: ConversationsViewModel(store: environment.store),
                onSelect: { model.loadConversation(id: $0) },
                onNewChat: { model.startNewChat() },
                makeSettings: {
                    SettingsView(
                        model: SettingsViewModel(api: environment.scriptureAPI, languageCode: environment.preferences.languageCode),
                        preferences: environment.preferences,
                        frontendURL: environment.config.frontendURL,
                        onSelectLanguage: { _ = model.selectLanguage($0, in: environment.preferences) },
                        onShowTour: {
                            // Closes Settings and the history sheet, then the tour starts again.
                            showHistory = false
                            environment.firstLaunch.requestTourReplay()
                        },
                        supportAPI: environment.supportAPI,
                        onFindChurch: {
                            // Same path as the banner (Android drawer item): close the menu; the
                            // sheet's onDismiss opens the finder, so two sheets never swap at once.
                            churchHandoff.request()
                            showHistory = false
                        },
                        diagnostics: environment.diagnostics
                    )
                }
            )
        }
        .sheet(isPresented: $showTranslations) {
            TranslationPickerSheet(
                model: SettingsViewModel(api: environment.scriptureAPI, languageCode: environment.preferences.languageCode),
                preferences: environment.preferences
            )
        }
        .sheet(isPresented: $showLanguages) {
            LanguagePickerSheet(
                preferences: environment.preferences,
                onSelect: { _ = model.selectLanguage($0, in: environment.preferences) }
            )
        }
        .sheet(isPresented: $showChurchFinder) {
            ChurchFinderSheet(model: ChurchFinderViewModel(api: environment.supportAPI, diagnostics: environment.diagnostics))
        }
        .sheet(item: $verseTarget) { target in
            VerseSheet(model: makeVerseModel(target))
        }
        .sheet(isPresented: $showVerses) {
            VersesPanelView(lists: model.versesPanel, makeSheetModel: { makeVerseModel($0) })
        }
        .sheet(isPresented: aboutIntroBinding) {
            AboutIntroSheet(
                onContinue: { environment.firstLaunch.dismissAboutIntro() },
                aboutURL: webURL(.about)
            )
        }
        .sheet(isPresented: whatsNewBinding) {
            if let entry = environment.firstLaunch.whatsNew {
                WhatsNewSheet(
                    entry: entry,
                    languageCode: environment.preferences.languageCode,
                    onDismiss: { environment.firstLaunch.dismissWhatsNew() },
                    seeAllURL: webURL(.changelog)
                )
            }
        }
        .overlay {
            if tour != nil {
                SpotlightTourOverlay(
                    flow: Binding(get: { tour ?? TourFlow() }, set: { tour = $0 }),
                    targets: tourTargets,
                    onFinish: {
                        environment.firstLaunch.tourFinished()
                        tour = nil
                    }
                )
            }
        }
        .task(id: tourTrigger) { await startTourWhenReady() }
    }

    /// Brief "Copied" label, also announced to VoiceOver, gone after about a second and a half.
    private func confirmCopied() {
        withAnimation { showCopied = true }
        UIAccessibility.post(notification: .announcement, argument: L10n.messageCopied)
        Task {
            try? await Task.sleep(nanoseconds: 1_500_000_000)
            withAnimation { showCopied = false }
        }
    }

    /// "Find a Church" on the banner or the inline card: the prompt turns into the inline card
    /// (Android `openChurchFinder`) and the finder opens.
    private func openChurchFinder() {
        model.openChurchFinder()
        // Never set the flag while the menu sheet is still up: SwiftUI would ignore the
        // presentation and the flag would stay true with no sheet. Wait for its dismissal instead.
        if ChurchFinderHandoff.canPresentNow(menuIsShowing: showHistory) {
            showChurchFinder = true
        } else {
            churchHandoff.request()
        }
    }

    // MARK: First-launch overlays (BITB-444)

    private func webURL(_ page: LegalPage) -> URL? {
        return LegalLinks.url(for: page, languageCode: environment.preferences.languageCode, base: environment.config.frontendURL)
    }

    /// A swipe-down counts like Continue: the intro is marked seen when it closes either way.
    private var aboutIntroBinding: Binding<Bool> {
        return Binding(
            get: { environment.firstLaunch.showAboutIntro },
            set: { if !$0 { environment.firstLaunch.dismissAboutIntro() } }
        )
    }

    private var whatsNewBinding: Binding<Bool> {
        return Binding(
            get: { environment.firstLaunch.showWhatsNew },
            set: { if !$0 { environment.firstLaunch.dismissWhatsNew() } }
        )
    }

    /// Everything the tour's start rule reads; a change restarts `startTourWhenReady`.
    private struct TourTrigger: Equatable, Sendable {
        let tourSeen: Bool
        let replay: Bool
        let modal: Bool
        let chatEmpty: Bool
        let historyKnown: Bool
        let inputKnown: Bool
        let running: Bool
    }

    private var tourTrigger: TourTrigger {
        return TourTrigger(
            tourSeen: environment.preferences.tourSeen,
            replay: environment.firstLaunch.tourReplayRequested,
            modal: environment.firstLaunch.isModalShowing,
            chatEmpty: model.messages.isEmpty,
            historyKnown: tourTargets.isKnown(.history),
            inputKnown: tourTargets.isKnown(.input),
            running: tour != nil
        )
    }

    private func tourMayStart(waitElapsed: Bool) -> Bool {
        let trigger = tourTrigger
        return TourGate.shouldStart(
            tourSeen: trigger.tourSeen,
            replayRequested: trigger.replay,
            modalShowing: trigger.modal,
            chatIsEmpty: trigger.chatEmpty,
            historyFrameKnown: trigger.historyKnown,
            inputFrameKnown: trigger.inputKnown,
            waitElapsed: waitElapsed
        )
    }

    /// Starts the tour once nothing else is on screen and the two anchor frames are known, or after
    /// a short bounded wait (then a target with an unknown frame shows its card without a cutout).
    /// The task is cancelled and re-run whenever an input changes.
    private func startTourWhenReady() async {
        if tour != nil { return }
        let trigger = tourTrigger
        guard TourGate.canWaitForFrames(
            tourSeen: trigger.tourSeen,
            replayRequested: trigger.replay,
            modalShowing: trigger.modal,
            chatIsEmpty: trigger.chatEmpty
        ) else { return }
        // Let a dismissing sheet finish and the toolbar settle; the frames may arrive meanwhile.
        try? await Task.sleep(nanoseconds: 400_000_000)
        if Task.isCancelled { return }
        if !tourMayStart(waitElapsed: false) {
            try? await Task.sleep(nanoseconds: 1_600_000_000)
            if Task.isCancelled { return }
            if !tourMayStart(waitElapsed: true) { return }
        }
        tour = TourFlow()
    }

    @ViewBuilder
    private func headerButton(_ button: HeaderButton) -> some View {
        switch button {
        case .relatedVerses:
            versesButton
        case .bibleVersion:
            Button { showTranslations = true } label: {
                Image(systemName: "book")
                    .frame(width: HeaderButtons.buttonWidth, height: HeaderButtons.buttonHeight)
                    .tourTarget(.bibleVersion, in: tourTargets)
            }
            .accessibilityLabel(L10n.translationSection)
            .accessibilityShowsLargeContentViewer()
        case .language:
            Button { showLanguages = true } label: {
                Image(systemName: "globe")
                    .frame(width: HeaderButtons.buttonWidth, height: HeaderButtons.buttonHeight)
                    .tourTarget(.language, in: tourTargets)
            }
            .accessibilityLabel(L10n.languageSection)
            .accessibilityShowsLargeContentViewer()
        case .newChat:
            Button { model.startNewChat() } label: {
                Image(systemName: "plus")
                    .frame(width: HeaderButtons.buttonWidth, height: HeaderButtons.buttonHeight)
            }
            .accessibilityLabel(L10n.newChat)
            .accessibilityShowsLargeContentViewer()
        }
    }

    /// The related-verses button with its count badge (hidden at zero).
    private var versesButton: some View {
        let count = model.versesPanel.allRelated.count
        return Button { showVerses = true } label: {
            Image(systemName: "text.book.closed")
                .frame(width: HeaderButtons.buttonWidth, height: HeaderButtons.buttonHeight)
                .overlay(alignment: .topTrailing) {
                    if let badge = VersesBadge.text(for: count) {
                        Text(badge)
                            .font(.caption2.weight(.bold))
                            .foregroundStyle(Theme.onPrimary)
                            .padding(.horizontal, 4)
                            .frame(minWidth: 16, minHeight: 16)
                            .background(Theme.primary, in: Capsule())
                            .accessibilityHidden(true)
                    }
                }
        }
        .accessibilityLabel(VersesBadge.accessibilityLabel(base: L10n.versesOpen, count: count))
        .accessibilityShowsLargeContentViewer()
    }

    private func makeVerseModel(_ target: VerseTarget) -> VerseSheetViewModel {
        return VerseSheetViewModel(
            target: target,
            api: environment.scriptureAPI,
            preferences: environment.preferences,
            cache: environment.chapterCache
        )
    }

    @ViewBuilder
    private var turnstileHost: some View {
        if let controller = environment.turnstileController {
            TurnstileHostView(controller: controller)
                .frame(width: 1, height: 1)
                .opacity(0.01)
                .allowsHitTesting(false)
                .accessibilityHidden(true)
        }
    }
}

@MainActor
private struct MessageList: View {
    let model: ChatViewModel
    let languageCode: String
    let onCitationTap: (VerseTarget) -> Void
    let onPrompt: (String) -> Void
    let onFollowUp: (String) -> Void
    let speech: SpeechController
    let onCopied: () -> Void

    private func railActions(for message: ChatMessage, at index: Int) -> MessageRailActions? {
        guard MessageActions.showsRail(for: message) else { return nil }
        let answer = MessageActions.plainText(of: message)
        let question = MessageActions.question(before: index, in: model.messages)
        return MessageRailActions(
            speechState: speech.state(for: message.id),
            shareText: MessageActions.shareText(prefix: L10n.messageSharePrefix, question: question, answer: answer),
            copyText: answer,
            onToggleListen: {
                speech.toggle(messageId: message.id, text: answer, languageCode: languageCode)
            },
            onCopy: {
                UIPasteboard.general.string = answer
                onCopied()
            }
        )
    }
    let onFindChurch: () -> Void

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 12) {
                    if model.messages.isEmpty {
                        WelcomeView(onPrompt: onPrompt)
                    }
                    ForEach(Array(model.messages.enumerated()), id: \.element.id) { index, message in
                        VStack(alignment: .leading, spacing: 8) {
                            MessageBubble(
                                message: message,
                                onCitationTap: onCitationTap,
                                feedback: model.canGiveFeedback(message) ? model.feedbackModel(for: message) : nil,
                                languageCode: languageCode,
                                onCrisisCountry: { code in
                                    model.chooseCrisisCountry(messageId: message.id, code: code)
                                },
                                rail: railActions(for: message, at: index)
                            )
                            if model.showsFollowUps(at: index) {
                                FollowUpChipsView(suggestions: model.followUps, onSelect: onFollowUp)
                            }
                        }
                        .id(message.id)
                    }
                    // The inline church-finder card (from the fifth exchange), after the thread.
                    if model.churchPrompt.showsInlineCard {
                        ChurchFinderBannerView(onFind: onFindChurch, onDismiss: { model.dismissChurchFinder() })
                    }
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
            }
            .scrollDismissesKeyboard(.interactively)
            .onChange(of: model.messages.last?.content) { _, _ in
                scrollToEnd(proxy)
            }
            .onChange(of: model.messages.count) { _, _ in
                scrollToEnd(proxy)
            }
            .onChange(of: model.followUps) { _, _ in
                scrollToEnd(proxy)
            }
            .onChange(of: model.isStreaming) { _, streaming in
                if !streaming { scrollToEnd(proxy) }
            }
        }
    }

    private func scrollToEnd(_ proxy: ScrollViewProxy) {
        if let last = model.messages.last {
            proxy.scrollTo(last.id, anchor: .bottom)
        }
    }
}

/// Tan book icon, serif heading and four random starter-question chips (BITB-437). The chips are
/// picked once each time the welcome screen appears; tapping one sends it as a message.
@MainActor
private struct WelcomeView: View {
    let onPrompt: (String) -> Void
    @State private var prompts: [String] = []
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    /// Two columns, one at accessibility text sizes where a chip would be too narrow to read.
    private var columns: [GridItem] {
        let count = dynamicTypeSize.isAccessibilitySize ? 1 : 2
        return Array(repeating: GridItem(.flexible(), spacing: 8, alignment: .top), count: count)
    }

    var body: some View {
        VStack(spacing: 8) {
            Image(systemName: "book")
                .resizable()
                .scaledToFit()
                .frame(width: 64, height: 64)
                .foregroundStyle(Theme.primary.opacity(0.5))
                .padding(.bottom, 8)
                .accessibilityHidden(true)
            Text(L10n.welcomeTitle)
                .font(Theme.serif(.title2))
                .multilineTextAlignment(.center)
                .foregroundStyle(Theme.onBackground)
                .accessibilityAddTraits(.isHeader)
            Text(L10n.welcomeBody)
                .font(.subheadline)
                .multilineTextAlignment(.center)
                .foregroundStyle(Theme.onSurfaceVariant)
            LazyVGrid(columns: columns, spacing: 8) {
                ForEach(Array(prompts.enumerated()), id: \.offset) { _, prompt in
                    PromptChip(text: prompt) { onPrompt(prompt) }
                }
            }
            .padding(.top, 24)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 32)
        .onAppear {
            if prompts.isEmpty {
                prompts = StarterPrompts.choose(from: L10n.starterPrompts)
            }
        }
    }
}

@MainActor
private struct PromptChip: View {
    let text: String
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(text)
                .font(.subheadline)
                .foregroundStyle(Theme.onSurface)
                .multilineTextAlignment(.leading)
                .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                .padding(12)
                .background(Theme.surface, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                .overlay {
                    RoundedRectangle(cornerRadius: 12, style: .continuous)
                        .strokeBorder(Theme.primary.opacity(0.3), lineWidth: 1)
                }
                .contentShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
        }
        .buttonStyle(.plain)
    }
}

@MainActor
private struct InputBar: View {
    @Bindable var model: ChatViewModel

    var body: some View {
        HStack(alignment: .bottom, spacing: 4) {
            TextField(L10n.chatPlaceholder, text: $model.inputText, axis: .vertical)
                .lineLimit(1...5)
                .font(.body)
                .padding(.leading, 16)
                .padding(.vertical, 12)
                .submitLabel(.send)
                .onSubmit { sendIfPossible() }
            if model.isStreaming {
                Button { model.stop() } label: {
                    Image(systemName: "stop.circle.fill")
                        .font(.title)
                        .foregroundStyle(Theme.primary)
                        .frame(minWidth: 44, minHeight: 44)
                }
                .accessibilityLabel(L10n.stop)
            } else {
                Button { sendIfPossible() } label: {
                    Image(systemName: "arrow.up.circle.fill")
                        .font(.title)
                        .foregroundStyle(model.canSend ? Theme.primary : Theme.outline)
                        .frame(minWidth: 44, minHeight: 44)
                }
                .disabled(!model.canSend)
                .accessibilityLabel(L10n.send)
            }
        }
        .background(Theme.surface, in: RoundedRectangle(cornerRadius: 26, style: .continuous))
        .overlay {
            RoundedRectangle(cornerRadius: 26, style: .continuous)
                .strokeBorder(Theme.outline, lineWidth: 1)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(Theme.background)
        .overlay(alignment: .top) {
            Rectangle()
                .fill(Theme.outlineVariant)
                .frame(height: Theme.hairline)
        }
    }

    private func sendIfPossible() {
        if model.canSend {
            model.send()
        }
    }
}

@MainActor
private struct OfflineBanner: View {
    var body: some View {
        Label(L10n.offlineBanner, systemImage: "wifi.slash")
            .font(.footnote)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(10)
            .foregroundStyle(Theme.onTertiaryContainer)
            .background(Theme.tertiaryContainer)
            .accessibilityElement(children: .combine)
    }
}

@MainActor
private struct ErrorBanner: View {
    let text: String
    let onDismiss: () -> Void

    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            Text(text)
                .font(.footnote)
                .frame(maxWidth: .infinity, alignment: .leading)
            Button(L10n.done, action: onDismiss)
                .font(.footnote)
        }
        .padding(10)
        .foregroundStyle(Theme.onErrorContainer)
        .background(Theme.errorContainer)
    }
}

@MainActor
private struct BreakBanner: View {
    let onNewSession: () -> Void

    var body: some View {
        VStack(spacing: 8) {
            Button(L10n.newSession, action: onNewSession)
                .buttonStyle(.borderedProminent)
        }
        .frame(maxWidth: .infinity)
        .padding(12)
        .background(Theme.background)
        .accessibilityElement(children: .contain)
    }
}
