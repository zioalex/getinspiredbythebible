import SwiftUI

/// The main screen: message list, input bar, banners, and the sheets for history, settings and
/// verses. All layout uses leading/trailing and the system safe areas.
@MainActor
struct ChatScreen: View {
    let environment: AppEnvironment
    @State private var model: ChatViewModel
    @State private var showHistory = false
    @State private var showSettings = false
    @State private var showVerses = false
    @State private var verseTarget: VerseTarget?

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
                    onCitationTap: { verseTarget = $0 }
                )
                if let error = model.errorMessage {
                    ErrorBanner(text: error, onDismiss: { model.dismissError() })
                }
                if model.isSessionLimitReached {
                    BreakBanner(onNewSession: { model.continueSession() })
                } else {
                    InputBar(model: model)
                }
            }
            .navigationTitle(L10n.appName)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button { showHistory = true } label: {
                        Label(L10n.history, systemImage: "clock.arrow.circlepath")
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button { showVerses = true } label: {
                        Label(L10n.versesOpen, systemImage: "book")
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button { model.startNewChat() } label: {
                        Label(L10n.newChat, systemImage: "square.and.pencil")
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button { showSettings = true } label: {
                        Label(L10n.settings, systemImage: "gearshape")
                    }
                }
            }
        }
        .background(turnstileHost)
        .sheet(isPresented: $showHistory) {
            ConversationsView(
                model: ConversationsViewModel(store: environment.store),
                onSelect: { model.loadConversation(id: $0) },
                onNewChat: { model.startNewChat() }
            )
        }
        .sheet(isPresented: $showSettings) {
            SettingsView(
                model: SettingsViewModel(api: environment.scriptureAPI, languageCode: environment.preferences.languageCode),
                preferences: environment.preferences,
                frontendURL: environment.config.frontendURL
            )
        }
        .sheet(item: $verseTarget) { target in
            VerseSheet(model: makeVerseModel(target))
        }
        .sheet(isPresented: $showVerses) {
            VersesPanelView(lists: model.versesPanel, makeSheetModel: { makeVerseModel($0) })
        }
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

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 12) {
                    if model.messages.isEmpty {
                        WelcomeView()
                    }
                    ForEach(model.messages) { message in
                        MessageBubble(
                            message: message,
                            onCitationTap: onCitationTap,
                            feedback: model.canGiveFeedback(message) ? model.feedbackModel(for: message) : nil,
                            languageCode: languageCode,
                            onCrisisCountry: { code in
                                model.chooseCrisisCountry(messageId: message.id, code: code)
                            }
                        )
                        .id(message.id)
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
        }
    }

    private func scrollToEnd(_ proxy: ScrollViewProxy) {
        if let last = model.messages.last {
            proxy.scrollTo(last.id, anchor: .bottom)
        }
    }
}

@MainActor
private struct WelcomeView: View {
    var body: some View {
        VStack(spacing: 8) {
            Text(L10n.welcomeTitle)
                .font(.title2.weight(.semibold))
            Text(L10n.welcomeBody)
                .font(.body)
                .multilineTextAlignment(.center)
                .foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 32)
        .accessibilityElement(children: .combine)
    }
}

@MainActor
private struct InputBar: View {
    @Bindable var model: ChatViewModel

    var body: some View {
        HStack(alignment: .bottom, spacing: 8) {
            TextField(L10n.chatPlaceholder, text: $model.inputText, axis: .vertical)
                .lineLimit(1...5)
                .font(.body)
                .padding(.horizontal, 12)
                .padding(.vertical, 10)
                .background(Color(.secondarySystemBackground), in: RoundedRectangle(cornerRadius: 20, style: .continuous))
                .submitLabel(.send)
                .onSubmit { sendIfPossible() }
            if model.isStreaming {
                Button { model.stop() } label: {
                    Image(systemName: "stop.circle.fill")
                        .font(.title)
                        .frame(minWidth: 44, minHeight: 44)
                }
                .accessibilityLabel(L10n.stop)
            } else {
                Button { sendIfPossible() } label: {
                    Image(systemName: "arrow.up.circle.fill")
                        .font(.title)
                        .frame(minWidth: 44, minHeight: 44)
                }
                .disabled(!model.canSend)
                .accessibilityLabel(L10n.send)
            }
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(.bar)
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
            .background(Color.orange.opacity(0.2))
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
        .background(Color.red.opacity(0.15))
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
        .background(.bar)
        .accessibilityElement(children: .contain)
    }
}
