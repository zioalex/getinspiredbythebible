import XCTest
import VoxQuietaCore
@testable import VoxQuieta

enum TestSupport {
    /// Builds an https URL from parts, so no address literal appears in test sources.
    static func makeURL(host: String = "unit-test-host", path: String = "") -> URL {
        var components = URLComponents()
        components.scheme = "https"
        components.host = host
        components.path = path
        return components.url!
    }

    static func makeDefaults() -> UserDefaults {
        let name = "vq-tests-" + UUID().uuidString
        let defaults = UserDefaults(suiteName: name)!
        defaults.removePersistentDomain(forName: name)
        return defaults
    }

    static func makePreferences(
        max: Int = 10,
        defaults: UserDefaults? = nil,
        clock: TestClock? = nil,
        aiAllowed: Bool = true
    ) -> AppPreferences {
        let preferences = AppPreferences(
            defaults: defaults ?? makeDefaults(),
            languageCode: "en",
            sessionMaxRequests: max,
            now: { clock?.date ?? Date() }
        )
        // BITB-530: most tests are about what happens after permission was given.
        if aiAllowed {
            preferences.setAIProcessingAllowed(true)
        }
        return preferences
    }

    @MainActor
    static func makeStore() throws -> SwiftDataConversationStore {
        return SwiftDataConversationStore(container: try SwiftDataConversationStore.makeContainer(inMemory: true))
    }

    // SSE lines shaped like the server's POST /api/v1/chat/stream output.
    static let metadataLine = #"data: {"type":"metadata","message_id":"msg-1","model":"test-model","detected_translation":"web"}"#
    static func contentLine(_ text: String) -> String {
        return #"data: {"type":"content","content":""# + text + #"","done":false}"#
    }
    static let johnCompletion = #"data: {"type":"completion","verses_cited":["John 3:16"],"corrected_message":"God loved the world (John 3:16).","follow_ups":["What is love?"],"citations":[{"text":"John 3:16","start":22,"end":31,"occurrence":0,"book":"John","chapter":3,"verse":16,"verse_end":null}]}"#
    static let doneLine = #"data: {"type":"content","content":"Peace.","done":true}"#
    static let johnLines = [metadataLine, contentLine("God loved the world "), contentLine("(John 3:16)."), johnCompletion]
}

/// A clock the test moves by hand (BITB-471).
final class TestClock {
    var date = Date(timeIntervalSince1970: 1_000_000)

    func advance(_ seconds: TimeInterval) {
        date = date.addingTimeInterval(seconds)
    }
}

/// Scripted chat API: each call to `streamChat` consumes the next script.
@MainActor
final class FakeChatAPI: ChatAPI {
    enum Script {
        case lines([String])
        case failure(Error)
        /// Events, then the stream ends with an error (network drop after content).
        case linesThenFailure([String], Error)
        /// A stream the test drives by hand.
        case stream(AsyncThrowingStream<StreamEvent, Error>)
    }

    var scripts: [Script] = []
    var finalizeResult = FinalizeResult()
    /// The next N finalize calls throw a network error.
    var finalizeFailures = 0
    /// Runs when a finalize call was recorded, before it returns or throws.
    var onFinalize: (() -> Void)?
    private(set) var requests: [ChatRequest] = []
    private(set) var finalizeRequests: [FinalizeRequest] = []
    private(set) var feedbackRequests: [FeedbackRequest] = []
    private(set) var crisisRequests: [CrisisResourcesRequest] = []
    /// The next N feedback calls throw a network error.
    var feedbackFailures = 0
    /// Suspends a feedback call after it was recorded, so a test can act while it is in flight.
    var feedbackWait: (() async -> Void)?
    var crisisResult: Result<CrisisResources, Error> = .failure(URLError(.notConnectedToInternet))

    var configResult: Result<ServerConfig, Error> = .failure(URLError(.notConnectedToInternet))

    func serverConfig() async throws -> ServerConfig {
        return try configResult.get()
    }

    init(scripts: [Script] = []) {
        self.scripts = scripts
    }

    func streamChat(_ request: ChatRequest) async throws -> AsyncThrowingStream<StreamEvent, Error> {
        requests.append(request)
        let script: Script = scripts.isEmpty ? .lines([]) : scripts.removeFirst()
        switch script {
        case .failure(let error):
            throw error
        case .lines(let lines):
            let events = SSEParser.parse(lines: lines)
            return AsyncThrowingStream<StreamEvent, Error> { continuation in
                for event in events {
                    continuation.yield(event)
                }
                continuation.finish()
            }
        case .linesThenFailure(let lines, let error):
            let events = SSEParser.parse(lines: lines)
            return AsyncThrowingStream<StreamEvent, Error> { continuation in
                for event in events {
                    continuation.yield(event)
                }
                continuation.finish(throwing: error)
            }
        case .stream(let stream):
            return stream
        }
    }

    func submitFeedback(_ request: FeedbackRequest) async throws {
        feedbackRequests.append(request)
        if let wait = feedbackWait {
            await wait()
        }
        if feedbackFailures > 0 {
            feedbackFailures -= 1
            throw URLError(.notConnectedToInternet)
        }
    }

    func crisisResources(_ request: CrisisResourcesRequest) async throws -> CrisisResources {
        crisisRequests.append(request)
        return try crisisResult.get()
    }

    func finalizeChat(_ request: FinalizeRequest) async throws -> FinalizeResult {
        finalizeRequests.append(request)
        onFinalize?()
        if finalizeFailures > 0 {
            finalizeFailures -= 1
            throw URLError(.notConnectedToInternet)
        }
        return finalizeResult
    }
}

final class FakeScriptureAPI: ScriptureAPI {
    var translationsResult: Result<[TranslationInfo], Error> = .success([])
    var chapterResult: Result<ChapterResponse, Error> = .failure(APIError.notConfigured)
    private(set) var chapterCalls: [(book: String, chapter: Int, translation: String?, language: String?)] = []

    func translations() async throws -> [TranslationInfo] {
        return try translationsResult.get()
    }

    func chapter(book: String, chapter: Int, translation: String?, language: String?) async throws -> ChapterResponse {
        chapterCalls.append((book: book, chapter: chapter, translation: translation, language: language))
        return try chapterResult.get()
    }
}

/// Records what the speech controller asks the engine to do (shared by the rail and shell tests).
@MainActor
final class FakeSpeechEngine: SpeechEngine {
    var onFinish: (@MainActor () -> Void)?
    private(set) var calls: [String] = []

    func speak(_ text: String, languageTag: String) { calls.append("speak:\(languageTag):\(text)") }
    func pause() { calls.append("pause") }
    func resume() { calls.append("resume") }
    func stop() { calls.append("stop") }
}
