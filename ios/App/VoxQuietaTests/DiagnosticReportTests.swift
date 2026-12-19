import XCTest
@testable import VoxQuieta

/// The diagnostic log and report (BITB-439): a bounded in-memory ring buffer that redacts before it
/// stores, and the report text built from it. Nothing here touches the network.
@MainActor
final class DiagnosticReportTests: XCTestCase {
    private let info = DiagnosticDeviceInfo(
        appVersion: "1.2.3",
        build: "61",
        systemVersion: "17.5",
        deviceModel: "iPhone15,2",
        languageCode: "it"
    )

    override func tearDown() {
        LocalizedBundle.shared.select("en")
        super.tearDown()
    }

    // MARK: Ring buffer

    func testALineHasATimestampALevelACategoryAndTheMessage() {
        let log = SupportTestSupport.makeLog()
        log.record(.warning, .network, "church.search http 500")
        XCTAssertEqual(log.lines, ["2027-01-15T08:00:00Z W/network: church.search http 500"])
    }

    func testTheBufferKeepsTheNewestLinesInOrder() {
        let log = SupportTestSupport.makeLog(capacity: 3)
        for index in 1...5 {
            log.record(.info, .app, "event \(index)")
        }
        XCTAssertEqual(log.lines.count, 3)
        XCTAssertTrue(log.lines[0].hasSuffix("event 3"))
        XCTAssertTrue(log.lines[2].hasSuffix("event 5"))
    }

    func testTheDefaultCapacityIsTwoHundredAndClearEmptiesTheBuffer() {
        XCTAssertEqual(DiagnosticLog.defaultCapacity, 200)
        let log = DiagnosticLog()
        for index in 0..<250 {
            log.record(.info, .app, "event \(index)")
        }
        XCTAssertEqual(log.lines.count, 200)
        log.clear()
        XCTAssertTrue(log.lines.isEmpty)
    }

    func testAZeroCapacityStillKeepsOneLine() {
        let log = SupportTestSupport.makeLog(capacity: 0)
        log.record(.info, .app, "a")
        log.record(.info, .app, "b")
        XCTAssertEqual(log.lines.count, 1)
        XCTAssertTrue(log.lines[0].hasSuffix("b"))
    }

    func testRecordingFromManyThreadsIsSafeAndBounded() {
        let log = SupportTestSupport.makeLog(capacity: 50)
        DispatchQueue.concurrentPerform(iterations: 400) { index in
            log.record(.info, .network, "event \(index)")
        }
        XCTAssertEqual(log.lines.count, 50)
    }

    // MARK: Redaction

    func testNewlinesAndControlCharactersBecomeOneLine() {
        XCTAssertEqual(DiagnosticRedactor.sanitize("first\nsecond\tthird\r\nfourth"), "first second third fourth")
    }

    func testEmailsAndAddressesAreMasked() {
        XCTAssertEqual(DiagnosticRedactor.sanitize("failed for me@example.test now"), "failed for [email] now")
        XCTAssertEqual(DiagnosticRedactor.sanitize("GET https://host.example/path?q=1 failed"), "GET [url] failed")
        XCTAssertEqual(DiagnosticRedactor.sanitize("see www.example.test"), "see [url]")
    }

    func testKeyValuePairsKeepTheKeyAndDropTheValue() {
        XCTAssertEqual(DiagnosticRedactor.sanitize("retry token=abc123 key=zzz"), "retry token=[redacted] key=[redacted]")
    }

    func testLongTokenLikeWordsAreMaskedButPlainWordsStay() {
        let token = String(repeating: "A1b2", count: 8)
        XCTAssertEqual(DiagnosticRedactor.sanitize("Bearer \(token)"), "Bearer [redacted]")
        XCTAssertEqual(DiagnosticRedactor.sanitize("turnstile token timeout after 5s"), "turnstile token timeout after 5s")
        XCTAssertEqual(DiagnosticRedactor.sanitize("church.search http 500"), "church.search http 500")
    }

    func testALongMessageIsCut() {
        let words = Array(repeating: "word", count: 100).joined(separator: " ")
        XCTAssertEqual(DiagnosticRedactor.sanitize(words).count, DiagnosticRedactor.maxMessageLength)
    }

    func testRedactionHappensBeforeStorage() {
        let log = SupportTestSupport.makeLog()
        log.record(.error, .contact, "send failed for secret.person@example.test\nBearer \(String(repeating: "Z9", count: 20))")
        let text = log.lines.joined(separator: "\n")
        XCTAssertFalse(text.contains("secret.person"))
        XCTAssertFalse(text.contains("Z9Z9Z9"))
        XCTAssertEqual(log.lines.count, 1)
    }

    func testErrorsAreDescribedByKindAndCodeNeverByTheirText() {
        XCTAssertEqual(DiagnosticLog.describe(URLError(.timedOut)), "URLError -1001")
        XCTAssertEqual(DiagnosticLog.describe(APIError.http(status: 503, body: "body with secret")), "http 503")
        XCTAssertEqual(DiagnosticLog.describe(APIError.notConfigured), "not configured")
        struct Custom: Error {}
        XCTAssertEqual(DiagnosticLog.describe(Custom()), "Custom")
    }

    // MARK: Report text

    func testTheReportListsTheDeviceFactsThenTheLog() {
        let text = DiagnosticReport.text(
            info: info,
            lines: ["line one", "line two"],
            generatedAt: Date(timeIntervalSince1970: 1_800_000_000)
        )
        XCTAssertEqual(
            text,
            """
            Vox Quieta diagnostic report
            Generated: 2027-01-15T08:00:00Z
            App version: 1.2.3 (61)
            iOS: 17.5
            Device: iPhone15,2
            Language: it

            Diagnostic log:
            line one
            line two
            """
        )
    }

    func testAnEmptyLogSaysSo() {
        let text = DiagnosticReport.text(info: info, lines: [], generatedAt: Date(timeIntervalSince1970: 0))
        XCTAssertTrue(text.hasSuffix("Diagnostic log:\n(no log entries captured)"))
    }

    func testTheSummaryLineHasModelSystemVersionAndLanguage() {
        XCTAssertEqual(info.summary, "iPhone15,2 \u{00B7} iOS 17.5 \u{00B7} 1.2.3 (61) \u{00B7} it")
    }

    func testTheReportCarriesNoNamesOrIdentifiers() {
        let text = DiagnosticReport.text(info: info, lines: [], generatedAt: Date(timeIntervalSince1970: 0)).lowercased()
        for forbidden in ["name:", "uuid", "identifier", "email", "token"] {
            XCTAssertFalse(text.contains(forbidden), forbidden)
        }
    }

    // MARK: View model

    func testTheViewModelShowsTheLogCopiesTheReportAndRefreshes() {
        let log = SupportTestSupport.makeLog()
        log.record(.info, .app, "launch")
        var copied: [String] = []
        let model = DiagnosticReportViewModel(
            info: info,
            log: log,
            now: { Date(timeIntervalSince1970: 1_800_000_000) },
            copyToClipboard: { copied.append($0) }
        )
        XCTAssertEqual(model.lines.count, 1)
        XCTAssertFalse(model.didCopy)

        log.record(.warning, .network, "chat.stream http 500")
        XCTAssertEqual(model.lines.count, 1)
        model.refresh()
        XCTAssertEqual(model.lines.count, 2)

        model.copy()
        XCTAssertTrue(model.didCopy)
        XCTAssertEqual(copied, [model.reportText])
        XCTAssertTrue(copied[0].contains("chat.stream http 500"))
        XCTAssertTrue(copied[0].hasPrefix("Vox Quieta diagnostic report"))
    }

    // MARK: Request logging (APIClient)

    func testAFailedRequestIsLoggedWithTheStatusOnly() async throws {
        let transport = ScriptedTransport()
        transport.sendResponses = [HTTPResult(statusCode: 503, data: Data("internal detail".utf8))]
        let log = SupportTestSupport.makeLog()
        let client = APIClient(
            baseURL: TestSupport.makeURL(host: "api-host", path: "/"),
            transport: transport,
            coordinator: TurnstileCoordinator(provider: ScriptedTokenProvider(tokens: ["tok-secret"]), waitSeconds: 0.01, retryWaitSeconds: 0.01),
            userAgent: "VoxQuieta-iOS/test",
            acceptLanguage: "en",
            diagnostics: log
        )
        _ = try? await client.translations()
        XCTAssertEqual(log.lines.count, 1)
        XCTAssertTrue(log.lines[0].hasSuffix("W/network: scripture.translations http 503"))
        XCTAssertFalse(log.lines.joined().contains("api-host"))
        XCTAssertFalse(log.lines.joined().contains("tok-secret"))
    }

    func testASuccessfulRequestLogsNothing() async throws {
        let transport = ScriptedTransport()
        transport.sendResponses = [HTTPResult(statusCode: 200, data: Data(#"{"translations":[]}"#.utf8))]
        let log = SupportTestSupport.makeLog()
        let client = APIClient(
            baseURL: TestSupport.makeURL(host: "api-host", path: "/"),
            transport: transport,
            coordinator: TurnstileCoordinator(provider: ScriptedTokenProvider(tokens: []), waitSeconds: 0.01, retryWaitSeconds: 0.01),
            userAgent: "VoxQuieta-iOS/test",
            acceptLanguage: "en",
            diagnostics: log
        )
        _ = try await client.translations()
        XCTAssertTrue(log.lines.isEmpty)
    }
}
