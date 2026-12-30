import SwiftUI
import UIKit
import XCTest
import VoxQuietaCore
@testable import VoxQuieta

/// What the list did, for the message of a failing assertion: one entry per change of the offset
/// (`o`) or content size (`s`) as `offset/height/width:anchorDistanceFromTop`.
@MainActor
private final class ScrollRecorder {
    private let controller: ChatListController
    private let anchor: String
    private var entries: [String] = []
    private var observations: [NSKeyValueObservation] = []

    init(_ list: UIScrollView, controller: ChatListController, anchor: String) {
        self.controller = controller
        self.anchor = anchor
        note("=", list)
        observations = [
            list.observe(\.contentOffset) { [weak self] list, _ in
                MainActor.assumeIsolated { self?.note("o", list) }
            },
            list.observe(\.contentSize) { [weak self] list, _ in
                MainActor.assumeIsolated { self?.note("s", list) }
            },
        ]
    }

    private func note(_ kind: String, _ list: UIScrollView) {
        let distance = controller.distanceFromTop(of: anchor).map { String(Int($0)) } ?? "-"
        let size = "\(Int(list.contentOffset.y))/\(Int(list.contentSize.height))/\(Int(list.bounds.width))"
        entries.append(kind + size + ":" + distance)
        if entries.count > 40 {
            // The first entry is the state before the change under test.
            entries.remove(at: 1)
        }
    }

    /// The first entry and as many of the last as fit on one short line.
    func summary() -> String {
        var tail: [String] = []
        var length = anchor.count + (entries.first?.count ?? 0)
        for entry in entries.dropFirst().reversed() {
            if length + entry.count > 700 { break }
            length += entry.count + 1
            tail.insert(entry, at: 0)
        }
        return anchor + " " + ([entries.first ?? ""] + tail).joined(separator: " ")
    }
}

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

    func testOnlyTheFirstTextIsPublishedAtOnce() {
        var throttle = PublishThrottle(interval: 0.1)
        XCTAssertEqual(throttle.offer(), .publishNow)
        throttle.published(text: true)
        XCTAssertEqual(throttle.offer(), .schedule(0.1))
        XCTAssertEqual(throttle.offer(), .wait)
        throttle.published(text: true)
        XCTAssertEqual(throttle.offer(), .schedule(0.1))
    }

    func testAPublishWithoutTextDoesNotDelayTheFirstText() {
        var throttle = PublishThrottle(interval: 0.1)
        XCTAssertEqual(throttle.offer(), .publishNow)
        throttle.published(text: false)
        XCTAssertEqual(throttle.offer(), .publishNow)
    }

    /// A render slower than the interval leaves events queued; they must still be shown together.
    func testOffersLongAfterTheLastPublishAreStillCoalesced() async throws {
        let publisher = StreamPublisher(interval: 0.05)
        var shown: [String] = []
        publisher.offer(hasText: true) { shown.append("first") }
        try await Task.sleep(nanoseconds: 150_000_000)
        publisher.offer(hasText: true) { shown.append("second") }
        publisher.offer(hasText: true) { shown.append("third") }
        XCTAssertEqual(shown, ["first"])
        await waitUntil { shown.count == 2 }
        XCTAssertEqual(shown, ["first", "third"])
    }

    func testACancelledPublishNeverRuns() async throws {
        let publisher = StreamPublisher(interval: 0.05)
        var shown: [String] = []
        publisher.offer(hasText: true) { shown.append("first") }
        publisher.offer(hasText: true) { shown.append("waiting") }
        publisher.cancel()
        try await Task.sleep(nanoseconds: 200_000_000)
        XCTAssertEqual(shown, ["first"])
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
        let reply = try await startReply(publishInterval: 0.3)
        feed(TestSupport.contentLine("One "), to: reply)
        await waitUntil { reply.model.messages.last?.content == "One " }
        let conversation = try XCTUnwrap(reply.model.currentConversationId)
        feed(TestSupport.contentLine("two"), to: reply)
        // Metadata is applied at once, so once it shows, "two" has been read and is waiting.
        feed(TestSupport.metadataLine, to: reply)
        await waitUntil { reply.model.messages.last?.modelUsed == "test-model" }
        XCTAssertEqual(reply.model.messages.last?.content, "One ")

        reply.model.startNewChat()
        try await Task.sleep(nanoseconds: 500_000_000)
        XCTAssertTrue(reply.model.messages.isEmpty)
        reply.continuation.finish()
        await reply.model.currentTask?.value
        XCTAssertEqual(try reply.store.messages(conversationId: conversation).last?.content, "One two")
    }

    // MARK: The hosted list

    /// A conversation of 30 messages with tall replies, the last one short.
    private func makeLongChat(api: FakeChatAPI) throws -> ChatShellModel {
        let store = try TestSupport.makeStore()
        try store.createConversation(id: "long", title: "Long", at: Date(timeIntervalSince1970: 0))
        // One long paragraph, so its height depends on the width.
        let tall = String(repeating: "A sentence of an earlier reply. ", count: 120)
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
        shownWindow = window
        return window
    }

    /// The window of the hosted test, for `settle`.
    private weak var shownWindow: UIWindow?

    /// Waits until the list has not changed for a second. A fixed wait is not enough: the
    /// simulators in CI can stall for tens of seconds.
    private func settle() async throws {
        var last = ""
        var unchanged = 0
        for _ in 0..<600 {
            try await Task.sleep(nanoseconds: 100_000_000)
            let now = shownWindow.map { layoutState(of: $0) } ?? ""
            unchanged = now == last ? unchanged + 1 : 0
            last = now
            if unchanged >= 10 { return }
        }
    }

    private func layoutState(of view: UIView) -> String {
        var state = ""
        if let list = view as? UIScrollView {
            state = "\(Int(list.contentOffset.y))/\(Int(list.contentSize.height))/\(Int(list.bounds.width));"
        }
        for child in view.subviews {
            state += layoutState(of: child)
        }
        return state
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
        let anchor = try XCTUnwrap(shell.listController.topRowId(in: list))
        let recorder = ScrollRecorder(list, controller: shell.listController, anchor: anchor)
        shell.listController.loadEarlier()
        // The new rows can take a while to be laid out; `settle` alone could return before.
        for _ in 0..<600 where list.contentSize.height <= height + 500 {
            try await Task.sleep(nanoseconds: 100_000_000)
        }
        try await settle()

        let trail = recorder.summary()
        XCTAssertEqual(shell.messageWindow.start(in: ids), 10, trail)
        XCTAssertGreaterThan(list.contentSize.height, height + 500, trail)
        XCTAssertEqual(distanceFromEnd(list), distance, accuracy: 2, trail)
    }

    func testANewWidthKeepsTheReadingPosition() async throws {
        let shell = try makeLongChat(api: FakeChatAPI())
        let window = try show(shell)
        defer { window.isHidden = true }
        try await settle()
        shell.openConversation(id: "long")
        try await settle()

        let list = try XCTUnwrap(shell.listController.scrollView)
        let before = try XCTUnwrap(shell.listController.distanceFromTop(of: "m25"))
        // Recorded from before the move, to see what else moves the list.
        let recorder = ScrollRecorder(list, controller: shell.listController, anchor: "m25")
        // 100 points into the reply "m25".
        list.contentOffset.y += before + 100
        try await settle()
        XCTAssertEqual(shell.listController.topRowId(in: list), "m25", "before \(Int(before)) " + recorder.summary())

        window.frame = CGRect(x: 0, y: 0, width: 600, height: 667)
        try await settle()

        let trail = recorder.summary()
        XCTAssertEqual(shell.listController.topRowId(in: list), "m25", trail)
        let after = try XCTUnwrap(shell.listController.distanceFromTop(of: "m25"), trail)
        XCTAssertLessThan(after, 0, trail)
        XCTAssertGreaterThan(after, -102, trail)
    }

    func testTheSamePlaceInARowAfterItsHeightChanges() {
        let position = ReadingPosition(id: "m", into: 100, rowHeight: 400, atEnd: false)
        XCTAssertEqual(position.into(rowHeight: 200), 50)
        let below = ReadingPosition(id: "m", into: -8, rowHeight: 400, atEnd: false)
        XCTAssertEqual(below.into(rowHeight: 200), -8)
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
        // Away from the top by hand, without a drag: following the reply again would move it back.
        list.contentOffset.y -= 150
        try await settle()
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
