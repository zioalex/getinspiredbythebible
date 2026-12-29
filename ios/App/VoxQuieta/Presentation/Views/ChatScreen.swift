import SwiftUI
import UIKit
import VoxQuietaCore

/// The main screen (BITB-428): an adaptive container. All state lives in one `ChatShellModel` and
/// every sheet, the tour overlay and the speech lifecycle hang on the container above the layout
/// switch, so a change of layout (rotation, Split View, Slide Over) never loses the open chat,
/// typed text, scroll position or a sheet. All layout uses leading/trailing and the system safe areas.
@MainActor
struct ChatScreen: View {
    let environment: AppEnvironment
    @State private var shell: ChatShellModel
    /// The window's width, read from a background reader (never by wrapping the tree in one).
    @State private var width: CGFloat = 0
    @Environment(\.scenePhase) private var scenePhase
    @Environment(\.horizontalSizeClass) private var horizontalSizeClass
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    init(environment: AppEnvironment) {
        self.environment = environment
        let chat = ChatViewModel(
            api: environment.chatAPI,
            store: environment.store,
            preferences: environment.preferences
        )
        _shell = State(initialValue: ChatShellModel(
            chat: chat,
            speech: SpeechController(engine: SystemSpeechEngine()),
            conversations: ConversationsViewModel(store: environment.store),
            makeReaderModel: { target in
                return ChatScreen.makeVerseModel(target, environment: environment)
            }
        ))
    }

    var body: some View {
        layout
            .vqScreen()
            .background(widthReader)
            .onChange(of: layoutMode, initial: true) { _, newMode in
                shell.apply(mode: newMode)
            }
            .background(turnstileHost)
            .overlay(alignment: .bottom) {
                if shell.showCopied {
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
            .onChange(of: shell.chat.messages.map { $0.id }) { _, ids in
                shell.speech.reconcile(presentMessageIds: ids)
            }
            .onChange(of: environment.preferences.languageCode) { _, _ in
                shell.speech.stop()
            }
            .onChange(of: scenePhase) { _, phase in
                if phase == .active {
                    shell.chat.refreshSessionState()
                } else {
                    shell.speech.pauseIfSpeaking()
                }
            }
            .task { await shell.chat.loadServerLimit() }
            .onDisappear { shell.speech.stop() }
            .sheet(isPresented: $shell.showHistory, onDismiss: {
                // The Settings row asked for the finder: it opens only once the menu is gone.
                shell.menuDidDismiss()
            }) {
                ConversationsView(
                    model: shell.conversations,
                    onSelect: { shell.openConversation(id: $0) },
                    onNewChat: { shell.startNewChat() },
                    makeSettings: { makeSettingsView() }
                )
            }
            .sheet(isPresented: $shell.showSettings, onDismiss: {
                shell.menuDidDismiss()
            }) {
                makeSettingsView()
            }
            .sheet(isPresented: $shell.showTranslations) {
                TranslationPickerSheet(
                    model: SettingsViewModel(api: environment.scriptureAPI, languageCode: environment.preferences.languageCode),
                    preferences: environment.preferences
                )
            }
            .sheet(isPresented: $shell.showLanguages) {
                LanguagePickerSheet(
                    preferences: environment.preferences,
                    onSelect: { _ = shell.chat.selectLanguage($0, in: environment.preferences) }
                )
            }
            .sheet(isPresented: $shell.showChurchFinder) {
                ChurchFinderSheet(model: ChurchFinderViewModel(api: environment.supportAPI, diagnostics: environment.diagnostics))
            }
            .sheet(item: $shell.verseSheetTarget) { target in
                VerseSheet(model: ChatScreen.makeVerseModel(target, environment: environment))
            }
            .sheet(isPresented: $shell.showVerses) {
                VersesPanelView(
                    lists: shell.chat.versesPanel,
                    makeSheetModel: { ChatScreen.makeVerseModel($0, environment: environment) },
                    onOpenVerse: openVerseInPane
                )
            }
            .sheet(isPresented: aboutIntroBinding) {
                AboutIntroSheet(
                    onContinue: { environment.firstLaunch.dismissAboutIntro() },
                    aboutURL: webURL(.about)
                )
            }
            .sheet(isPresented: aiConsentBinding) {
                AIConsentSheet(
                    onAllow: { shell.chat.allowAIProcessing() },
                    onDecline: { shell.chat.declineAIConsent() },
                    privacyURL: webURL(.privacy)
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
                if shell.tour != nil {
                    SpotlightTourOverlay(
                        flow: Binding(get: { shell.tour ?? TourFlow() }, set: { shell.tour = $0 }),
                        targets: shell.tourTargets,
                        onFinish: {
                            environment.firstLaunch.tourFinished()
                            shell.tour = nil
                        }
                    )
                }
            }
            .task(id: tourTrigger) { await startTourWhenReady() }
    }

    /// The layout for the current window: today's single screen, the sidebar and chat, or all three
    /// panes. Only the window's width and size class decide, never the device.
    private var layoutMode: LayoutMode {
        let hint: SizeClassHint
        switch horizontalSizeClass {
        case .some(.compact):
            hint = .compact
        case .some(.regular):
            hint = .regular
        default:
            hint = .unknown
        }
        return AdaptiveLayout.mode(
            width: width,
            sizeClass: hint,
            isAccessibilityTextSize: dynamicTypeSize.isAccessibilitySize
        )
    }

    @ViewBuilder
    private var layout: some View {
        switch layoutMode {
        case .compact:
            CompactChatLayout(shell: shell, environment: environment, onCopied: { confirmCopied() })
        case .medium, .wide:
            SplitChatLayout(
                shell: shell,
                environment: environment,
                mode: layoutMode,
                width: width,
                onCopied: { confirmCopied() }
            )
        }
    }

    /// Reports the window width to `width` (also on the first frame).
    private var widthReader: some View {
        return GeometryReader { proxy in
            Color.clear
                .onChange(of: proxy.size.width, initial: true) { _, newWidth in
                    width = newWidth
                }
        }
    }

    /// In the wide layout the Verses panel hands a row to the reader pane; otherwise nil (sheet).
    private var openVerseInPane: ((VerseTarget) -> Void)? {
        guard shell.mode == .wide else { return nil }
        return { target in shell.openVerse(target) }
    }

    /// Settings, built the same way for the history sheet (compact) and the sidebar layouts.
    private func makeSettingsView() -> SettingsView {
        return SettingsView(
            model: SettingsViewModel(api: environment.scriptureAPI, languageCode: environment.preferences.languageCode),
            preferences: environment.preferences,
            frontendURL: environment.config.frontendURL,
            onSelectLanguage: { _ = shell.chat.selectLanguage($0, in: environment.preferences) },
            onShowTour: {
                // Closes Settings and the history sheet, then the tour starts again.
                shell.settingsShowTour(replay: { environment.firstLaunch.requestTourReplay() })
            },
            supportAPI: environment.supportAPI,
            onFindChurch: {
                // Same path as the banner (Android drawer item): close the menu; the sheet's
                // onDismiss opens the finder, so two sheets never swap at once.
                shell.settingsFindChurch()
            },
            diagnostics: environment.diagnostics
        )
    }

    /// Brief "Copied" label, also announced to VoiceOver, gone after about a second and a half.
    private func confirmCopied() {
        // Bound first: a later `let shell` would shadow the property for the lines above it too.
        let shell = self.shell
        withAnimation { shell.showCopied = true }
        UIAccessibility.post(notification: .announcement, argument: L10n.messageCopied)
        Task {
            try? await Task.sleep(nanoseconds: 1_500_000_000)
            withAnimation { shell.showCopied = false }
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

    /// A swipe down counts as Not now (BITB-531).
    private var aiConsentBinding: Binding<Bool> {
        return Binding(
            get: { shell.chat.showsAIConsent },
            set: { if !$0 { shell.chat.declineAIConsent() } }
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
            modal: environment.firstLaunch.isModalShowing || shell.chat.showsAIConsent,
            chatEmpty: shell.chat.messages.isEmpty,
            historyKnown: shell.tourTargets.isKnown(.history),
            inputKnown: shell.tourTargets.isKnown(.input),
            running: shell.tour != nil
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
    /// a short bounded wait. After the wait, a step whose target frame is still unknown (not on screen
    /// in this layout) is left out (BITB-428); if no frame is known at all, every step shows without
    /// a cutout. The task is cancelled and re-run whenever an input changes.
    private func startTourWhenReady() async {
        if shell.tour != nil { return }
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
        let known = Set(TourTarget.allCases.filter { shell.tourTargets.isKnown($0) })
        shell.tour = TourFlow(steps: TourGate.availableSteps(known: known))
    }

    fileprivate static func makeVerseModel(_ target: VerseTarget, environment: AppEnvironment) -> VerseSheetViewModel {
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

/// Today's iPhone layout: one navigation stack holding the chat, with history in a sheet.
@MainActor
private struct CompactChatLayout: View {
    let shell: ChatShellModel
    let environment: AppEnvironment
    let onCopied: () -> Void

    var body: some View {
        NavigationStack {
            ChatColumn(shell: shell, environment: environment, leading: .history, capsReadableWidth: false, onCopied: onCopied)
        }
    }
}

/// The iPad layouts (BITB-428): a row of panes, each with its own navigation stack, in logical
/// order (sidebar, chat, reader), so a right-to-left language mirrors them with no extra code. The
/// chat pane takes what the sidebar and the reader leave.
@MainActor
private struct SplitChatLayout: View {
    let shell: ChatShellModel
    let environment: AppEnvironment
    let mode: LayoutMode
    let width: CGFloat
    let onCopied: () -> Void
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    var body: some View {
        let visible = AdaptiveLayout.panes(for: mode, sidebarVisible: shell.sidebarVisible)
        let widths = AdaptiveLayout.widths(
            for: mode,
            totalWidth: width,
            sidebarVisible: shell.sidebarVisible,
            isAccessibilityTextSize: dynamicTypeSize.isAccessibilitySize
        )
        HStack(spacing: 0) {
            ForEach(visible) { pane in
                if pane != visible.first {
                    Rectangle()
                        .fill(Theme.outlineVariant)
                        .frame(width: AdaptiveLayout.dividerWidth)
                        .accessibilityHidden(true)
                }
                paneView(pane, widths: widths)
            }
        }
    }

    @ViewBuilder
    private func paneView(_ pane: Pane, widths: PaneWidths) -> some View {
        switch pane {
        case .sidebar:
            decorated(sidebar, pane: pane)
                .frame(width: widths.sidebar ?? 0)
        case .chat:
            decorated(chatPane, pane: pane)
                .frame(maxWidth: .infinity)
        case .reader:
            decorated(ReaderPaneView(shell: shell, environment: environment), pane: pane)
                .frame(width: widths.reader ?? 0)
        }
    }

    /// Each pane is a landmark that VoiceOver reads in order: sidebar, chat, reader.
    private func decorated<Content: View>(_ content: Content, pane: Pane) -> some View {
        return content
            .accessibilityElement(children: .contain)
            .accessibilityLabel(label(for: pane))
            .accessibilitySortPriority(AdaptiveLayout.sortPriority(pane))
    }

    private func label(for pane: Pane) -> String {
        switch pane {
        case .sidebar: return L10n.history
        case .chat: return L10n.chatPane
        case .reader: return L10n.readerPane
        }
    }

    private var sidebar: some View {
        NavigationStack {
            ConversationsSidebar(
                model: shell.conversations,
                selectedId: shell.chat.currentConversationId,
                onSelect: { shell.openConversation(id: $0) },
                onNewChat: { shell.startNewChat() },
                onOpenSettings: { shell.showSettings = true }
            )
        }
        .onChange(of: shell.chat.currentConversationId) { _, _ in
            shell.conversations.reload()
        }
        .onChange(of: shell.chat.isStreaming) { _, _ in
            shell.conversations.reload()
        }
    }

    private var chatPane: some View {
        NavigationStack {
            ChatColumn(
                shell: shell,
                environment: environment,
                leading: .sidebarToggle,
                capsReadableWidth: true,
                onCopied: onCopied
            )
        }
    }
}

/// The chat itself: banners, message list and input bar, with the navigation title and the header
/// buttons. Used by every layout; only the leading button and the width cap differ (BITB-428).
@MainActor
private struct ChatColumn: View {
    let shell: ChatShellModel
    let environment: AppEnvironment
    /// Which button opens the conversations: the menu sheet (iPhone) or the sidebar toggle (iPad).
    enum LeadingButton {
        case history
        case sidebarToggle
    }
    let leading: LeadingButton
    /// Caps the message column and the input bar at a readable width and centres them (wide windows).
    let capsReadableWidth: Bool
    let onCopied: () -> Void
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    private var model: ChatViewModel { shell.chat }

    var body: some View {
        VStack(spacing: 0) {
            if !environment.network.isOnline {
                OfflineBanner()
            }
            MessageList(
                model: model,
                shell: shell,
                languageCode: environment.preferences.languageCode,
                capsReadableWidth: capsReadableWidth,
                onCitationTap: { shell.openVerse($0) },
                onPrompt: { model.sendPrompt($0) },
                onFollowUp: { model.sendFollowUp($0) },
                speech: shell.speech,
                onCopied: onCopied,
                onFindChurch: { shell.requestChurchFinder() }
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
                    onFind: { shell.requestChurchFinder() },
                    onDismiss: { model.dismissChurchFinder() }
                )
            }
            if model.isSessionLimitReached {
                BreakBanner(
                    message: model.sessionLimitNotice,
                    onContinue: { model.continueSession() },
                    onNewSession: { shell.startNewChat() }
                )
                .onAppear { shell.tourTargets.clear(.input) }
                // BITB-471: the limit also expires while this screen stays in the foreground.
                .task {
                    while !Task.isCancelled {
                        try? await Task.sleep(nanoseconds: 60_000_000_000)
                        model.refreshSessionState()
                    }
                }
            } else {
                InputBar(model: model, capsReadableWidth: capsReadableWidth)
                    .tourTarget(.input, in: shell.tourTargets)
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
                leadingButton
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

    @ViewBuilder
    private var leadingButton: some View {
        switch leading {
        case .history:
            Button { shell.showHistory = true } label: {
                Image(systemName: "line.3.horizontal")
                    .frame(minWidth: 44, minHeight: 44)
                    .tourTarget(.history, in: shell.tourTargets)
            }
            .accessibilityLabel(L10n.history)
        case .sidebarToggle:
            Button { shell.toggleSidebar() } label: {
                Image(systemName: "sidebar.leading")
                    .flipsForRightToLeftLayoutDirection(true)
                    .frame(minWidth: 44, minHeight: 44)
                    .tourTarget(.history, in: shell.tourTargets)
            }
            .accessibilityLabel(shell.sidebarVisible ? L10n.sidebarHide : L10n.sidebarShow)
        }
    }

    @ViewBuilder
    private func headerButton(_ button: HeaderButton) -> some View {
        switch button {
        case .relatedVerses:
            versesButton
        case .bibleVersion:
            Button { shell.showTranslations = true } label: {
                Image(systemName: "book")
                    .frame(width: HeaderButtons.buttonWidth, height: HeaderButtons.buttonHeight)
                    .tourTarget(.bibleVersion, in: shell.tourTargets)
            }
            .accessibilityLabel(L10n.translationSection)
            .accessibilityShowsLargeContentViewer()
        case .language:
            Button { shell.showLanguages = true } label: {
                Image(systemName: "globe")
                    .frame(width: HeaderButtons.buttonWidth, height: HeaderButtons.buttonHeight)
                    .tourTarget(.language, in: shell.tourTargets)
            }
            .accessibilityLabel(L10n.languageSection)
            .accessibilityShowsLargeContentViewer()
        case .newChat:
            Button { shell.startNewChat() } label: {
                Image(systemName: "plus")
                    .frame(width: HeaderButtons.buttonWidth, height: HeaderButtons.buttonHeight)
            }
            .keyboardShortcut("n", modifiers: .command)
            .accessibilityLabel(L10n.newChat)
            .accessibilityShowsLargeContentViewer()
        }
    }

    /// The related-verses button with its count badge (hidden at zero).
    private var versesButton: some View {
        let count = model.versesPanel.allRelated.count
        return Button { shell.showVerses = true } label: {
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
}

/// Caps a view at a readable width (scaled with the text size) and centres it. A no-op when
/// `capped` is false, so the iPhone layout is untouched.
private struct ReadableWidth: ViewModifier {
    let capped: Bool
    @ScaledMetric(relativeTo: .body) private var maxWidth: CGFloat = 680

    @ViewBuilder
    func body(content: Content) -> some View {
        if capped {
            content
                .frame(maxWidth: maxWidth)
                .frame(maxWidth: .infinity)
        } else {
            content
        }
    }
}

private extension View {
    func readableWidth(capped: Bool) -> some View {
        return modifier(ReadableWidth(capped: capped))
    }
}

/// The messages. Not private, so the hosted scroll test can build it (BITB-558).
@MainActor
struct MessageList: View {
    let model: ChatViewModel
    let shell: ChatShellModel
    let languageCode: String
    let capsReadableWidth: Bool
    let onCitationTap: (VerseTarget) -> Void
    let onPrompt: (String) -> Void
    let onFollowUp: (String) -> Void
    let speech: SpeechController
    let onCopied: () -> Void
    let onFindChurch: () -> Void

    /// Records where the list is, for the diagnostic report (BITB-558). Not private, which would
    /// make the memberwise initializer private too.
    @State var trace = ScrollTrace()

    private var controller: ChatListController { shell.listController }

    private var messageIds: [String] { model.messages.map { $0.id } }

    /// Changes with every send and every other chat.
    private var lastSentId: String? { model.messages.last(where: { $0.role == .user })?.id }

    /// The messages in the list, each with its index in `model.messages`.
    private var shownMessages: [(Int, ChatMessage)] {
        let start = shell.messageWindow.start(in: messageIds)
        return Array(zip(start..<model.messages.count, model.messages[start...]))
    }

    /// Split into parts so the compiler can type-check each.
    var body: some View {
        ScrollViewReader { proxy in
            followingReply(observedList(proxy), proxy: proxy)
        }
    }

    private func row(_ message: ChatMessage, at index: Int) -> MessageRow {
        let feedback = model.canGiveFeedback(message) ? model.feedbackModel(for: message) : nil
        let showsRail = MessageActions.showsRail(for: message)
        return MessageRow(
            key: MessageRow.Key(
                message: message,
                speechState: speech.state(for: message.id),
                question: showsRail ? MessageActions.question(before: index, in: model.messages) : nil,
                languageCode: languageCode,
                followUps: model.showsFollowUps(at: index) ? model.followUps : [],
                feedbackId: feedback.map { ObjectIdentifier($0) }
            ),
            feedback: feedback,
            onCitationTap: onCitationTap,
            onCrisisCountry: { code in model.chooseCrisisCountry(messageId: message.id, code: code) },
            onToggleListen: { answer in
                speech.toggle(messageId: message.id, text: answer, languageCode: languageCode)
            },
            onCopy: { answer in
                UIPasteboard.general.string = answer
                onCopied()
            },
            onFollowUp: onFollowUp
        )
    }

    private var list: some View {
        ScrollView {
            // A plain `VStack`: a lazy one estimates the heights of rows it has not built, and
            // the list jumped when the estimates changed (BITB-558).
            VStack(alignment: .leading, spacing: 12) {
                if model.messages.isEmpty {
                    WelcomeView(onPrompt: onPrompt)
                }
                ForEach(shownMessages, id: \.1.id) { index, message in
                    row(message, at: index)
                        .equatable()
                        .background(RowProbe(controller: controller, id: message.id))
                        .id(message.id)
                }
                // The inline church-finder card (after "Find a Church"), after the thread.
                if model.churchPrompt.showsInlineCard {
                    ChurchFinderBannerView(onFind: onFindChurch, onDismiss: { model.dismissChurchFinder() })
                }
            }
            .readableWidth(capped: capsReadableWidth)
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(ScrollViewProbe(trace: trace, onAttach: { [controller] probe in
                controller.attach(probe: probe)
            }))
        }
    }

    private func observedList(_ proxy: ScrollViewProxy) -> some View {
        list
        .scrollDismissesKeyboard(.interactively)
        // A drag means the reader has taken over: stop moving the list (BITB-547).
        .simultaneousGesture(DragGesture().onChanged { _ in
            controller.follow.userDragged()
            trace.dragChanged(messages: model.messages.count)
        })
        .onAppear {
            trace.firstRow = { [weak shell, weak model] in
                guard let shell = shell, let model = model else { return 0 }
                return shell.messageWindow.start(in: model.messages.map { $0.id })
            }
            shell.pinMessageWindow()
            // A layout change rebuilds this list: scroll back to where the reader was.
            restoreScrollPosition(proxy)
        }
        .onChange(of: messageIds) { _, _ in
            shell.pinMessageWindow()
        }
    }

    /// Every change that may move the list; `scrollToEnd` decides whether it does.
    private func followingReply(_ content: some View, proxy: ScrollViewProxy) -> some View {
        content
        .onChange(of: model.messages.last?.content) { _, content in
            trace.textChanged(
                hasText: !(content ?? "").isEmpty,
                streaming: model.isStreaming,
                messages: model.messages.count
            )
            scrollToEnd(proxy)
        }
        // A send or another chat: the list may be moved again.
        .onChange(of: lastSentId) { _, _ in
            showNewest(proxy)
        }
        // Another saved conversation can hold as many messages. The first save of a new one
        // (nil to id) is the same conversation, so a drag is kept then. At the limit nothing can be
        // saved, so nil to id is a chat opened from history.
        .onChange(of: model.currentConversationId) { old, _ in
            if old != nil || model.isSessionLimitReached {
                showNewest(proxy, evenAtLimit: true)
            }
        }
        .onChange(of: model.messages.count) { _, count in
            // A send is logged as "reply start"; only an emptied chat needs its own line.
            if count == 0 { trace.note("new chat", messages: count) }
            scrollToEnd(proxy)
        }
        .onChange(of: model.messages.last?.crisis) { old, new in
            // A card that has just arrived is shown once even after a drag, as on web. A later
            // change of its country does not move the list.
            if old == nil && new != nil {
                controller.follow.restart()
                scrollToEnd(proxy, force: true)
            } else {
                scrollToEnd(proxy)
            }
        }
        .onChange(of: model.followUps) { _, _ in
            scrollToEnd(proxy)
        }
        .onChange(of: model.isStreaming) { _, streaming in
            trace.replyChanged(streaming: streaming, messages: model.messages.count)
            if !streaming { scrollToEnd(proxy) }
        }
    }

    private func restoreScrollPosition(_ proxy: ScrollViewProxy) {
        guard let anchor = shell.scrollAnchorId else {
            scrollToEnd(proxy)
            return
        }
        proxy.scrollTo(anchor, anchor: .top)
        // Once more after layout: one scroll call alone can land before the rows have a size.
        DispatchQueue.main.async {
            proxy.scrollTo(anchor, anchor: .top)
        }
    }

    private func showNewest(_ proxy: ScrollViewProxy, evenAtLimit: Bool = false) {
        controller.restart()
        scrollToEnd(proxy, evenAtLimit: evenAtLimit)
        // Once more after layout, for the same reason as above.
        DispatchQueue.main.async {
            guard evenAtLimit || !model.isSessionLimitReached,
                  !controller.follow.userHasScrolled,
                  let last = model.messages.last else { return }
            proxy.scrollTo(last.id, anchor: ChatScrollRule.anchor(for: last))
        }
    }

    /// Moves to the newest message while `ReplyFollowRule` allows it. At the message limit the input
    /// bar is swapped for the banner while the last answer ends. The list is left where it is then:
    /// scrolling during that change left the screen blank (BITB-554).
    private func scrollToEnd(_ proxy: ScrollViewProxy, evenAtLimit: Bool = false, force: Bool = false) {
        guard evenAtLimit || !model.isSessionLimitReached else { return }
        guard let last = model.messages.last else { return }
        let anchor = ChatScrollRule.anchor(for: last)
        let replyTop = anchor == .top ? controller.distanceFromTop(of: last.id) : nil
        guard force || controller.follow.shouldMove(replyTop: replyTop) else { return }
        shell.scrollAnchorId = last.id
        proxy.scrollTo(last.id, anchor: anchor)
    }
}

/// One message in the list. Equatable on everything it shows, so a publish of the streaming reply
/// does not render the finished rows again (BITB-558). The closures are not compared: what they
/// use is the message and the language, which are.
@MainActor
private struct MessageRow: View, Equatable {
    struct Key: Equatable, Sendable {
        let message: ChatMessage
        let speechState: SpeechState
        /// The question the rail shares with the answer; nil on a message with no rail.
        let question: String?
        let languageCode: String
        let followUps: [String]
        let feedbackId: ObjectIdentifier?
    }

    nonisolated let key: Key
    let feedback: FeedbackViewModel?
    let onCitationTap: (VerseTarget) -> Void
    let onCrisisCountry: (String) -> Void
    let onToggleListen: (String) -> Void
    let onCopy: (String) -> Void
    let onFollowUp: (String) -> Void

    nonisolated static func == (lhs: MessageRow, rhs: MessageRow) -> Bool {
        return lhs.key == rhs.key
    }

    private var rail: MessageRailActions? {
        guard MessageActions.showsRail(for: key.message) else { return nil }
        let answer = MessageActions.plainText(of: key.message)
        let question = key.question ?? ""
        return MessageRailActions(
            speechState: key.speechState,
            shareText: MessageActions.shareText(prefix: L10n.messageSharePrefix, question: question, answer: answer),
            copyText: answer,
            onToggleListen: { onToggleListen(answer) },
            onCopy: { onCopy(answer) }
        )
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            MessageBubble(
                message: key.message,
                onCitationTap: onCitationTap,
                feedback: feedback,
                languageCode: key.languageCode,
                onCrisisCountry: onCrisisCountry,
                rail: rail
            )
            if !key.followUps.isEmpty {
                FollowUpChipsView(suggestions: key.followUps, onSelect: onFollowUp)
            }
        }
    }
}

/// Where the list rests on the newest message. A reply is shown from its top and stays there while it
/// streams, as on Android, so it can be read from the start (BITB-547) and a crisis card stays on
/// screen (BITB-542). While the reply is still short, the list cannot scroll that far and rests at
/// the end. A local notice or error is shown at the end instead: anchoring a short notice at the
/// top left the list past the end of its content, blank (BITB-554).
enum ChatScrollRule {
    static func anchor(for message: ChatMessage) -> UnitPoint {
        message.role == .assistant && message.kind == .normal ? .top : .bottom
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
    let capsReadableWidth: Bool
    @FocusState private var isInputFocused: Bool

    var body: some View {
        HStack(alignment: .bottom, spacing: 4) {
            TextField(L10n.chatPlaceholder, text: $model.inputText, axis: .vertical)
                .lineLimit(1...5)
                .font(.body)
                .padding(.leading, 16)
                .padding(.vertical, 12)
                .focused($isInputFocused)
                .submitLabel(.send)
                .onSubmit { sendIfPossible(from: .submit) }
                // Hardware keyboard: Return sends, Shift+Return inserts a line break (BITB-428).
                .onKeyPress(keys: [.return], phases: .down) { press in
                    switch KeyboardInput.returnAction(
                        shiftHeld: press.modifiers.contains(.shift),
                        canSend: model.canSend,
                        isStreaming: model.isStreaming
                    ) {
                    case .send:
                        sendIfPossible(from: .hardwareReturn)
                        return .handled
                    case .newline:
                        return .ignored
                    case .swallow:
                        return .handled
                    }
                }
            if model.isStreaming {
                Button { model.stop() } label: {
                    Image(systemName: "stop.circle.fill")
                        .font(.title)
                        .foregroundStyle(Theme.primary)
                        .frame(minWidth: 44, minHeight: 44)
                }
                .accessibilityLabel(L10n.stop)
            } else {
                Button { sendIfPossible(from: .button) } label: {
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
        .readableWidth(capped: capsReadableWidth)
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(Theme.background)
        .overlay(alignment: .top) {
            Rectangle()
                .fill(Theme.outlineVariant)
                .frame(height: Theme.hairline)
        }
    }

    private func sendIfPossible(from source: SendSource) {
        if model.canSend {
            model.send()
            if KeyboardInput.dismissesKeyboard(after: source) {
                isInputFocused = false
            }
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
    let message: String
    let onContinue: () -> Void
    let onNewSession: () -> Void
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    private var notice: some View {
        Text(message)
            .font(.subheadline)
            .multilineTextAlignment(.center)
            .foregroundStyle(Theme.onBackground)
            .frame(maxWidth: .infinity)
    }

    var body: some View {
        // Like Android `SessionLimitActions`: continue keeps the thread, new session clears it.
        VStack(spacing: 8) {
            // At accessibility text sizes the notice scrolls, so it cannot push the chat off screen.
            if dynamicTypeSize.isAccessibilitySize {
                ScrollView { notice }.frame(maxHeight: 120)
            } else {
                notice.fixedSize(horizontal: false, vertical: true)
            }
            Button(action: onContinue) {
                Text(L10n.continueConversation).frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            Button(action: onNewSession) {
                Text(L10n.newSession).frame(maxWidth: .infinity)
            }
            .buttonStyle(.bordered)
        }
        .frame(maxWidth: .infinity)
        .padding(12)
        .background(Theme.background)
        .accessibilityElement(children: .contain)
    }
}
