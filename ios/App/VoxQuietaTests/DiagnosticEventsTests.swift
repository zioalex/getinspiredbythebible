import UIKit
import VoxQuietaCore
import XCTest
@testable import VoxQuieta

/// What the diagnostic report records about a chat reply and the app (BITB-557).
final class DiagnosticEventsTests: XCTestCase {
    private func makeClient(_ transport: ScriptedTransport, _ log: DiagnosticLog) -> APIClient {
        return APIClient(
            baseURL: TestSupport.makeURL(host: "api-host", path: "/"),
            transport: transport,
            coordinator: TurnstileCoordinator(
                provider: ScriptedTokenProvider(tokens: ["tok-1"]), waitSeconds: 0.01, retryWaitSeconds: 0.01
            ),
            userAgent: "VoxQuieta-iOS/test",
            acceptLanguage: "en",
            diagnostics: log
        )
    }

    func testAReplyIsLoggedWithSizesAndWithoutItsText() async throws {
        let transport = ScriptedTransport()
        transport.streamResponses = [ScriptedTransport.stream(status: 200, lines: TestSupport.johnLines)]
        let log = SupportTestSupport.makeLog()

        let stream = try await makeClient(transport, log)
            .streamChat(ChatRequest(message: "Private question", sessionId: "s"))
        for try await _ in stream {}

        let text = log.lines.joined(separator: "\n")
        XCTAssertTrue(text.contains("I/chat: stream requested"), text)
        XCTAssertTrue(text.contains("I/chat: stream first text after"), text)
        let count = "God loved the world (John 3:16).".count
        XCTAssertTrue(text.contains("I/chat: stream ended: \(count) chars"), text)
        XCTAssertTrue(text.contains("completion yes"), text)
        XCTAssertFalse(text.contains("God loved"), text)
        XCTAssertFalse(text.contains("Private question"), text)
    }

    func testAnEmptyReplyIsVisibleInTheLog() async throws {
        let transport = ScriptedTransport()
        transport.streamResponses = [ScriptedTransport.stream(status: 200)]
        let log = SupportTestSupport.makeLog()

        let stream = try await makeClient(transport, log).streamChat(ChatRequest(message: "Hi", sessionId: "s"))
        for try await _ in stream {}

        let text = log.lines.joined(separator: "\n")
        XCTAssertTrue(text.contains("stream ended: 0 chars"), text)
        XCTAssertTrue(text.contains("completion no"), text)
    }

    func testTheCorrectedLengthIsLoggedAndACrisisCardIsNot() async throws {
        let transport = ScriptedTransport()
        transport.streamResponses = [ScriptedTransport.stream(status: 200, lines: [
            TestSupport.contentLine("short"),
            #"data: {"type":"crisis_resources","resources":[]}"#,
            #"data: {"type":"completion","verses_cited":[],"corrected_message":"a longer text","follow_ups":["one","two"]}"#,
        ])]
        let log = SupportTestSupport.makeLog()

        let stream = try await makeClient(transport, log).streamChat(ChatRequest(message: "Hi", sessionId: "s"))
        for try await _ in stream {}

        let text = log.lines.joined(separator: "\n")
        XCTAssertTrue(text.contains("stream ended: 13 chars"), text)
        XCTAssertTrue(text.contains("completion yes, followups 2"), text)
        XCTAssertFalse(text.lowercased().contains("crisis"), text)
    }

    func testAnErrorEventAndABrokenStreamAreLogged() async throws {
        let transport = ScriptedTransport()
        let errorLine = #"data: {"type":"error","error":"Sorry","error_code":"llm_error"}"#
        let lines = AsyncThrowingStream<String, Error> { continuation in
            continuation.yield(errorLine)
            continuation.finish(throwing: URLError(.networkConnectionLost))
        }
        transport.streamResponses = [StreamResponse(statusCode: 200, lines: lines, errorBody: "")]
        let log = SupportTestSupport.makeLog()

        let stream = try await makeClient(transport, log).streamChat(ChatRequest(message: "Hi", sessionId: "s"))
        do {
            for try await _ in stream {}
            XCTFail("the stream should have broken")
        } catch {}

        let text = log.lines.joined(separator: "\n")
        XCTAssertTrue(text.contains("stream error event llm_error"), text)
        XCTAssertTrue(text.contains("W/chat: stream broke (URLError -1005): 0 chars"), text)
        XCTAssertFalse(text.contains("Sorry"), text)
    }

    @MainActor
    func testSystemEventsAreLogged() {
        let log = SupportTestSupport.makeLog()
        let center = NotificationCenter()
        DiagnosticAppEvents.start(log: log, center: center)

        center.post(name: UIResponder.keyboardDidShowNotification, object: nil)
        center.post(name: UIApplication.didReceiveMemoryWarningNotification, object: nil)

        center.post(name: UIApplication.didEnterBackgroundNotification, object: nil)
        center.post(name: UIApplication.willEnterForegroundNotification, object: nil)

        XCTAssertEqual(log.lines.count, 4)
        XCTAssertTrue(log.lines[2].hasSuffix("I/app: entered background"), log.lines[2])
        XCTAssertTrue(log.lines[3].hasSuffix("I/app: entering foreground"), log.lines[3])
        XCTAssertTrue(log.lines[0].hasSuffix("I/app: keyboard shown"), log.lines[0])
        XCTAssertTrue(log.lines[1].hasSuffix("W/app: memory warning"), log.lines[1])
    }
}
