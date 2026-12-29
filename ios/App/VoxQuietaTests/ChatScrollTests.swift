import SwiftUI
import UIKit
import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// The chat list's window, follow rule, publish throttle and scroll position (BITB-558).
@MainActor
final class ChatScrollTests: XCTestCase {
    private func ids(_ count: Int) -> [String] {
        return (0..<count).map { "m\($0)" }
    }

    // MARK: Window

    func testTheWindowStartsWithTheNewestPage() {
        let window = MessageWindow()
        XCTAssertEqual(window.start(in: ids(0)), 0)
        XCTAssertEqual(window.start(in: ids(4)), 0)
        XCTAssertEqual(window.start(in: ids(30)), 20)
    }

    func testAppendedMessagesDoNotPushOutOlderOnes() {
        var window = MessageWindow()
        window.pin(ids(30))
        XCTAssertEqual(window.start(in: ids(34)), 20)
    }

    func testEarlierMessagesArriveAPageAtATime() {
        var window = MessageWindow()
        window.pin(ids(25))
        XCTAssertTrue(window.loadEarlier(ids(25)))
        XCTAssertEqual(window.start(in: ids(25)), 5)
        XCTAssertTrue(window.loadEarlier(ids(25)))
        XCTAssertEqual(window.start(in: ids(25)), 0)
        XCTAssertFalse(window.loadEarlier(ids(25)))
    }

    func testAnotherConversationResetsTheWindow() {
        var window = MessageWindow()
        window.pin(ids(30))
        XCTAssertTrue(window.loadEarlier(ids(30)))
        let other = (0..<40).map { "o\($0)" }
        XCTAssertEqual(window.start(in: other), 30)
        window.pin([])
        XCTAssertNil(window.firstId)
    }

    // MARK: Follow rule

    func testTheListFollowsAReplyUntilItsTopReachesTheTop() {
        var rule = ReplyFollowRule()
        XCTAssertTrue(rule.shouldMove(replyTop: nil))
        XCTAssertTrue(rule.shouldMove(replyTop: 300))
        XCTAssertFalse(rule.shouldMove(replyTop: 0))
        // Later chunks, completion and follow-ups, wherever the reply is by then.
        XCTAssertFalse(rule.shouldMove(replyTop: 300))
        XCTAssertFalse(rule.shouldMove(replyTop: nil))
        rule.restart()
        XCTAssertTrue(rule.shouldMove(replyTop: 300))
    }

    func testADragStopsTheListUntilTheNextSendOrChat() {
        var rule = ReplyFollowRule()
        rule.userDragged()
        XCTAssertFalse(rule.shouldMove(replyTop: 300))
        XCTAssertFalse(rule.shouldMove(replyTop: nil))
        rule.restart()
        XCTAssertTrue(rule.shouldMove(replyTop: nil))
    }

    // MARK: Throttle

    func testTheThrottleAllowsOnePublishPerInterval() {
        let start = Date(timeIntervalSince1970: 1_000)
        var throttle = PublishThrottle(interval: 0.1)
        XCTAssertEqual(throttle.offer(at: start), .publishNow)
        throttle.published(at: start)
        guard case .schedule(let delay) = throttle.offer(at: start.addingTimeInterval(0.04)) else {
            return XCTFail("expected a trailing publish")
        }
        XCTAssertEqual(delay, 0.06, accuracy: 0.001)
        XCTAssertEqual(throttle.offer(at: start.addingTimeInterval(0.08)), .wait)
        XCTAssertEqual(throttle.offer(at: start.addingTimeInterval(0.2)), .publishNow)
    }

    func testAPublishWithoutTextDoesNotDelayTheFirstText() {
        let start = Date(timeIntervalSince1970: 1_000)
        var throttle = PublishThrottle(interval: 0.1)
        XCTAssertEqual(throttle.offer(at: start), .publishNow)
        throttle.published(at: nil)
        XCTAssertEqual(throttle.offer(at: start), .publishNow)
    }

    // MARK: Throttled reply text

    private struct Reply {
        let model: ChatViewModel
        let store: SwiftDataConversationStore
        let continuation: AsyncThrowingStream<StreamEvent, Error>.Continuation
    }

    private func startReply(publishInterval: TimeInterval) async throws -> Reply {
        let (stream, continuation) = AsyncThrowingStream<StreamEvent, Error>.makeStream()
        let api = FakeChatAPI(scripts: [.stream(stream)])
        let store = try TestSupport.makeStore()
        let model = ChatViewModel(
            api: api,
            store: store,
            preferences: TestSupport.makePreferences(),
            finalizeRetryDelay: 0,
            publishInterval: publishInterval
        )
        model.inputText = "Question"
        model.send()
        await waitUntil { api.requests.count == 1 }
        return Reply(model: model, store: store, continuation: continuation)
    }

    private func feed(_ line: String, to reply: Reply) {
        for event in SSEParser.parse(lines: [line]) {
            reply.continuation.yield(event)
        }
    }

    func testTheFirstTextShowsAtOnceAndAStalledStreamStillShowsTheRest() async throws {
        let reply = try await startReply(publishInterval: 0.5)
        feed(TestSupport.contentLine("One "), to: reply)
        await waitUntil { reply.model.messages.last?.content == "One " }
        feed(TestSupport.contentLine("two"), to: reply)
        await waitUntil { reply.model.messages.last?.content == "One two" }
        XCTAssertTrue(reply.model.isStreaming)
        reply.continuation.finish()
        await reply.model.currentTask?.value
    }

    func testTheFinalTextIsNotHeldBack() async throws {
        let reply = try await startReply(publishInterval: 60)
        feed(TestSupport.contentLine("One "), to: reply)
        feed(TestSupport.contentLine("two"), to: reply)
        feed(#"data: {"type":"completion","verses_cited":[],"citations":[],"follow_ups":[]}"#, to: reply)
        reply.continuation.finish()
        await reply.model.currentTask?.value
        XCTAssertEqual(reply.model.messages.last?.content, "One two")
    }

    func testAWaitingPublishDoesNotOverwriteACorrectedMessage() async throws {
        let reply = try await startReply(publishInterval: 0.05)
        feed(TestSupport.contentLine("One "), to: reply)
        feed(TestSupport.contentLine("two"), to: reply)
        feed(
            #"data: {"type":"completion","verses_cited":[],"citations":[],"follow_ups":[],"corrected_message":"Fixed"}"#,
            to: reply
        )
        await waitUntil { reply.model.messages.last?.content == "Fixed" }
        try await Task.sleep(nanoseconds: 200_000_000)
        XCTAssertEqual(reply.model.messages.last?.content, "Fixed")
        reply.continuation.finish()
        await reply.model.currentTask?.value
    }

    func testAWaitingPublishDoesNotWriteIntoANewChat() async throws {
        let reply = try await startReply(publishInterval: 0.05)
        feed(TestSupport.contentLine("One "), to: reply)
        await waitUntil { reply.model.messages.last?.content == "One " }
        let conversation = try XCTUnwrap(reply.model.currentConversationId)
        feed(TestSupport.contentLine("two"), to: reply)
        reply.model.startNewChat()
        try await Task.sleep(nanoseconds: 200_000_000)
        XCTAssertTrue(reply.model.messages.isEmpty)
        reply.continuation.finish()
        await reply.model.currentTask?.value
        // What had arrived is saved with its own conversation; "two" may not have been read yet.
        let saved = try reply.store.messages(conversationId: conversation).last?.content
        XCTAssertTrue(saved?.hasPrefix("One") == true)
    }

    // MARK: The hosted list

    /// A conversation of 30 messages with tall replies, the last one short.
    private func makeLongChat(api: FakeChatAPI) throws -> ChatShellModel {
        let store = try TestSupport.makeStore()
        try store.createConversation(id: "long", title: "Long", at: Date(timeIntervalSince1970: 0))
        let tall = String(repeating: "A line of an earlier reply.\n\n", count: 30)
        for index in 0..<30 {
            let isUser = index % 2 == 0
            let text = isUser ? "Question \(index)" : (index == 29 ? "Amen." : tall)
            try store.save(
                ChatMessage(
                    id: "m\(index)",
                    role: isUser ? .user : .assistant,
                    content: text,
                    createdAt: Date(timeIntervalSince1970: Double(index))
                ),
                conversationId: "long"
            )
        }
        let chat = ChatViewModel(api: api, store: store, preferences: TestSupport.makePreferences(max: 100))
        return ChatShellModel(
            chat: chat,
            speech: SpeechController(engine: FakeSpeechEngine()),
            conversations: ConversationsViewModel(store: store),
            makeReaderModel: { _ in fatalError("no verse is opened here") }
        )
    }

    private func show(_ shell: ChatShellModel) throws -> UIWindow {
        let list = MessageList(
            model: shell.chat,
            shell: shell,
            languageCode: "en",
            capsReadableWidth: false,
            onCitationTap: { _ in },
            onPrompt: { _ in },
            onFollowUp: { _ in },
            speech: shell.speech,
            onCopied: {},
            onFindChurch: {}
        )
        // A window with no scene is never shown, so SwiftUI would not build the list.
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        let window = UIWindow(windowScene: scene)
        window.frame = CGRect(x: 0, y: 0, width: 375, height: 667)
        window.rootViewController = UIHostingController(rootView: list)
        window.makeKeyAndVisible()
        return window
    }

    private func settle() async throws {
        try await Task.sleep(nanoseconds: 700_000_000)
    }

    private func distanceFromEnd(_ list: UIScrollView) -> CGFloat {
        return list.contentSize.height - list.contentOffset.y
    }

    func testALongChatOpensAtTheEndAndLoadingEarlierMessagesDoesNotMoveIt() async throws {
        let shell = try makeLongChat(api: FakeChatAPI())
        let window = try show(shell)
        defer { window.isHidden = true }
        try await settle()
        shell.openConversation(id: "long")
        try await settle()

        let list = try XCTUnwrap(shell.listController.scrollView)
        let end = list.contentSize.height + list.adjustedContentInset.bottom - list.bounds.height
        XCTAssertEqual(list.contentOffset.y, end, accuracy: 2)
        let ids = shell.chat.messages.map { $0.id }
        XCTAssertEqual(shell.messageWindow.start(in: ids), 20)

        let height = list.contentSize.height
        let distance = distanceFromEnd(list)
        shell.listController.loadEarlier()
        try await settle()

        XCTAssertEqual(shell.messageWindow.start(in: ids), 10)
        XCTAssertGreaterThan(list.contentSize.height, height + 500)
        XCTAssertEqual(distanceFromEnd(list), distance, accuracy: 2)
    }

    func testAReplyIsFollowedToItsTopAndNotMovedAgain() async throws {
        let (stream, continuation) = AsyncThrowingStream<StreamEvent, Error>.makeStream()
        let shell = try makeLongChat(api: FakeChatAPI(scripts: [.stream(stream)]))
        let window = try show(shell)
        defer { window.isHidden = true }
        try await settle()
        shell.openConversation(id: "long")
        try await settle()

        func push(_ line: String) async throws {
            for event in SSEParser.parse(lines: [line]) {
                continuation.yield(event)
            }
            try await settle()
        }
        let tall = String(repeating: #"A line of the new reply.\n\n"#, count: 30)

        shell.chat.inputText = "One more"
        shell.chat.send()
        try await settle()
        try await push(TestSupport.contentLine("Short start. "))
        try await push(TestSupport.contentLine(tall))
        try await push(TestSupport.contentLine(tall))

        let list = try XCTUnwrap(shell.listController.scrollView)
        let replyId = try XCTUnwrap(shell.chat.messages.last?.id)
        let top = try XCTUnwrap(shell.listController.distanceFromTop(of: replyId))
        XCTAssertEqual(top, 0, accuracy: 2)
        let offset = list.contentOffset.y

        try await push(TestSupport.contentLine(tall))
        try await push(#"data: {"type":"completion","verses_cited":[],"citations":[],"follow_ups":["What next?"]}"#)
        continuation.finish()
        await shell.chat.currentTask?.value
        try await settle()

        XCTAssertFalse(shell.chat.isStreaming)
        XCTAssertEqual(list.contentOffset.y, offset, accuracy: 2)
    }

    private func waitUntil(_ condition: () -> Bool, file: StaticString = #filePath, line: UInt = #line) async {
        for _ in 0..<300 {
            if condition() { return }
            try? await Task.sleep(nanoseconds: 10_000_000)
        }
        XCTFail("timed out waiting for the condition", file: file, line: line)
    }
}
