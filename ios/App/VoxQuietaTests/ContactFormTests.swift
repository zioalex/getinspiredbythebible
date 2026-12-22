import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// Contact form (BITB-439): validation (Android rules), the request body, the view model and the
/// client. The wire keys are also checked against the OpenAPI contract by
/// `scripts/test_ios_parity_contract.py`.
@MainActor
final class ContactFormTests: XCTestCase {
    private let base = TestSupport.makeURL(host: "api-host", path: "/")

    override func tearDown() {
        LocalizedBundle.shared.select("en")
        super.tearDown()
    }

    // MARK: Email check (Android EmailValidator)

    func testEmailValidationMatchesAndroid() {
        for good in ["a@b.co", "  first.last@example.test  ", "x@y.z.w", "a@b..c", "你好@例子.测试", "a+tag@mail.example.test"] {
            XCTAssertTrue(EmailValidator.isValid(good), good)
        }
        for bad in ["", "   ", "a", "a@b", "a@", "@b.co", "a@@b.co", "a@b@c.co", "a b@c.co", "a@b .co", "a@.co", "a@co.", "a@.", "a@b.", "a@ b.co"] {
            XCTAssertFalse(EmailValidator.isValid(bad), bad)
        }
    }

    // MARK: Draft validation

    private func draft(
        subject: ContactSubject = .feedback,
        message: String = "Hello",
        steps: String = "",
        expected: String = "",
        email: String = "me@example.test"
    ) -> ContactDraft {
        var value = ContactDraft()
        value.subject = subject
        value.message = message
        value.steps = steps
        value.expected = expected
        value.email = email
        return value
    }

    func testAMessageAndAValidEmailMakeTheFormValid() {
        XCTAssertTrue(draft().isValid)
        XCTAssertNil(draft().emailProblem)
    }

    func testTheEmailIsAlwaysRequiredAndMustBeValid() {
        XCTAssertEqual(draft(email: "").emailProblem, .required)
        XCTAssertEqual(draft(email: "  ").emailProblem, .required)
        XCTAssertEqual(draft(email: "nope").emailProblem, .invalid)
        XCTAssertFalse(draft(email: "nope").isValid)
        XCTAssertFalse(draft(subject: .bug, steps: "a", expected: "b", email: "").isValid)
    }

    func testANonBugSubjectNeedsAMessageAndIgnoresTheBugFields() {
        XCTAssertFalse(draft(message: "   ").isValid)
        XCTAssertTrue(draft(message: "x", steps: "", expected: "").isValid)
        for subject in [ContactSubject.spiritual, .feedback, .feature, .other] {
            XCTAssertTrue(draft(subject: subject, message: " ").messageMissing, subject.rawValue)
            XCTAssertFalse(draft(subject: subject, message: " ").stepsMissing, subject.rawValue)
        }
    }

    func testABugReportNeedsBothAnswersAndIgnoresTheMessage() {
        XCTAssertFalse(draft(subject: .bug, message: "ignored", steps: "", expected: "").isValid)
        XCTAssertFalse(draft(subject: .bug, steps: "1. tap", expected: " ").isValid)
        XCTAssertFalse(draft(subject: .bug, steps: " ", expected: "froze").isValid)
        XCTAssertTrue(draft(subject: .bug, message: "", steps: "1. tap", expected: "froze").isValid)
        XCTAssertFalse(draft(subject: .bug, message: "", steps: "1. tap", expected: "froze").messageMissing)
    }

    func testABugBodyJoinsTheTwoAnswersUnderTheirLabelsLikeAndroid() {
        let value = draft(subject: .bug, steps: "  1. tap  ", expected: " it froze ")
        XCTAssertEqual(
            value.messageBody(stepsLabel: "Steps", expectedLabel: "Expected"),
            "Steps:\n1. tap\n\nExpected:\nit froze"
        )
        XCTAssertEqual(draft(message: "plain").messageBody(stepsLabel: "S", expectedLabel: "E"), "plain")
    }

    func testTheFiveSubjectsAreAndroidsInOrderWithTheServerValues() {
        XCTAssertEqual(ContactSubject.allCases.map { $0.rawValue }, ["spiritual", "feedback", "bug", "feature", "other"])
        XCTAssertEqual(Set(ContactSubject.allCases.map { $0.title }).count, 5)
    }

    // MARK: Request

    func testTheRequestIsAJSONPostWithOnlyEmailSubjectAndMessage() throws {
        let body = ContactRequest(subject: .bug, message: "  it froze  ", email: " me@example.test ")
        let request = try APIEndpoint.contact(body).urlRequest(baseURL: base, userAgent: "UA", acceptLanguage: "en")
        XCTAssertEqual(request.httpMethod, "POST")
        XCTAssertEqual(request.url?.path, "/api/v1/feedback/contact")
        XCTAssertEqual(request.value(forHTTPHeaderField: "Content-Type"), "application/json")
        let json = try XCTUnwrap(JSONSerialization.jsonObject(with: try XCTUnwrap(request.httpBody)) as? [String: Any])
        XCTAssertEqual(Set(json.keys), ["email", "subject", "message"])
        XCTAssertEqual(json["subject"] as? String, "bug")
        XCTAssertEqual(json["message"] as? String, "it froze")
        XCTAssertEqual(json["email"] as? String, "me@example.test")
    }

    func testALongMessageIsCutToTheServerLimit() {
        XCTAssertEqual(ContactRequest.maxMessageLength, 5000)
        let body = ContactRequest(subject: .other, message: String(repeating: "x", count: 9000), email: "a@b.co")
        XCTAssertEqual(body.message.unicodeScalars.count, 5000)
    }

    // MARK: View model

    private func makeModel(_ api: FakeSupportAPI, log: DiagnosticLog = SupportTestSupport.makeLog()) -> ContactViewModel {
        return ContactViewModel(api: api, diagnostics: log)
    }

    func testAnIncompleteFormSendsNothingAndShowsTheFieldErrors() async {
        let api = FakeSupportAPI()
        let model = makeModel(api)
        XCTAssertFalse(model.showsEmailError)
        XCTAssertFalse(model.canSubmit)
        await model.submit()
        XCTAssertTrue(api.contactRequests.isEmpty)
        XCTAssertTrue(model.showsMessageError)
        XCTAssertEqual(model.emailErrorText, L10n.contactEmailRequired)
        model.draft.email = "nope"
        XCTAssertEqual(model.emailErrorText, L10n.contactEmailInvalid)
        model.draft.subject = .bug
        XCTAssertTrue(model.showsStepsError)
        XCTAssertTrue(model.showsExpectedError)
        XCTAssertFalse(model.showsMessageError)
    }

    func testAValidFormIsSentAndEndsInSuccess() async {
        let api = FakeSupportAPI()
        let model = makeModel(api)
        model.draft = draft(subject: .spiritual, message: "Question about Psalm 23", email: "me@example.test")
        XCTAssertTrue(model.canSubmit)
        await model.submit()
        XCTAssertEqual(model.state, .success)
        XCTAssertEqual(api.contactRequests.count, 1)
        XCTAssertEqual(api.contactRequests[0].subject, "spiritual")
        XCTAssertEqual(api.contactRequests[0].message, "Question about Psalm 23")
        XCTAssertEqual(api.contactRequests[0].email, "me@example.test")
    }

    func testABugReportIsSentAsOneMessageWithTheLocalizedLabels() async {
        let api = FakeSupportAPI()
        let model = makeModel(api)
        model.draft = draft(subject: .bug, message: "", steps: "tap", expected: "froze")
        await model.submit()
        XCTAssertEqual(api.contactRequests[0].subject, "bug")
        XCTAssertEqual(
            api.contactRequests[0].message,
            "\(L10n.contactBugStepsLabel):\ntap\n\n\(L10n.contactBugExpectedLabel):\nfroze"
        )
    }

    func testAnEmailTheServerRejectsReadsAsAnEmailProblemNotATooLongMessage() async {
        let api = FakeSupportAPI()
        api.contactResult = .failure(APIError.http(status: 422, body: "{}"))
        let model = makeModel(api)
        model.draft = draft()
        await model.submit()
        XCTAssertEqual(model.state, .failed(L10n.errorContactEmailInvalid))
    }

    func testOtherFailuresUseTheChatWordingAndTheFormCanBeSentAgain() async {
        let api = FakeSupportAPI()
        api.contactResult = .failure(URLError(.notConnectedToInternet))
        let model = makeModel(api)
        model.draft = draft()
        await model.submit()
        XCTAssertEqual(model.state, .failed(L10n.errorOffline))
        XCTAssertTrue(model.canSubmit)
        api.contactResult = .failure(APIError.http(status: 500, body: ""))
        await model.submit()
        XCTAssertEqual(model.state, .failed(L10n.errorServer))
        api.contactResult = .success(())
        await model.submit()
        XCTAssertEqual(model.state, .success)
        XCTAssertEqual(api.contactRequests.count, 3)
    }

    func testASecondSendWhileOneIsRunningIsIgnored() async {
        let api = FakeSupportAPI()
        var gate: CheckedContinuation<Void, Never>?
        api.contactWait = {
            await withCheckedContinuation { continuation in
                gate = continuation
            }
        }
        let model = makeModel(api)
        model.draft = draft()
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

    func testResetClearsTheFormAndTheState() async {
        let api = FakeSupportAPI()
        let model = makeModel(api)
        model.draft = draft()
        await model.submit()
        model.reset()
        XCTAssertEqual(model.state, .idle)
        XCTAssertEqual(model.draft, ContactDraft())
        XCTAssertFalse(model.showsEmailError)
    }

    func testNothingTheUserTypedReachesTheDiagnosticLog() async {
        let api = FakeSupportAPI()
        api.contactResult = .failure(URLError(.timedOut))
        let log = SupportTestSupport.makeLog()
        let model = makeModel(api, log: log)
        model.draft = draft(message: "my private worry", email: "private.person@example.test")
        await model.submit()
        let text = log.lines.joined(separator: "\n")
        XCTAssertTrue(text.contains("contact"))
        XCTAssertFalse(text.contains("private"))
        XCTAssertFalse(text.contains("example.test"))
    }

    // MARK: Client

    func testTheContactPostCarriesATokenAndAcceptsAnyBody() async throws {
        let transport = ScriptedTransport()
        transport.sendResponses = [HTTPResult(statusCode: 200, data: Data(#"{"id":7,"subject":"feedback","created_at":"2026-01-01T00:00:00Z"}"#.utf8))]
        let client = APIClient(
            baseURL: base,
            transport: transport,
            coordinator: TurnstileCoordinator(provider: ScriptedTokenProvider(tokens: ["tok-1"]), waitSeconds: 0.01, retryWaitSeconds: 0.01),
            userAgent: "VoxQuieta-iOS/test",
            acceptLanguage: "en",
            diagnostics: SupportTestSupport.makeLog()
        )
        try await client.submitContact(ContactRequest(subject: .feedback, message: "hi", email: "a@b.co"))
        XCTAssertEqual(transport.requests.count, 1)
        XCTAssertEqual(transport.requests[0].value(forHTTPHeaderField: TurnstileCoordinator.headerName), "tok-1")
    }

    func testARejectedContactThrowsTheStatus() async throws {
        let transport = ScriptedTransport()
        transport.sendResponses = [HTTPResult(statusCode: 422, data: Data("bad".utf8))]
        let client = APIClient(
            baseURL: base,
            transport: transport,
            coordinator: TurnstileCoordinator(provider: ScriptedTokenProvider(tokens: ["tok-1"]), waitSeconds: 0.01, retryWaitSeconds: 0.01),
            userAgent: "VoxQuieta-iOS/test",
            acceptLanguage: "en",
            diagnostics: SupportTestSupport.makeLog()
        )
        do {
            try await client.submitContact(ContactRequest(subject: .feedback, message: "hi", email: "a@b.co"))
            XCTFail("expected an error")
        } catch let error as APIError {
            XCTAssertEqual(error, APIError.http(status: 422, body: "bad"))
        }
    }

    func testTheUnconfiguredClientFailsTheContact() async {
        do {
            try await UnconfiguredAPI().submitContact(ContactRequest(subject: .other, message: "x", email: "a@b.co"))
            XCTFail("expected an error")
        } catch {
            XCTAssertEqual(error as? APIError, APIError.notConfigured)
        }
    }
}
