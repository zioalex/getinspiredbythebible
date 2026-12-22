import XCTest
import VoxQuietaCore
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

    func testBareHostnamesAndPathsAreMasked() {
        XCTAssertEqual(DiagnosticRedactor.sanitize("connect to api.example.org failed"), "connect to [host] failed")
        XCTAssertEqual(DiagnosticRedactor.sanitize("host my-server.example.com."), "host [host]")
        XCTAssertEqual(DiagnosticRedactor.sanitize("GET api/v1/church/search"), "GET [redacted]")
        XCTAssertEqual(DiagnosticRedactor.sanitize("file /var/mobile/x"), "file [redacted]")
        // Event names are not hostnames.
        XCTAssertEqual(DiagnosticRedactor.sanitize("church.search http 500"), "church.search http 500")
        XCTAssertEqual(DiagnosticRedactor.sanitize("scripture.chapter failed"), "scripture.chapter failed")
    }

    func testSensitiveKeyValuePairsWithAColonAreMasked() {
        XCTAssertEqual(DiagnosticRedactor.sanitize("token:abc123 ok"), "token:[redacted] ok")
        XCTAssertEqual(DiagnosticRedactor.sanitize("Password:hunter2"), "Password:[redacted]")
        XCTAssertEqual(DiagnosticRedactor.sanitize("email:someone"), "email:[redacted]")
        XCTAssertEqual(DiagnosticRedactor.sanitize("authorization:xyz"), "authorization:[redacted]")
        XCTAssertEqual(DiagnosticRedactor.sanitize("secret:s apikey:k"), "secret:[redacted] apikey:[redacted]")
        // A key and its value in two words.
        XCTAssertEqual(DiagnosticRedactor.sanitize("token: abc123 next"), "token: [redacted] next")
        // Harmless colons stay.
        XCTAssertEqual(DiagnosticRedactor.sanitize("search failed: URLError -1001"), "search failed: URLError -1001")
        XCTAssertEqual(DiagnosticRedactor.sanitize("status:500"), "status:500")
    }

    func testAPortAfterAHostnameDoesNotHideIt() {
        XCTAssertEqual(DiagnosticRedactor.sanitize("connect api.example.org:8443 failed"), "connect [host] failed")
        XCTAssertEqual(DiagnosticRedactor.sanitize("status:500"), "status:500")
    }

    func testDottedQuadsAreMaskedButVersionNumbersStay() {
        XCTAssertEqual(DiagnosticRedactor.sanitize("peer 192.0.2.10 reset"), "peer [host] reset")
        XCTAssertEqual(DiagnosticRedactor.sanitize("peer 192.0.2.10:8080 reset"), "peer [host] reset")
        XCTAssertEqual(DiagnosticRedactor.sanitize("iOS 17.5 build 1.2.3"), "iOS 17.5 build 1.2.3")
    }

    func testTheWordAfterABearerMarkerIsMasked() {
        XCTAssertEqual(DiagnosticRedactor.sanitize("sent Bearer abc123 ok"), "sent Bearer [redacted] ok")
        XCTAssertEqual(DiagnosticRedactor.sanitize("sent bearer abc123"), "sent bearer [redacted]")
        XCTAssertEqual(DiagnosticRedactor.sanitize("BEARER xyz"), "BEARER [redacted]")
    }

    func testTheWordAfterAStandaloneEqualsSignIsMasked() {
        XCTAssertEqual(DiagnosticRedactor.sanitize("secret = abc123 next"), "secret = [redacted] next")
        XCTAssertEqual(DiagnosticRedactor.sanitize("a = b"), "a = [redacted]")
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
            api: FakeSupportAPI(),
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

    // MARK: Send report with log (Android sendDiagnosticEmail)

    private func makeSendModel(_ api: FakeSupportAPI, log: DiagnosticLog = SupportTestSupport.makeLog()) -> DiagnosticReportViewModel {
        let model = DiagnosticReportViewModel(
            api: api,
            info: info,
            log: log,
            now: { Date(timeIntervalSince1970: 1_800_000_000) },
            copyToClipboard: { _ in }
        )
        model.doing = "I tapped a verse"
        model.expected = "It should open"
        model.email = "me@example.test"
        return model
    }

    func testAnIncompleteReportSendsNothingAndShowsTheErrors() async {
        let api = FakeSupportAPI()
        let model = makeSendModel(api)
        model.doing = "  "
        model.email = ""
        XCTAssertFalse(model.canSubmit)
        await model.submit()
        XCTAssertTrue(api.contactRequests.isEmpty)
        XCTAssertTrue(model.touched)
        XCTAssertTrue(model.doingMissing)
        XCTAssertEqual(model.emailErrorText, L10n.contactEmailRequired)
        model.email = "nope"
        XCTAssertEqual(model.emailErrorText, L10n.contactEmailInvalid)
    }

    func testTheReportIsSentAsABugWithTheAnswersTheDeviceFactsAndTheLog() async {
        let api = FakeSupportAPI()
        let log = SupportTestSupport.makeLog()
        log.record(.warning, .network, "chat.stream http 500")
        let model = makeSendModel(api, log: log)
        XCTAssertTrue(model.canSubmit)
        await model.submit()
        XCTAssertEqual(model.state, .success)
        XCTAssertEqual(api.contactRequests.count, 1)
        let request = api.contactRequests[0]
        XCTAssertEqual(request.subject, "bug")
        XCTAssertEqual(request.email, "me@example.test")
        XCTAssertTrue(request.message.hasPrefix("What were you doing?\nI tapped a verse\n\nWhat did you expect to happen?\nIt should open\n\n---\n"))
        XCTAssertTrue(request.message.contains("App version: 1.2.3 (61)"))
        XCTAssertTrue(request.message.contains("Device: iPhone15,2"))
        XCTAssertTrue(request.message.contains("chat.stream http 500"))
    }

    func testTheSentBodyHoldsNothingTypedElsewhereInTheApp() async {
        let api = FakeSupportAPI()
        api.churchResult = .failure(URLError(.timedOut))
        let log = SupportTestSupport.makeLog()
        let church = ChurchFinderViewModel(api: api, diagnostics: log)
        church.location = "Secretville"
        await church.search()
        let contact = ContactViewModel(api: api, diagnostics: log)
        contact.draft.message = "private worry text"
        contact.draft.email = "contact.person@example.test"
        api.contactResult = .failure(URLError(.timedOut))
        await contact.submit()

        let report = makeSendModel(api, log: log)
        await report.submit()
        let body = api.contactRequests.last?.message ?? ""
        XCTAssertFalse(body.contains("Secretville"))
        XCTAssertFalse(body.contains("private worry"))
        XCTAssertFalse(body.contains("contact.person"))
        XCTAssertTrue(body.contains("I tapped a verse"))
    }

    func testAnEmailTheServerRejectsReadsAsAnEmailProblem() async {
        let api = FakeSupportAPI()
        api.contactResult = .failure(APIError.http(status: 422, body: "{}"))
        let model = makeSendModel(api)
        await model.submit()
        XCTAssertEqual(model.state, .failed(L10n.errorContactEmailInvalid))
    }

    func testOfflineFailsWithTheOfflineTextAndCanBeRetried() async {
        let api = FakeSupportAPI()
        api.contactResult = .failure(URLError(.notConnectedToInternet))
        let model = makeSendModel(api)
        await model.submit()
        XCTAssertEqual(model.state, .failed(L10n.errorOffline))
        XCTAssertTrue(model.canSubmit)
        api.contactResult = .success(())
        await model.submit()
        XCTAssertEqual(model.state, .success)
        XCTAssertEqual(api.contactRequests.count, 2)
    }

    func testASecondSendWhileOneIsRunningIsIgnored() async {
        let api = FakeSupportAPI()
        var gate: CheckedContinuation<Void, Never>?
        api.contactWait = {
            await withCheckedContinuation { continuation in
                gate = continuation
            }
        }
        let model = makeSendModel(api)
        let first = Task { await model.submit() }
        while model.state != .submitting || gate == nil {
            await Task.yield()
        }
        XCTAssertFalse(model.canSubmit)
        await model.submit()
        XCTAssertEqual(api.contactRequests.count, 1)
        gate?.resume()
        await first.value
        XCTAssertEqual(model.state, .success)
    }

    func testALongLogIsCutFromTheOldEndAndShortAnswersStayWhole() {
        let lines = (0..<400).map { "line \($0) " + String(repeating: "x", count: 40) }
        let doing = String(repeating: "d", count: 300)
        let expected = String(repeating: "e", count: 300)
        let message = DiagnosticReport.message(
            doing: doing,
            expected: expected,
            info: info,
            lines: lines,
            generatedAt: Date(timeIntervalSince1970: 1_800_000_000)
        )
        XCTAssertLessThanOrEqual(message.unicodeScalars.count, ContactRequest.maxMessageLength)
        XCTAssertTrue(message.contains(doing))
        XCTAssertTrue(message.contains(expected))
        XCTAssertTrue(message.contains("line 399 "), "the newest line is kept")
        XCTAssertFalse(message.contains("line 0 "), "the oldest line is dropped")
        XCTAssertTrue(message.contains("older log lines omitted"))
        // And it is exactly what the request keeps (the request clips at the same limit).
        let request = ContactRequest(subject: .bug, message: message, email: "a@b.co")
        XCTAssertEqual(request.message, message)
    }

    func testEachAnswerIsCappedAndTheLogShrinksToFit() {
        let lines = (0..<50).map { "line \($0) " + String(repeating: "x", count: 40) }
        let big = String(repeating: "d", count: DiagnosticReport.maxAnswerLength + 500)
        let message = DiagnosticReport.message(
            doing: big,
            expected: big,
            info: info,
            lines: lines,
            generatedAt: Date(timeIntervalSince1970: 1_800_000_000)
        )
        XCTAssertLessThanOrEqual(message.unicodeScalars.count, ContactRequest.maxMessageLength)
        XCTAssertTrue(message.contains(String(repeating: "d", count: DiagnosticReport.maxAnswerLength)))
        XCTAssertFalse(message.contains(String(repeating: "d", count: DiagnosticReport.maxAnswerLength + 1)))
        XCTAssertTrue(message.contains("line 49 "), "the newest line still fits next to two full answers")
        XCTAssertTrue(message.contains("Diagnostic log:"))
    }

    func testTheFormFieldsAreHeldToTheirLimits() {
        let model = DiagnosticReportViewModel(api: FakeSupportAPI(), info: info, log: SupportTestSupport.makeLog(), copyToClipboard: { _ in })
        model.doing = String(repeating: "a", count: 2600)
        model.expected = String(repeating: "b", count: 2001)
        model.email = String(repeating: "c", count: 300)
        model.enforceLimits()
        XCTAssertEqual(model.doing.unicodeScalars.count, DiagnosticReport.maxAnswerLength)
        XCTAssertEqual(model.expected.unicodeScalars.count, DiagnosticReport.maxAnswerLength)
        XCTAssertEqual(model.email.unicodeScalars.count, DiagnosticReport.maxEmailLength)
    }

    func testAShortLogIsSentWhole() {
        let message = DiagnosticReport.message(
            doing: "a",
            expected: "b",
            info: info,
            lines: ["one", "two"],
            generatedAt: Date(timeIntervalSince1970: 1_800_000_000)
        )
        XCTAssertTrue(message.hasSuffix("Diagnostic log:\none\ntwo"))
        XCTAssertFalse(message.contains("omitted"))
    }

    func testAnEmptyLogSaysSoInTheSentMessage() {
        let message = DiagnosticReport.message(
            doing: "a", expected: "b", info: info, lines: [], generatedAt: Date(timeIntervalSince1970: 0)
        )
        XCTAssertTrue(message.hasSuffix("(no log entries captured)"))
    }

    func testResetClearsTheForm() async {
        let api = FakeSupportAPI()
        let model = makeSendModel(api)
        await model.submit()
        model.reset()
        XCTAssertEqual(model.state, .idle)
        XCTAssertEqual(model.doing, "")
        XCTAssertEqual(model.email, "")
        XCTAssertFalse(model.touched)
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
