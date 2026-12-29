import Foundation
import VoxQuietaCore

/// What the chat view model needs from the network.
protocol ChatAPI {
    func streamChat(_ request: ChatRequest) async throws -> AsyncThrowingStream<StreamEvent, Error>
    func finalizeChat(_ request: FinalizeRequest) async throws -> FinalizeResult
    /// `POST /api/v1/feedback`: throws unless the server accepted the rating.
    func submitFeedback(_ request: FeedbackRequest) async throws
    /// `POST /api/v1/crisis-resources`: the crisis card for the country the user picked.
    func crisisResources(_ request: CrisisResourcesRequest) async throws -> CrisisResources
    /// `GET /config`: the public client configuration (BITB-471).
    func serverConfig() async throws -> ServerConfig
}

/// What the verse sheet and settings need from the network.
protocol ScriptureAPI {
    func translations() async throws -> [TranslationInfo]
    func chapter(book: String, chapter: Int, translation: String?, language: String?) async throws -> ChapterResponse
}

/// What the church finder and the contact form need from the network (BITB-439).
protocol SupportAPI {
    /// `POST /api/v1/church/search`: churches near a typed city or place.
    func searchChurches(_ request: ChurchSearchRequest) async throws -> ChurchSearchResponse
    /// `POST /api/v1/feedback/contact`: throws unless the server accepted the message.
    func submitContact(_ request: ContactRequest) async throws
}

/// URLSession-backed client. Every request goes through the `TurnstileCoordinator`, which
/// attaches a single-use token to POSTs, retries a 403 once and fails open on a token timeout.
struct APIClient: ChatAPI, ScriptureAPI, SupportAPI {
    let baseURL: URL
    let transport: HTTPTransport
    let coordinator: TurnstileCoordinator
    let userAgent: String
    let acceptLanguage: String?
    /// Receives content-free lines for the diagnostic report: failed requests (status or error kind)
    /// and the sizes and times of chat replies. Never an address, a body, a token or any text.
    let diagnostics: DiagnosticLog

    init(
        baseURL: URL,
        transport: HTTPTransport = URLSessionTransport(),
        coordinator: TurnstileCoordinator,
        userAgent: String = APIClient.defaultUserAgent(),
        acceptLanguage: String? = nil,
        diagnostics: DiagnosticLog = DiagnosticLog.shared
    ) {
        self.baseURL = baseURL
        self.transport = transport
        self.coordinator = coordinator
        self.userAgent = userAgent
        self.acceptLanguage = acceptLanguage
        self.diagnostics = diagnostics
    }

    static func defaultUserAgent(bundle: Bundle = .main) -> String {
        let version = bundle.infoDictionary?["CFBundleShortVersionString"] as? String ?? "0"
        return "VoxQuieta-iOS/\(version)"
    }

    func streamChat(_ request: ChatRequest) async throws -> AsyncThrowingStream<StreamEvent, Error> {
        let started = Date()
        let diagnostics = self.diagnostics
        diagnostics.record(.info, .chat, "stream requested")
        let urlRequest = try APIEndpoint.chatStream(request)
            .urlRequest(baseURL: baseURL, userAgent: userAgent, acceptLanguage: acceptLanguage)
        let transport = self.transport
        let response: StreamResponse
        do {
            response = try await coordinator.perform(
                urlRequest,
                send: { (outgoing: URLRequest) async throws -> StreamResponse in
                    return try await transport.stream(outgoing)
                },
                statusCode: { (response: StreamResponse) -> Int in
                    return response.statusCode
                }
            )
        } catch {
            diagnostics.record(.warning, .network, "chat.stream failed: \(DiagnosticLog.describe(error))")
            throw error
        }
        guard (200..<300).contains(response.statusCode) else {
            diagnostics.record(.warning, .network, "chat.stream http \(response.statusCode)")
            throw APIError.http(status: response.statusCode, body: response.errorBody)
        }
        let lines = response.lines
        return AsyncThrowingStream<StreamEvent, Error> { continuation in
            let task = Task {
                var trace = ChatStreamTrace(started: started)
                do {
                    for try await event in SSEParser.events(from: lines) {
                        if let line = trace.note(event, at: Date()) {
                            diagnostics.record(.info, .chat, line)
                        }
                        continuation.yield(event)
                    }
                    let outcome = Task.isCancelled ? "cancelled" : "ended"
                    diagnostics.record(.info, .chat, trace.summary(outcome, at: Date()))
                    continuation.finish()
                } catch {
                    let outcome = Task.isCancelled ? "cancelled" : "broke (\(DiagnosticLog.describe(error)))"
                    diagnostics.record(.warning, .chat, trace.summary(outcome, at: Date()))
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in
                task.cancel()
            }
        }
    }

    func finalizeChat(_ request: FinalizeRequest) async throws -> FinalizeResult {
        return try await fetch(.chatFinalize(request), as: FinalizeResult.self)
    }

    func submitFeedback(_ request: FeedbackRequest) async throws {
        _ = try await fetchData(.feedback(request))
    }

    func crisisResources(_ request: CrisisResourcesRequest) async throws -> CrisisResources {
        return try await fetch(.crisisResources(request), as: CrisisResources.self)
    }

    func serverConfig() async throws -> ServerConfig {
        return try await fetch(.config, as: ServerConfig.self)
    }

    func searchChurches(_ request: ChurchSearchRequest) async throws -> ChurchSearchResponse {
        return try await fetch(.churchSearch(request), as: ChurchSearchResponse.self)
    }

    func submitContact(_ request: ContactRequest) async throws {
        _ = try await fetchData(.contact(request))
    }

    func translations() async throws -> [TranslationInfo] {
        return try await fetch(.translations, as: TranslationsResponse.self).translations
    }

    func chapter(book: String, chapter: Int, translation: String?, language: String?) async throws -> ChapterResponse {
        return try await fetch(
            .chapter(book: book, chapter: chapter, translation: translation, language: language),
            as: ChapterResponse.self
        )
    }

    private func fetch<T: Decodable>(_ endpoint: APIEndpoint, as type: T.Type) async throws -> T {
        let data = try await fetchData(endpoint)
        return try JSONDecoder().decode(type, from: data)
    }

    /// Sends a non-streaming request through the Turnstile coordinator and returns the body of a
    /// 2xx answer; any other status becomes `APIError.http`.
    private func fetchData(_ endpoint: APIEndpoint) async throws -> Data {
        let urlRequest = try endpoint.urlRequest(baseURL: baseURL, userAgent: userAgent, acceptLanguage: acceptLanguage)
        let transport = self.transport
        let result: HTTPResult
        do {
            result = try await coordinator.perform(
                urlRequest,
                send: { (outgoing: URLRequest) async throws -> HTTPResult in
                    return try await transport.send(outgoing)
                },
                statusCode: { (result: HTTPResult) -> Int in
                    return result.statusCode
                }
            )
        } catch {
            diagnostics.record(.warning, .network, "\(endpoint.logName) failed: \(DiagnosticLog.describe(error))")
            throw error
        }
        guard (200..<300).contains(result.statusCode) else {
            diagnostics.record(.warning, .network, "\(endpoint.logName) http \(result.statusCode)")
            let body = String(data: result.data.prefix(4096), encoding: .utf8) ?? ""
            throw APIError.http(status: result.statusCode, body: body)
        }
        return result.data
    }
}

/// Stand-in used when the build has no configuration: every call fails with `notConfigured`,
/// so the UI shows a clear message and nothing touches the network.
struct UnconfiguredAPI: ChatAPI, ScriptureAPI, SupportAPI {
    func streamChat(_ request: ChatRequest) async throws -> AsyncThrowingStream<StreamEvent, Error> {
        throw APIError.notConfigured
    }

    func finalizeChat(_ request: FinalizeRequest) async throws -> FinalizeResult {
        throw APIError.notConfigured
    }

    func submitFeedback(_ request: FeedbackRequest) async throws {
        throw APIError.notConfigured
    }

    func serverConfig() async throws -> ServerConfig {
        throw APIError.notConfigured
    }

    func crisisResources(_ request: CrisisResourcesRequest) async throws -> CrisisResources {
        throw APIError.notConfigured
    }

    func searchChurches(_ request: ChurchSearchRequest) async throws -> ChurchSearchResponse {
        throw APIError.notConfigured
    }

    func submitContact(_ request: ContactRequest) async throws {
        throw APIError.notConfigured
    }

    func translations() async throws -> [TranslationInfo] {
        throw APIError.notConfigured
    }

    func chapter(book: String, chapter: Int, translation: String?, language: String?) async throws -> ChapterResponse {
        throw APIError.notConfigured
    }
}
