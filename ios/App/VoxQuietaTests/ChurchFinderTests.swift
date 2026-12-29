import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// Church finder (BITB-439): when the prompt shows, the request and response shapes, the sheet's
/// view model and the client. The wire keys are also checked against the OpenAPI contract by
/// `scripts/test_ios_parity_contract.py`.
@MainActor
final class ChurchFinderTests: XCTestCase {
    private let base = TestSupport.makeURL(host: "api-host", path: "/")

    override func tearDown() {
        LocalizedBundle.shared.select("en")
        super.tearDown()
    }

    // MARK: Banner and inline card rule (once per chat, BITB-553)

    func testTheBannerShowsAtExactlyTheThirdExchange() {
        var prompt = ChurchPrompt()
        prompt.recordInteraction(count: 1)
        prompt.recordInteraction(count: 2)
        XCTAssertFalse(prompt.showsBanner)
        prompt.recordInteraction(count: 3)
        XCTAssertTrue(prompt.showsBanner)
        XCTAssertFalse(prompt.showsInlineCard)
    }

    func testADismissedBannerDoesNotComeBack() {
        var prompt = ChurchPrompt()
        prompt.recordInteraction(count: 3)
        prompt.dismiss()
        XCTAssertFalse(prompt.showsBanner)
        XCTAssertFalse(prompt.showsInlineCard)
        prompt.recordInteraction(count: 4)
        XCTAssertFalse(prompt.showsBanner)
        XCTAssertFalse(prompt.showsInlineCard)
    }

    func testAnUntouchedBannerGoesAwayAtTheNextExchangeAndNothingComesBack() {
        var prompt = ChurchPrompt()
        prompt.recordInteraction(count: 3)
        XCTAssertTrue(prompt.showsBanner)
        for count in 4...10 {
            prompt.recordInteraction(count: count)
            XCTAssertFalse(prompt.showsBanner, "answer \(count)")
            XCTAssertFalse(prompt.showsInlineCard, "answer \(count)")
        }
    }

    func testAClosedBannerStaysClosedForTheRestOfTheChat() {
        var prompt = ChurchPrompt()
        prompt.recordInteraction(count: 3)
        prompt.dismiss()
        for count in 4...10 {
            prompt.recordInteraction(count: count)
            XCTAssertFalse(prompt.showsBanner, "answer \(count)")
            XCTAssertFalse(prompt.showsInlineCard, "answer \(count)")
        }
    }

    func testTheInlineCardStaysUntilDismissedAndThenNothingComesBack() {
        var prompt = ChurchPrompt()
        prompt.recordInteraction(count: 3)
        prompt.open()
        for count in 4...10 {
            prompt.recordInteraction(count: count)
            XCTAssertTrue(prompt.showsInlineCard, "answer \(count)")
            XCTAssertFalse(prompt.showsBanner, "answer \(count)")
        }
        prompt.dismiss()
        prompt.recordInteraction(count: 10)
        XCTAssertFalse(prompt.showsBanner)
        XCTAssertFalse(prompt.showsInlineCard)
    }

    func testARestartedCountDoesNotOfferItAgain() {
        var prompt = ChurchPrompt()
        prompt.recordInteraction(count: 3)
        // "Continue" or an expired session: the count starts at 1 again.
        for count in 1...10 {
            prompt.recordInteraction(count: count)
            XCTAssertFalse(prompt.showsBanner, "answer \(count)")
            XCTAssertFalse(prompt.showsInlineCard, "answer \(count)")
        }
    }

    func testANewChatOffersItAgain() {
        var prompt = ChurchPrompt()
        prompt.recordInteraction(count: 3)
        prompt.dismiss()
        prompt.reset()
        prompt.recordInteraction(count: 3)
        XCTAssertTrue(prompt.showsBanner)
    }

    func testAnEndedOfferShowsNothing() {
        var prompt = ChurchPrompt()
        prompt.endOffer()
        prompt.recordInteraction(count: 3)
        XCTAssertFalse(prompt.showsBanner)
        XCTAssertFalse(prompt.showsInlineCard)
    }

    func testFindAChurchHidesTheBannerAndShowsTheInlineCard() {
        var prompt = ChurchPrompt()
        prompt.recordInteraction(count: 3)
        prompt.open()
        XCTAssertFalse(prompt.showsBanner)
        XCTAssertTrue(prompt.showsInlineCard)
    }

    func testTheSettingsEntryUsesTheSameOpenPathAsTheBanner() async throws {
        let model = ChatViewModel(
            api: FakeChatAPI(),
            store: try TestSupport.makeStore(),
            preferences: TestSupport.makePreferences(max: 10),
            finalizeRetryDelay: 0
        )
        // Before any exchange: the Settings row opens the finder and the inline card shows.
        model.openChurchFinder()
        XCTAssertTrue(model.churchPrompt.showsInlineCard)
        XCTAssertFalse(model.churchPrompt.showsBanner)
        model.dismissChurchFinder()
        XCTAssertFalse(model.churchPrompt.showsInlineCard)
        XCTAssertTrue(model.churchPrompt.hasOffered)
    }

    func testANewChatClearsThePrompt() {
        var prompt = ChurchPrompt()
        prompt.recordInteraction(count: 3)
        prompt.open()
        prompt.reset()
        XCTAssertEqual(prompt, ChurchPrompt())
    }

    func testTheChatShowsTheBannerAfterThreeFinishedExchanges() async throws {
        let api = FakeChatAPI(scripts: [.lines(TestSupport.johnLines), .lines(TestSupport.johnLines), .lines(TestSupport.johnLines)])
        let model = ChatViewModel(
            api: api,
            store: try TestSupport.makeStore(),
            preferences: TestSupport.makePreferences(max: 10),
            finalizeRetryDelay: 0
        )
        for _ in 1...2 {
            await model.perform("Hello")
        }
        XCTAssertFalse(model.churchPrompt.showsBanner)
        await model.perform("Hello")
        XCTAssertTrue(model.churchPrompt.showsBanner)
        model.dismissChurchFinder()
        XCTAssertFalse(model.churchPrompt.showsBanner)
        model.startNewChat()
        XCTAssertEqual(model.churchPrompt, ChurchPrompt())
    }

    func testContinueAtTheLimitDoesNotOfferItAgain() async throws {
        let api = FakeChatAPI(scripts: Array(repeating: .lines(TestSupport.johnLines), count: 6))
        let model = ChatViewModel(
            api: api,
            store: try TestSupport.makeStore(),
            preferences: TestSupport.makePreferences(max: 3),
            finalizeRetryDelay: 0
        )
        for _ in 1...3 {
            await model.perform("Hello")
        }
        XCTAssertTrue(model.churchPrompt.showsBanner)
        XCTAssertTrue(model.isSessionLimitReached)

        model.continueSession()
        for _ in 1...3 {
            await model.perform("Hello")
            XCTAssertFalse(model.churchPrompt.showsBanner)
            XCTAssertFalse(model.churchPrompt.showsInlineCard)
        }
        XCTAssertEqual(api.requests.count, 6)
    }

    func testASavedChatOpenedFromHistoryIsNotOfferedTheFinder() async throws {
        let api = FakeChatAPI(scripts: Array(repeating: .lines(TestSupport.johnLines), count: 4))
        let model = ChatViewModel(
            api: api,
            store: try TestSupport.makeStore(),
            preferences: TestSupport.makePreferences(max: 10),
            finalizeRetryDelay: 0
        )
        await model.perform("Hello")
        let saved = try XCTUnwrap(model.currentConversationId)
        model.startNewChat()
        model.loadConversation(id: saved)
        for _ in 1...3 {
            await model.perform("Hello")
        }
        XCTAssertEqual(api.requests.count, 4)
        XCTAssertFalse(model.churchPrompt.showsBanner)
        XCTAssertFalse(model.churchPrompt.showsInlineCard)
    }

    // MARK: Request and response

    func testTheRequestIsAJSONPostWithOnlyTheLocation() throws {
        let request = try APIEndpoint.churchSearch(ChurchSearchRequest(location: "  Rome  "))
            .urlRequest(baseURL: base, userAgent: "UA", acceptLanguage: "en")
        XCTAssertEqual(request.httpMethod, "POST")
        XCTAssertEqual(request.url?.path, "/api/v1/church/search")
        XCTAssertEqual(request.value(forHTTPHeaderField: "Content-Type"), "application/json")
        let body = try XCTUnwrap(request.httpBody)
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: body) as? [String: Any])
        XCTAssertEqual(Set(json.keys), ["location"])
        XCTAssertEqual(json["location"] as? String, "Rome")
    }

    func testALongLocationIsCutToTheServerLimitOnUnicodeScalars() {
        XCTAssertEqual(ChurchSearchRequest.maxLocationLength, 200)
        let long = ChurchSearchRequest(location: String(repeating: "\u{1F1EE}\u{1F1F9}", count: 300))
        XCTAssertEqual(long.location.unicodeScalars.count, 200)
    }

    func testAResponseDecodesAndBlankFieldsReadAsAbsent() throws {
        let json = #"{"churches":[{"name":"St. Mary","address":"Via Roma 1","city":"Rome","state":null,"country":"Italy","website":"  ","phone":"","email":"info@example.test"}],"total":1,"location":"Rome"}"#
        let response = try JSONDecoder().decode(ChurchSearchResponse.self, from: Data(json.utf8))
        XCTAssertEqual(response.total, 1)
        XCTAssertEqual(response.location, "Rome")
        let church = try XCTUnwrap(response.churches.first)
        XCTAssertEqual(church.name, "St. Mary")
        XCTAssertEqual(church.address, "Via Roma 1")
        XCTAssertNil(church.state)
        XCTAssertNil(church.website)
        XCTAssertNil(church.phone)
        XCTAssertEqual(church.email, "info@example.test")
        XCTAssertEqual(church.locationLine, "Rome, Italy")
    }

    func testAChurchWithoutANameIsDroppedAndTheRestSurvive() throws {
        let json = #"{"churches":[{"city":"Rome"},{"name":"  "},{"name":"Good one"},"junk"],"total":4,"location":"Rome"}"#
        let response = try JSONDecoder().decode(ChurchSearchResponse.self, from: Data(json.utf8))
        XCTAssertEqual(response.churches.map { $0.name }, ["Good one"])
    }

    func testAMissingChurchListReadsAsNoResults() throws {
        let response = try JSONDecoder().decode(ChurchSearchResponse.self, from: Data(#"{"total":0}"#.utf8))
        XCTAssertTrue(response.churches.isEmpty)
    }

    func testLocationLineJoinsOnlyTheParts() {
        XCTAssertEqual(Church(name: "A", city: "Rome").locationLine, "Rome")
        XCTAssertEqual(Church(name: "A", city: "Munich", state: "Bavaria", country: "Germany").locationLine, "Munich, Bavaria, Germany")
        XCTAssertEqual(Church(name: "A").locationLine, "")
    }

    // MARK: Links

    func testOnlyWebAddressesOpenFromAResult() {
        XCTAssertEqual(ChurchLinks.websiteURL("https://example.test/a")?.absoluteString, "https://example.test/a")
        XCTAssertEqual(ChurchLinks.websiteURL("http://example.test")?.scheme, "http")
        XCTAssertEqual(ChurchLinks.websiteURL("example.test/church")?.absoluteString, "https://example.test/church")
        XCTAssertNil(ChurchLinks.websiteURL("javascript:alert(1)"))
        XCTAssertNil(ChurchLinks.websiteURL("javascript://x"))
        XCTAssertNil(ChurchLinks.websiteURL("tel://123"))
        XCTAssertNil(ChurchLinks.websiteURL("tel:123"))
        XCTAssertEqual(ChurchLinks.websiteURL("example.test:8080/x")?.absoluteString, "https://example.test:8080/x")
        XCTAssertNil(ChurchLinks.websiteURL("two words"))
        XCTAssertNil(ChurchLinks.websiteURL("  "))
        XCTAssertNil(ChurchLinks.websiteURL(nil))
    }

    func testTheEmailButtonNeedsAnAddressThatLooksValid() {
        XCTAssertEqual(ChurchLinks.emailURL("info@example.test")?.scheme, "mailto")
        XCTAssertTrue(ChurchLinks.emailURL("info@example.test")?.absoluteString.contains("info@example.test") ?? false)
        XCTAssertNil(ChurchLinks.emailURL("not an address"))
        XCTAssertNil(ChurchLinks.emailURL(nil))
    }

    // MARK: View model

    private func church(_ name: String) -> Church {
        return Church(name: name, address: nil, city: "Rome", state: nil, country: "Italy", website: nil, phone: nil, email: nil)
    }

    func testABlankLocationNeverCallsTheServerAndShowsTheRequiredLine() async {
        let api = FakeSupportAPI()
        let model = ChurchFinderViewModel(api: api, diagnostics: SupportTestSupport.makeLog())
        XCTAssertFalse(model.canSearch)
        XCTAssertFalse(model.showsLocationError)
        model.location = "   "
        await model.search()
        XCTAssertTrue(api.churchRequests.isEmpty)
        XCTAssertTrue(model.showsLocationError)
        XCTAssertEqual(model.state, .idle)
    }

    func testASuccessfulSearchSendsTheTrimmedLocationAndListsTheChurches() async {
        let api = FakeSupportAPI()
        api.churchResult = .success(ChurchSearchResponse(churches: [church("One"), church("Two")], total: 2, location: "Rome"))
        let model = ChurchFinderViewModel(api: api, diagnostics: SupportTestSupport.makeLog())
        model.location = "  Rome "
        XCTAssertTrue(model.canSearch)
        await model.search()
        XCTAssertEqual(api.churchRequests.map { $0.location }, ["Rome"])
        XCTAssertEqual(model.state, .loaded([church("One"), church("Two")]))
    }

    func testNoResultsIsALoadedEmptyList() async {
        let api = FakeSupportAPI()
        let model = ChurchFinderViewModel(api: api, diagnostics: SupportTestSupport.makeLog())
        model.location = "Nowhere"
        await model.search()
        XCTAssertEqual(model.state, .loaded([]))
    }

    func testAFailureShowsTheReadableMessageAndRetryWorks() async {
        let api = FakeSupportAPI()
        api.churchResult = .failure(URLError(.notConnectedToInternet))
        let model = ChurchFinderViewModel(api: api, diagnostics: SupportTestSupport.makeLog())
        model.location = "Rome"
        await model.search()
        XCTAssertEqual(model.state, .failed(L10n.errorOffline))
        api.churchResult = .success(ChurchSearchResponse(churches: [church("One")]))
        await model.search()
        XCTAssertEqual(model.state, .loaded([church("One")]))
        XCTAssertEqual(api.churchRequests.count, 2)
    }

    func testServerAndVerificationErrorsUseTheChatWording() async {
        let api = FakeSupportAPI()
        let model = ChurchFinderViewModel(api: api, diagnostics: SupportTestSupport.makeLog())
        model.location = "Rome"
        api.churchResult = .failure(APIError.http(status: 500, body: ""))
        await model.search()
        XCTAssertEqual(model.state, .failed(L10n.errorServer))
        api.churchResult = .failure(APIError.http(status: 403, body: ""))
        await model.search()
        XCTAssertEqual(model.state, .failed(L10n.errorVerification))
        api.churchResult = .failure(APIError.http(status: 429, body: "session_lifetime_limit"))
        await model.search()
        XCTAssertEqual(model.state, .failed(L10n.errorServer))
    }

    func testASecondSearchWhileOneIsRunningIsIgnored() async {
        let api = FakeSupportAPI()
        var gate: CheckedContinuation<Void, Never>?
        api.churchWait = {
            await withCheckedContinuation { continuation in
                gate = continuation
            }
        }
        let model = ChurchFinderViewModel(api: api, diagnostics: SupportTestSupport.makeLog())
        model.location = "Rome"
        let first = Task { await model.search() }
        while model.state != .loading || gate == nil {
            await Task.yield()
        }
        XCTAssertFalse(model.canSearch)
        await model.search()
        XCTAssertEqual(api.churchRequests.count, 1)
        gate?.resume()
        await first.value
        XCTAssertEqual(model.state, .loaded([]))
    }

    func testResetReturnsToTheEmptyState() async {
        let api = FakeSupportAPI()
        let model = ChurchFinderViewModel(api: api, diagnostics: SupportTestSupport.makeLog())
        model.location = "Rome"
        await model.search()
        model.reset()
        XCTAssertEqual(model.state, .idle)
        XCTAssertFalse(model.showsLocationError)
    }

    func testTheTypedLocationNeverReachesTheDiagnosticLog() async {
        let api = FakeSupportAPI()
        api.churchResult = .failure(URLError(.timedOut))
        let log = SupportTestSupport.makeLog()
        let model = ChurchFinderViewModel(api: api, diagnostics: log)
        model.location = "Secretville"
        await model.search()
        XCTAssertFalse(log.lines.isEmpty)
        XCTAssertFalse(log.lines.joined(separator: "\n").contains("Secretville"))
    }

    // MARK: Client

    private func makeClient(_ transport: ScriptedTransport, _ provider: ScriptedTokenProvider, log: DiagnosticLog = SupportTestSupport.makeLog()) -> APIClient {
        return APIClient(
            baseURL: base,
            transport: transport,
            coordinator: TurnstileCoordinator(provider: provider, waitSeconds: 0.01, retryWaitSeconds: 0.01),
            userAgent: "VoxQuieta-iOS/test",
            acceptLanguage: "en",
            diagnostics: log
        )
    }

    func testTheSearchCarriesATurnstileTokenAndDecodesTheAnswer() async throws {
        let transport = ScriptedTransport()
        transport.sendResponses = [HTTPResult(statusCode: 200, data: Data(#"{"churches":[{"name":"St. Mary","city":"Rome"}],"total":1,"location":"Rome"}"#.utf8))]
        let client = makeClient(transport, ScriptedTokenProvider(tokens: ["tok-1"]))

        let response = try await client.searchChurches(ChurchSearchRequest(location: "Rome"))

        XCTAssertEqual(response.churches.map { $0.name }, ["St. Mary"])
        XCTAssertEqual(transport.requests.count, 1)
        XCTAssertEqual(transport.requests[0].value(forHTTPHeaderField: TurnstileCoordinator.headerName), "tok-1")
    }

    func testAServerErrorThrowsAndOnlyTheStatusIsLogged() async throws {
        let transport = ScriptedTransport()
        transport.sendResponses = [HTTPResult(statusCode: 500, data: Data("secret body text".utf8))]
        let log = SupportTestSupport.makeLog()
        let client = makeClient(transport, ScriptedTokenProvider(tokens: ["tok-1"]), log: log)
        do {
            _ = try await client.searchChurches(ChurchSearchRequest(location: "Secretville"))
            XCTFail("expected an error")
        } catch let error as APIError {
            XCTAssertEqual(error, APIError.http(status: 500, body: "secret body text"))
        }
        let text = log.lines.joined(separator: "\n")
        XCTAssertTrue(text.contains("church.search http 500"))
        XCTAssertFalse(text.contains("Secretville"))
        XCTAssertFalse(text.contains("secret body text"))
        XCTAssertFalse(text.contains("tok-1"))
    }

    func testTheUnconfiguredClientFailsTheSearch() async {
        do {
            _ = try await UnconfiguredAPI().searchChurches(ChurchSearchRequest(location: "Rome"))
            XCTFail("expected an error")
        } catch {
            XCTAssertEqual(error as? APIError, APIError.notConfigured)
        }
    }

    func testTheHandoffOpensTheFinderOnlyAfterTheMenuDismissed() {
        var handoff = ChurchFinderHandoff()
        XCTAssertFalse(handoff.menuDidDismiss(), "nothing was requested")
        handoff.request()
        XCTAssertTrue(handoff.isPending)
        XCTAssertTrue(handoff.menuDidDismiss())
        XCTAssertFalse(handoff.isPending)
        XCTAssertFalse(handoff.menuDidDismiss(), "it opens once")
    }

    func testTheFinderIsNotPresentedWhileTheMenuIsShowing() {
        XCTAssertFalse(ChurchFinderHandoff.canPresentNow(menuIsShowing: true))
        XCTAssertTrue(ChurchFinderHandoff.canPresentNow(menuIsShowing: false))
    }
}
