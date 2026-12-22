import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// Request shape of `POST /api/v1/feedback` and `POST /api/v1/crisis-resources` (BITB-429 P2).
/// The wire keys are also checked against the OpenAPI contract by `scripts/test_ios_parity_contract.py`.
final class FeedbackAPITests: XCTestCase {
    private let base = TestSupport.makeURL(host: "api-host", path: "/")

    private func json(_ endpoint: APIEndpoint) throws -> [String: Any] {
        let request = try endpoint.urlRequest(baseURL: base, userAgent: "UA/1", acceptLanguage: "en")
        let data = try XCTUnwrap(request.httpBody)
        return try XCTUnwrap(JSONSerialization.jsonObject(with: data) as? [String: Any])
    }

    private func makeClient(_ transport: ScriptedTransport, _ provider: ScriptedTokenProvider) -> APIClient {
        return APIClient(
            baseURL: base,
            transport: transport,
            coordinator: TurnstileCoordinator(provider: provider, waitSeconds: 0.01, retryWaitSeconds: 0.01),
            userAgent: "VoxQuieta-iOS/test",
            acceptLanguage: "en"
        )
    }

    // MARK: Feedback body

    func testFeedbackIsAJSONPostToTheFeedbackPath() throws {
        let body = FeedbackRequest(messageId: "m-1", rating: .positive, userMessage: "q", assistantResponse: "a")
        let request = try APIEndpoint.feedback(body).urlRequest(baseURL: base, userAgent: "UA/1", acceptLanguage: "en")
        XCTAssertEqual(request.httpMethod, "POST")
        XCTAssertEqual(request.url?.path, "/api/v1/feedback")
        XCTAssertEqual(request.value(forHTTPHeaderField: "Content-Type"), "application/json")
        XCTAssertEqual(request.value(forHTTPHeaderField: "Accept"), "application/json")
    }

    func testFeedbackMinimalBodyHasOnlyTheFourRequiredFields() throws {
        let body = FeedbackRequest(messageId: "m-1", rating: .positive, userMessage: "q", assistantResponse: "a")
        let fields = try json(.feedback(body))
        XCTAssertEqual(Set(fields.keys), ["message_id", "rating", "user_message", "assistant_response"])
        XCTAssertEqual(fields["message_id"] as? String, "m-1")
        XCTAssertEqual(fields["rating"] as? String, "positive")
        XCTAssertEqual(fields["user_message"] as? String, "q")
        XCTAssertEqual(fields["assistant_response"] as? String, "a")
    }

    func testFeedbackFullBodyCarriesTheBitb398Fields() throws {
        let body = FeedbackRequest(
            messageId: "m-1",
            rating: .negative,
            userMessage: "q",
            assistantResponse: "a",
            comment: "too long",
            reason: "wrong_verse",
            versesCited: ["John 3:16", "Psalm 23:1"],
            modelUsed: "test-model",
            responseTimeMs: 1234,
            sessionId: "s-1"
        )
        let fields = try json(.feedback(body))
        XCTAssertEqual(
            Set(fields.keys),
            [
                "message_id", "rating", "user_message", "assistant_response", "comment", "reason",
                "verses_cited", "model_used", "response_time_ms", "session_id",
            ]
        )
        XCTAssertEqual(fields["rating"] as? String, "negative")
        XCTAssertEqual(fields["comment"] as? String, "too long")
        XCTAssertEqual(fields["reason"] as? String, "wrong_verse")
        XCTAssertEqual(fields["verses_cited"] as? [String], ["John 3:16", "Psalm 23:1"])
        XCTAssertEqual(fields["model_used"] as? String, "test-model")
        XCTAssertEqual(fields["response_time_ms"] as? Int, 1234)
        XCTAssertEqual(fields["session_id"] as? String, "s-1")
    }

    func testFeedbackLeavesOutEmptyOptionalFields() throws {
        let body = FeedbackRequest(
            messageId: "m-1",
            rating: .positive,
            userMessage: "q",
            assistantResponse: "a",
            comment: "",
            reason: nil,
            versesCited: [],
            modelUsed: "",
            responseTimeMs: nil,
            sessionId: nil
        )
        let fields = try json(.feedback(body))
        XCTAssertEqual(Set(fields.keys), ["message_id", "rating", "user_message", "assistant_response"])
    }

    func testAReasonIsOnlySentWithANegativeRating() throws {
        let positive = FeedbackRequest(messageId: "m", rating: .positive, userMessage: "q", assistantResponse: "a", reason: "tone")
        XCTAssertNil(try json(.feedback(positive))["reason"])
        let negative = FeedbackRequest(messageId: "m", rating: .negative, userMessage: "q", assistantResponse: "a", reason: "tone")
        XCTAssertEqual(try json(.feedback(negative))["reason"] as? String, "tone")
    }

    func testFeedbackTextIsCutToTheServerLimits() throws {
        let long = String(repeating: "x", count: 30_000)
        let verses = (0..<80).map { "Verse \($0)" }
        let body = FeedbackRequest(
            messageId: String(repeating: "i", count: 300),
            rating: .negative,
            userMessage: long,
            assistantResponse: long,
            comment: long,
            versesCited: verses
        )
        XCTAssertEqual(body.messageId.count, FeedbackRequest.maxMessageIdLength)
        XCTAssertEqual(body.userMessage.count, FeedbackRequest.maxUserMessageLength)
        XCTAssertEqual(body.assistantResponse.count, FeedbackRequest.maxAssistantResponseLength)
        XCTAssertEqual(body.comment?.count, FeedbackRequest.maxCommentLength)
        XCTAssertEqual(body.versesCited?.count, FeedbackRequest.maxVersesCited)
    }

    func testFeedbackTextIsCutOnUnicodeScalarsNotCharacters() {
        // A flag is one Character but two scalars; the server counts scalars.
        let flags = String(repeating: "\u{1F1EE}\u{1F1F9}", count: FeedbackRequest.maxUserMessageLength)
        let body = FeedbackRequest(messageId: "m", rating: .positive, userMessage: flags, assistantResponse: "a")
        XCTAssertEqual(body.userMessage.unicodeScalars.count, FeedbackRequest.maxUserMessageLength)
    }

    // MARK: Crisis resources body

    func testCrisisResourcesIsAJSONPostWithABodyAndNoQuery() throws {
        let body = CrisisResourcesRequest(country: "IT", language: "it", kind: "self_harm")
        let request = try APIEndpoint.crisisResources(body).urlRequest(baseURL: base, userAgent: "UA", acceptLanguage: nil)
        XCTAssertEqual(request.httpMethod, "POST")
        XCTAssertEqual(request.url?.path, "/api/v1/crisis-resources")
        XCTAssertNil(request.url?.query, "the picked country never goes in the address")
        let fields = try json(.crisisResources(body))
        XCTAssertEqual(fields["country"] as? String, "IT")
        XCTAssertEqual(fields["language"] as? String, "it")
        XCTAssertEqual(fields["kind"] as? String, "self_harm")
    }

    func testCrisisResourcesOmitsALanguageThatIsNil() throws {
        let fields = try json(.crisisResources(CrisisResourcesRequest(country: "US", language: nil, kind: "threat_to_others")))
        XCTAssertEqual(Set(fields.keys), ["country", "kind"])
    }

    // MARK: Client

    func testFeedbackPostCarriesATokenAndReturnsOnSuccess() async throws {
        let transport = ScriptedTransport()
        transport.sendResponses = [HTTPResult(statusCode: 200, data: Data(#"{"id":1,"message_id":"m-1","rating":"positive","created_at":"2026-01-01T00:00:00Z"}"#.utf8))]
        let provider = ScriptedTokenProvider(tokens: ["tok-1"])
        let client = makeClient(transport, provider)

        try await client.submitFeedback(FeedbackRequest(messageId: "m-1", rating: .positive, userMessage: "q", assistantResponse: "a"))

        XCTAssertEqual(transport.requests.count, 1)
        XCTAssertEqual(transport.requests[0].value(forHTTPHeaderField: TurnstileCoordinator.headerName), "tok-1")
    }

    func testFeedbackRejectedByTheServerThrows() async throws {
        let transport = ScriptedTransport()
        transport.sendResponses = [HTTPResult(statusCode: 422, data: Data("bad".utf8))]
        let client = makeClient(transport, ScriptedTokenProvider(tokens: ["tok-1"]))
        do {
            try await client.submitFeedback(FeedbackRequest(messageId: "m-1", rating: .positive, userMessage: "q", assistantResponse: "a"))
            XCTFail("expected an error")
        } catch let error as APIError {
            XCTAssertEqual(error, APIError.http(status: 422, body: "bad"))
        }
    }

    func testCrisisResourcesResponseDecodesIntoTheCard() async throws {
        let transport = ScriptedTransport()
        let payload = #"{"kind":"self_harm","country":"GB","country_source":"override","emergency":{"number":"999"},"lines":[{"name":"Line","phone":"0800 111 111"}],"international_url":"https://example.test/help","available_countries":["GB","US"]}"#
        transport.sendResponses = [HTTPResult(statusCode: 200, data: Data(payload.utf8))]
        let client = makeClient(transport, ScriptedTokenProvider(tokens: ["tok-1"]))

        let card = try await client.crisisResources(CrisisResourcesRequest(country: "GB", language: "en", kind: "self_harm"))

        XCTAssertEqual(card.country, "GB")
        XCTAssertEqual(card.emergencyNumber, "999")
        XCTAssertEqual(card.lines.first?.phone, "0800 111 111")
        XCTAssertEqual(card.availableCountries, ["GB", "US"])
        XCTAssertEqual(transport.requests[0].value(forHTTPHeaderField: TurnstileCoordinator.headerName), "tok-1")
    }

    func testUnconfiguredAPIFailsBothCalls() async {
        let api = UnconfiguredAPI()
        do {
            try await api.submitFeedback(FeedbackRequest(messageId: "m", rating: .positive, userMessage: "", assistantResponse: ""))
            XCTFail("expected an error")
        } catch {
            XCTAssertEqual(error as? APIError, APIError.notConfigured)
        }
        do {
            _ = try await api.crisisResources(CrisisResourcesRequest(country: "US", language: nil, kind: "self_harm"))
            XCTFail("expected an error")
        } catch {
            XCTAssertEqual(error as? APIError, APIError.notConfigured)
        }
    }
}
