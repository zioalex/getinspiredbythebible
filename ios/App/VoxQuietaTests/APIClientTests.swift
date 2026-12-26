import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// Scripted token provider: hands out `tokens` in order (nil = timeout) and records calls.
actor ScriptedTokenProvider: TurnstileTokenProvider {
    private var tokens: [String?]
    private(set) var requestCount = 0
    private(set) var resetCount = 0

    init(tokens: [String?]) {
        self.tokens = tokens
    }

    func requestToken(timeoutSeconds: TimeInterval) async -> String? {
        requestCount += 1
        return tokens.isEmpty ? nil : tokens.removeFirst()
    }

    func reset() async {
        resetCount += 1
    }
}

/// Scripted transport: returns queued responses in order and records every request.
final class ScriptedTransport: HTTPTransport {
    var streamResponses: [StreamResponse] = []
    var sendResponses: [HTTPResult] = []
    private(set) var requests: [URLRequest] = []

    static func stream(status: Int, lines: [String] = [], errorBody: String = "") -> StreamResponse {
        let stream = AsyncThrowingStream<String, Error> { continuation in
            for line in lines {
                continuation.yield(line)
            }
            continuation.finish()
        }
        return StreamResponse(statusCode: status, lines: stream, errorBody: errorBody)
    }

    func send(_ request: URLRequest) async throws -> HTTPResult {
        requests.append(request)
        return sendResponses.isEmpty ? HTTPResult(statusCode: 200, data: Data()) : sendResponses.removeFirst()
    }

    func stream(_ request: URLRequest) async throws -> StreamResponse {
        requests.append(request)
        return streamResponses.isEmpty ? ScriptedTransport.stream(status: 200) : streamResponses.removeFirst()
    }
}

final class APIClientTests: XCTestCase {
    private let base = TestSupport.makeURL(host: "api-host", path: "/")

    private func makeClient(_ transport: ScriptedTransport, _ provider: ScriptedTokenProvider) -> APIClient {
        return APIClient(
            baseURL: base,
            transport: transport,
            coordinator: TurnstileCoordinator(provider: provider, waitSeconds: 0.01, retryWaitSeconds: 0.01),
            userAgent: "VoxQuieta-iOS/test",
            acceptLanguage: "en"
        )
    }

    private func collect(_ stream: AsyncThrowingStream<StreamEvent, Error>) async throws -> [StreamEvent] {
        var events: [StreamEvent] = []
        for try await event in stream {
            events.append(event)
        }
        return events
    }

    // MARK: Request construction

    func testChatStreamRequestIsAJSONPostWithHeadersAndSnakeCaseBody() throws {
        let body = ChatRequest(message: "Hi", sessionId: "s-1", preferredTranslation: "kjv", language: "en")
        let request = try APIEndpoint.chatStream(body).urlRequest(baseURL: base, userAgent: "UA/1", acceptLanguage: "en")

        XCTAssertEqual(request.httpMethod, "POST")
        XCTAssertEqual(request.url?.path, "/api/v1/chat/stream")
        XCTAssertEqual(request.url?.host, base.host)
        XCTAssertEqual(request.value(forHTTPHeaderField: "Content-Type"), "application/json")
        XCTAssertEqual(request.value(forHTTPHeaderField: "Accept"), "text/event-stream")
        XCTAssertEqual(request.value(forHTTPHeaderField: "User-Agent"), "UA/1")
        XCTAssertEqual(request.value(forHTTPHeaderField: "Accept-Language"), "en")
        let data = try XCTUnwrap(request.httpBody)
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
        XCTAssertEqual(json["message"] as? String, "Hi")
        XCTAssertEqual(json["session_id"] as? String, "s-1")
        XCTAssertEqual(json["preferred_translation"] as? String, "kjv")
        XCTAssertEqual(json["supports_crisis_card"] as? Bool, true)
        XCTAssertNotNil(json["conversation_history"])
    }

    func testConfigIsAGetAtTheApiRootAndDecodesTheSessionLimit() throws {
        let base = TestSupport.makeURL()
        let request = try APIEndpoint.config.urlRequest(baseURL: base, userAgent: "UA", acceptLanguage: nil)
        XCTAssertEqual(request.httpMethod, "GET")
        XCTAssertEqual(request.url?.path, "/config")

        let json = Data(#"{"chat":{"max_message_length":500,"session_max_requests":25},"features":{}}"#.utf8)
        let config = try JSONDecoder().decode(ServerConfig.self, from: json)
        XCTAssertEqual(config.chat?.sessionMaxRequests, 25)
    }

    func testGetRequestsHaveNoBodyAndNoContentType() throws {
        let request = try APIEndpoint.translations.urlRequest(baseURL: base, userAgent: "UA/1", acceptLanguage: nil)
        XCTAssertEqual(request.httpMethod, "GET")
        XCTAssertEqual(request.url?.path, "/api/v1/scripture/translations")
        XCTAssertNil(request.httpBody)
        XCTAssertNil(request.value(forHTTPHeaderField: "Content-Type"))
        XCTAssertNil(request.value(forHTTPHeaderField: TurnstileCoordinator.headerName))
        XCTAssertEqual(request.value(forHTTPHeaderField: "Accept"), "application/json")
    }

    func testChapterRequestEncodesTheBookAndOptionalQuery() throws {
        let withQuery = try APIEndpoint.chapter(book: "1 Corinthians", chapter: 13, translation: "kjv", language: "en")
            .urlRequest(baseURL: base, userAgent: "UA", acceptLanguage: nil)
        XCTAssertEqual(withQuery.url?.path, "/api/v1/scripture/chapter/1 Corinthians/13")
        XCTAssertTrue(withQuery.url?.absoluteString.contains("1%20Corinthians") ?? false)
        XCTAssertEqual(withQuery.url?.query, "translation=kjv&lang=en")

        let without = try APIEndpoint.chapter(book: "John", chapter: 3, translation: "", language: nil)
            .urlRequest(baseURL: base, userAgent: "UA", acceptLanguage: nil)
        XCTAssertNil(without.url?.query)
    }

    func testBasePathPrefixIsKept() throws {
        let prefixed = TestSupport.makeURL(host: "api-host", path: "/prefix/")
        let request = try APIEndpoint.translations.urlRequest(baseURL: prefixed, userAgent: "UA", acceptLanguage: nil)
        XCTAssertEqual(request.url?.path, "/prefix/api/v1/scripture/translations")
    }

    func testFinalizeBodyUsesSnakeCaseKeysAndIosPlatform() throws {
        let body = FinalizeRequest(
            message: "m",
            assistantText: "a",
            conversationHistory: [],
            preferredTranslation: nil,
            language: "en",
            sessionId: "s",
            messageId: nil,
            reason: "eof"
        )
        let request = try APIEndpoint.chatFinalize(body).urlRequest(baseURL: base, userAgent: "UA", acceptLanguage: nil)
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: try XCTUnwrap(request.httpBody)) as? [String: Any])
        XCTAssertEqual(json["assistant_text"] as? String, "a")
        XCTAssertEqual(json["session_id"] as? String, "s")
        XCTAssertEqual(json["platform"] as? String, "ios")
        XCTAssertNil(json["preferred_translation"])
        XCTAssertNil(json["message_id"])
    }

    // MARK: Turnstile coordinator around every POST

    func testStreamPostCarriesATokenAndConsumesIt() async throws {
        let transport = ScriptedTransport()
        transport.streamResponses = [ScriptedTransport.stream(status: 200, lines: TestSupport.johnLines)]
        let provider = ScriptedTokenProvider(tokens: ["tok-1"])
        let client = makeClient(transport, provider)

        let events = try await collect(try await client.streamChat(ChatRequest(message: "Hi", sessionId: "s")))

        XCTAssertEqual(transport.requests.count, 1)
        XCTAssertEqual(transport.requests[0].value(forHTTPHeaderField: TurnstileCoordinator.headerName), "tok-1")
        let resets = await provider.resetCount
        XCTAssertGreaterThanOrEqual(resets, 1, "a token is single use and must be consumed")
        XCTAssertEqual(events.count, 4)
    }

    func testForbiddenResponseIsRetriedExactlyOnceWithAFreshToken() async throws {
        let transport = ScriptedTransport()
        transport.streamResponses = [
            ScriptedTransport.stream(status: 403, errorBody: "forbidden"),
            ScriptedTransport.stream(status: 200, lines: TestSupport.johnLines),
        ]
        let provider = ScriptedTokenProvider(tokens: ["tok-1", "tok-2"])
        let client = makeClient(transport, provider)

        let events = try await collect(try await client.streamChat(ChatRequest(message: "Hi", sessionId: "s")))

        XCTAssertEqual(transport.requests.count, 2)
        XCTAssertEqual(transport.requests[0].value(forHTTPHeaderField: TurnstileCoordinator.headerName), "tok-1")
        XCTAssertEqual(transport.requests[1].value(forHTTPHeaderField: TurnstileCoordinator.headerName), "tok-2")
        XCTAssertEqual(events.count, 4)
    }

    func testPersistentForbiddenSurfacesAsAnHTTPError() async throws {
        let transport = ScriptedTransport()
        transport.streamResponses = [
            ScriptedTransport.stream(status: 403, errorBody: "no"),
            ScriptedTransport.stream(status: 403, errorBody: "still no"),
        ]
        let client = makeClient(transport, ScriptedTokenProvider(tokens: ["a", "b"]))
        do {
            _ = try await client.streamChat(ChatRequest(message: "Hi", sessionId: "s"))
            XCTFail("expected an error")
        } catch let error as APIError {
            XCTAssertEqual(error, APIError.http(status: 403, body: "still no"))
        }
        XCTAssertEqual(transport.requests.count, 2, "exactly one retry")
    }

    func testTokenTimeoutFailsOpenAndSendsWithoutAHeader() async throws {
        let transport = ScriptedTransport()
        transport.streamResponses = [ScriptedTransport.stream(status: 200, lines: TestSupport.johnLines)]
        let client = makeClient(transport, ScriptedTokenProvider(tokens: [nil]))

        _ = try await client.streamChat(ChatRequest(message: "Hi", sessionId: "s"))

        XCTAssertEqual(transport.requests.count, 1)
        XCTAssertNil(transport.requests[0].value(forHTTPHeaderField: TurnstileCoordinator.headerName))
    }

    func testGetRequestsNeverAskForATokenAndAreNotRetried() async throws {
        let transport = ScriptedTransport()
        let json = #"{"translations":[{"code":"kjv","name":"King James","language":"English","language_code":"en","year":1611}]}"#
        transport.sendResponses = [HTTPResult(statusCode: 200, data: Data(json.utf8))]
        let provider = ScriptedTokenProvider(tokens: ["unused"])
        let client = makeClient(transport, provider)

        let translations = try await client.translations()

        XCTAssertEqual(translations.map { $0.code }, ["kjv"])
        XCTAssertEqual(translations[0].languageCode, "en")
        XCTAssertNil(transport.requests[0].value(forHTTPHeaderField: TurnstileCoordinator.headerName))
        let requested = await provider.requestCount
        XCTAssertEqual(requested, 0)
    }

    func testFinalizeIsUngatedByTheCoordinator() async throws {
        let transport = ScriptedTransport()
        transport.sendResponses = [HTTPResult(statusCode: 200, data: Data(#"{"corrected_message":"Done.","follow_ups":["Next?"],"truncated":false}"#.utf8))]
        let provider = ScriptedTokenProvider(tokens: ["unused"])
        let client = makeClient(transport, provider)

        let result = try await client.finalizeChat(FinalizeRequest(
            message: "m", assistantText: "a", conversationHistory: [], preferredTranslation: nil,
            language: nil, sessionId: "s", messageId: nil, reason: "eof"
        ))

        XCTAssertEqual(result.correctedMessage, "Done.")
        XCTAssertEqual(result.followUps, ["Next?"])
        XCTAssertNil(transport.requests[0].value(forHTTPHeaderField: TurnstileCoordinator.headerName))
        let requested = await provider.requestCount
        XCTAssertEqual(requested, 0)
    }

    func testChapterResponseDecodes() async throws {
        let transport = ScriptedTransport()
        let json = #"{"book":"John","chapter":3,"verses":[{"verse":16,"text":"For God so loved the world."}],"translation":"kjv","localized_book":"John","translation_name":"King James Version"}"#
        transport.sendResponses = [HTTPResult(statusCode: 200, data: Data(json.utf8))]
        let client = makeClient(transport, ScriptedTokenProvider(tokens: []))

        let chapter = try await client.chapter(book: "John", chapter: 3, translation: "kjv", language: "en")

        XCTAssertEqual(chapter.verses.first?.verse, 16)
        XCTAssertEqual(chapter.translationName, "King James Version")
    }

    func testServerErrorOnAGetThrows() async throws {
        let transport = ScriptedTransport()
        transport.sendResponses = [HTTPResult(statusCode: 500, data: Data("oops".utf8))]
        let client = makeClient(transport, ScriptedTokenProvider(tokens: []))
        do {
            _ = try await client.translations()
            XCTFail("expected an error")
        } catch let error as APIError {
            XCTAssertEqual(error, APIError.http(status: 500, body: "oops"))
        }
    }
}
