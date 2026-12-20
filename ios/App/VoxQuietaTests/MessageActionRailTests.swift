import XCTest
@testable import VoxQuieta

/// Listen / Copy / Share rail (BITB-455): speech state machine, when the rail shows, the text it
/// copies and shares, the voice per language and the labels in every language.
@MainActor
final class MessageActionRailTests: XCTestCase {
    @MainActor private final class FakeSpeechEngine: SpeechEngine {
        var onFinish: (@MainActor () -> Void)?
        private(set) var calls: [String] = []

        func speak(_ text: String, languageTag: String) { calls.append("speak:\(languageTag):\(text)") }
        func pause() { calls.append("pause") }
        func resume() { calls.append("resume") }
        func stop() { calls.append("stop") }
    }

    private let languages = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]

    private func makeController() -> (SpeechController, FakeSpeechEngine) {
        let engine = FakeSpeechEngine()
        return (SpeechController(engine: engine), engine)
    }

    override func tearDown() {
        LocalizedBundle.shared.select("en")
        super.tearDown()
    }

    // MARK: State machine

    func testToggleWalksIdleSpeakingPausedSpeakingIdle() {
        let (controller, engine) = makeController()
        XCTAssertEqual(controller.state(for: "a"), .idle)
        controller.toggle(messageId: "a", text: "Hello", languageCode: "en")
        XCTAssertEqual(controller.state(for: "a"), .speaking)
        controller.toggle(messageId: "a", text: "Hello", languageCode: "en")
        XCTAssertEqual(controller.state(for: "a"), .paused)
        controller.toggle(messageId: "a", text: "Hello", languageCode: "en")
        XCTAssertEqual(controller.state(for: "a"), .speaking)
        engine.onFinish?()
        XCTAssertEqual(controller.state(for: "a"), .idle)
        XCTAssertNil(controller.activeMessageId)
        XCTAssertEqual(engine.calls, ["speak:en-US:Hello", "pause", "resume"])
    }

    func testStartingAnotherMessageStopsTheFirst() {
        let (controller, engine) = makeController()
        controller.toggle(messageId: "a", text: "One", languageCode: "en")
        controller.toggle(messageId: "b", text: "Two", languageCode: "en")
        XCTAssertEqual(controller.state(for: "a"), .idle)
        XCTAssertEqual(controller.state(for: "b"), .speaking)
        XCTAssertEqual(engine.calls, ["speak:en-US:One", "stop", "speak:en-US:Two"])
    }

    func testStopGoesIdleAndStopsTheEngine() {
        let (controller, engine) = makeController()
        controller.toggle(messageId: "a", text: "One", languageCode: "en")
        controller.stop()
        XCTAssertEqual(controller.state(for: "a"), .idle)
        XCTAssertEqual(engine.calls.last, "stop")
        controller.stop()
        XCTAssertEqual(engine.calls.filter { $0 == "stop" }.count, 1)
    }

    func testReconcileStopsWhenTheActiveAnswerLeftTheThread() {
        let (controller, engine) = makeController()
        controller.toggle(messageId: "a", text: "One", languageCode: "en")
        controller.reconcile(presentMessageIds: ["a", "b"])
        XCTAssertEqual(controller.state(for: "a"), .speaking)
        controller.reconcile(presentMessageIds: [])
        XCTAssertEqual(controller.state, .idle)
        XCTAssertEqual(engine.calls.last, "stop")
    }

    func testLeavingTheForegroundPausesOnlyARunningAnswer() {
        let (controller, engine) = makeController()
        controller.pauseIfSpeaking()
        XCTAssertTrue(engine.calls.isEmpty)
        controller.toggle(messageId: "a", text: "Hello", languageCode: "en")
        controller.pauseIfSpeaking()
        XCTAssertEqual(controller.state(for: "a"), .paused)
        controller.pauseIfSpeaking()
        XCTAssertEqual(engine.calls, ["speak:en-US:Hello", "pause"])
    }

    func testBlankTextDoesNotSpeak() {
        let (controller, engine) = makeController()
        controller.toggle(messageId: "a", text: "  \n ", languageCode: "en")
        XCTAssertEqual(controller.state, .idle)
        XCTAssertTrue(engine.calls.isEmpty)
    }

    // MARK: When the rail shows

    private func message(
        role: ChatMessage.Role = .assistant,
        content: String = "Peace be with you.",
        streaming: Bool = false,
        kind: ChatMessage.Kind = .normal
    ) -> ChatMessage {
        return ChatMessage(id: "m", role: role, content: content, isStreaming: streaming, kind: kind)
    }

    func testRailShowsOnFinishedAssistantAnswersOnly() {
        XCTAssertTrue(MessageActions.showsRail(for: message()))
        XCTAssertFalse(MessageActions.showsRail(for: message(streaming: true)))
        XCTAssertFalse(MessageActions.showsRail(for: message(role: .user)))
        XCTAssertFalse(MessageActions.showsRail(for: message(kind: .error)))
        XCTAssertFalse(MessageActions.showsRail(for: message(kind: .notice)))
        XCTAssertFalse(MessageActions.showsRail(for: message(content: "  ")))
        XCTAssertFalse(MessageActions.showsRail(for: message(content: "<!-- VERSES: John 3:16 -->")))
    }

    // MARK: Copy and share text

    func testCopyAndShareTextHaveNoMarkersOrTrailer() {
        let reply = message(content: "Read **John 3:16** now\n<!-- VERSES: John 3:16 -->")
        let answer = MessageActions.plainText(of: reply)
        XCTAssertEqual(answer, "Read John 3:16 now")
        let share = MessageActions.shareText(prefix: "Prefix:", question: "Why?", answer: answer)
        XCTAssertFalse(share.contains("**"))
        XCTAssertFalse(share.contains("VERSES"))
    }

    func testShareTextShapeWithAndWithoutAQuestion() {
        XCTAssertEqual(
            MessageActions.shareText(prefix: "P:", question: "Why?", answer: "Because."),
            "P:\n\nQ: Why?\n\nBecause."
        )
        XCTAssertEqual(MessageActions.shareText(prefix: "P:", question: "  ", answer: "Because."), "P:\n\nBecause.")
    }

    func testQuestionIsThePrecedingUserMessage() {
        let user = ChatMessage(id: "u", role: .user, content: "How do I pray?")
        let reply = message()
        XCTAssertEqual(MessageActions.question(before: 1, in: [user, reply]), "How do I pray?")
        XCTAssertEqual(MessageActions.question(before: 0, in: [reply]), "")
        XCTAssertEqual(MessageActions.question(before: 1, in: [reply, reply]), "")
    }

    // MARK: Voices and labels in every language

    func testVoiceTagMapsEveryLanguageAndFallsBack() {
        let expected = [
            "en": "en-US", "it": "it-IT", "de": "de-DE", "es": "es-ES", "fr": "fr-FR", "pt": "pt-BR",
            "ar": "ar-SA", "ru": "ru-RU", "zh": "zh-CN", "hi": "hi-IN", "ko": "ko-KR",
        ]
        for code in languages {
            XCTAssertEqual(SpeechVoices.languageTag(forCode: code), expected[code], code)
        }
        XCTAssertEqual(SpeechVoices.languageTag(forCode: "xx"), "en-US")
    }

    func testControllerPassesTheLanguageVoiceToTheEngine() {
        for code in languages {
            let (controller, engine) = makeController()
            controller.toggle(messageId: "a", text: "Hi", languageCode: code)
            XCTAssertEqual(engine.calls, ["speak:\(SpeechVoices.languageTag(forCode: code)):Hi"], code)
        }
    }

    func testRailLabelsResolveNonEmptyInEveryLanguage() {
        for code in languages {
            LocalizedBundle.shared.select(code)
            for state in [SpeechState.idle, .speaking, .paused] {
                XCTAssertFalse(MessageRailLabels.listenLabel(for: state).isEmpty, "\(code) label")
                XCTAssertFalse(MessageRailLabels.listenStateText(for: state).isEmpty, "\(code) state")
            }
            XCTAssertFalse(L10n.messageCopy.isEmpty, code)
            XCTAssertFalse(L10n.messageShare.isEmpty, code)
            XCTAssertFalse(L10n.messageCopied.isEmpty, code)
            XCTAssertFalse(L10n.messageSharePrefix.isEmpty, code)
        }
        LocalizedBundle.shared.select("en")
        XCTAssertEqual(MessageRailLabels.listenLabel(for: .speaking), "Pause reading")
    }
}
