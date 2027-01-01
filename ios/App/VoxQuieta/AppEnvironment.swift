import Foundation
import SwiftData
import VoxQuietaCore

/// Composition root: builds the object graph once. With an invalid configuration no network
/// objects are created and the API is the `UnconfiguredAPI` stand-in.
@MainActor
final class AppEnvironment {
    let config: AppConfig
    let preferences: AppPreferences
    let network: NetworkMonitor
    let store: any ConversationStoring
    let chatAPI: any ChatAPI
    let scriptureAPI: any ScriptureAPI
    /// Church search and the contact form (BITB-439).
    let supportAPI: any SupportAPI
    /// The in-memory event log behind Settings > Diagnostic report.
    let diagnostics: DiagnosticLog
    /// Chapters the reader has shown, kept for offline reading (BITB-429 P3).
    let chapterCache: any ChapterCaching
    let turnstileController: TurnstileWebController?
    /// Which first-launch sheet shows this launch and the tour replay request (BITB-444).
    let firstLaunch: FirstLaunchCoordinator
    private let container: ModelContainer?

    init(config: AppConfig = AppConfig.load(), defaults: UserDefaults = .standard) {
        let preferences = AppPreferences(defaults: defaults)
        // Strings follow the stored language choice (or the device language) from the first frame.
        LocalizedBundle.shared.select(preferences.languageCode)
        let network = NetworkMonitor()
        self.config = config
        self.preferences = preferences
        self.network = network
        self.diagnostics = DiagnosticLog.shared
        self.chapterCache = ChapterCache(directory: ChapterCache.defaultDirectory())
        self.firstLaunch = FirstLaunchCoordinator(preferences: preferences, whatsNew: WhatsNew.loadBundled())

        // Disk store first; an unreadable store falls back to memory so the app still opens.
        let openedContainer = (try? SwiftDataConversationStore.makeContainer(inMemory: false))
            ?? (try? SwiftDataConversationStore.makeContainer(inMemory: true))
        self.container = openedContainer
        if let container = openedContainer {
            self.store = SwiftDataConversationStore(container: container)
        } else {
            self.store = NoopConversationStore()
        }

        if config.isValid, let baseURL = config.apiBaseURL, let siteKey = config.turnstileSiteKey {
            let controller = TurnstileWebController()
            let tokenStore = TurnstileTokenStore(onReset: {
                await controller.reset()
            })
            controller.attach(tokenStore: tokenStore, siteKey: siteKey, baseURL: config.turnstileBaseURL)
            let client = APIClient(
                baseURL: baseURL,
                coordinator: TurnstileCoordinator(provider: tokenStore),
                acceptLanguage: preferences.languageCode
            )
            self.turnstileController = controller
            self.chatAPI = client
            self.scriptureAPI = client
            self.supportAPI = client
        } else {
            self.turnstileController = nil
            self.chatAPI = UnconfiguredAPI()
            self.scriptureAPI = UnconfiguredAPI()
            self.supportAPI = UnconfiguredAPI()
        }
        DiagnosticAppEvents.start(log: DiagnosticLog.shared)
        DiagnosticLog.shared.record(.info, .app, config.isValid ? "launch" : "launch without configuration")
        network.start()
    }
}

/// Last-resort store when SwiftData cannot start at all: chat works, nothing is saved.
@MainActor
final class NoopConversationStore: ConversationStoring {
    func conversations() throws -> [ConversationSummary] { return [] }
    func messages(conversationId: String) throws -> [ChatMessage] { return [] }
    func createConversation(id: String, title: String, at date: Date) throws {}
    func save(_ message: ChatMessage, conversationId: String) throws {}
    func touch(conversationId: String, at date: Date) throws {}
    func deleteConversation(id: String) throws {}
}
