import SwiftUI
import UIKit
import VoxQuietaCore
import XCTest
@testable import VoxQuieta

/// Reproduction of the blank chat in a long conversation (BITB-558). It puts the real chat column in
/// a window of the reporter's screen size (iPhone SE, 375 x 667), then reads the scroll view's
/// position and how much of the list area has anything drawn in it.
@MainActor
final class BlankChatReproTests: XCTestCase {
    private let api = FakeChatAPI()
    private var window: UIWindow?

    override func setUp() async throws {
        try XCTSkipIf(UIDevice.current.userInterfaceIdiom != .phone, "iPhone report")
    }

    override func tearDown() async throws {
        window?.isHidden = true
        window = nil
    }

    func testPlusOn10Messages() async throws { try await newChat(10) }
    func testPlusOn100Messages() async throws { try await newChat(100) }
    func testPlusOn374Messages() async throws { try await newChat(374) }
    func testReplyOn10Messages() async throws { try await reply(10) }
    func testReplyOn100Messages() async throws { try await reply(100) }
    func testReplyOn374Messages() async throws { try await reply(374) }
    func testPlusWithKeyboardOn374Messages() async throws { try await newChat(374, keyboard: true) }
    func testReplyWithKeyboardOn374Messages() async throws { try await reply(374, keyboard: true) }

    /// The second report: a new chat, grown only by tapping suggestion chips.
    func testChipsInANewChat() async throws {
        let (shell, root) = try await open(0)
        XCTAssertTrue(shell.chat.messages.isEmpty)
        for turn in 1...6 {
            let (stream, continuation) = AsyncThrowingStream<StreamEvent, Error>.makeStream()
            api.scripts = [.stream(stream)]
            shell.chat.sendFollowUp("What about hope, part \(turn)?")
            try await settle(1)
            try sample("chips \(turn): sent", shell, root)
            for index in 1...36 {
                let line = TestSupport.contentLine("Hope is patient and does not put us to shame. \\n\\n")
                continuation.yield(SSEParser.parse(lines: [line])[0])
                try await settle(0.1)
                if index % 12 == 0 {
                    try sample("chips \(turn): chunk \(index)", shell, root)
                }
            }
            let done = #"data: {"type":"completion","verses_cited":[],"follow_ups":["What is love?","How can I pray?","Where is peace?"]}"#
            continuation.yield(SSEParser.parse(lines: [done])[0])
            continuation.finish()
            await shell.chat.currentTask?.value
            try await settle(2)
            try sample("chips \(turn): finished", shell, root)
        }
        for line in DiagnosticLog.shared.lines.suffix(6) {
            print("BLANKREPRO log: \(line)")
        }
    }

    /// Proves the measurement can see a blank list: the list is pushed far past its end.
    func testControlPastTheEndIsSeenAsBlank() async throws {
        let (shell, root) = try await open(10)
        let list = try listView(in: root)
        list.contentOffset.y = list.contentSize.height + 3000
        try await settle(0.3)
        print("BLANKREPRO control 10: pushed past the end | ink \(inkShare(of: list, in: root))")
        XCTAssertLessThan(inkShare(of: list, in: root), 0.1, "the measurement cannot see a blank list")
        _ = shell
    }

    // MARK: Scenarios

    private func newChat(_ count: Int, keyboard: Bool = false) async throws {
        let (shell, root) = try await open(count)
        if keyboard { try await openKeyboard(root) }
        try sample("plus \(count)\(tag(keyboard)): before", shell, root)
        shell.startNewChat()
        try await settle(2)
        try sample("plus \(count)\(tag(keyboard)): after +", shell, root)
    }

    private func reply(_ count: Int, keyboard: Bool = false) async throws {
        let (shell, root) = try await open(count)
        if keyboard { try await openKeyboard(root) }
        try sample("reply \(count)\(tag(keyboard)): before", shell, root)

        let (stream, continuation) = AsyncThrowingStream<StreamEvent, Error>.makeStream()
        api.scripts = [.stream(stream)]
        shell.chat.inputText = "What about hope?"
        shell.chat.send()
        // The app drops the keyboard when a message is sent (BITB-546).
        if keyboard { root.endEditing(true) }
        try await settle(1)
        try sample("reply \(count)\(tag(keyboard)): sent", shell, root)
        for index in 1...40 {
            let line = TestSupport.contentLine("Hope is patient and does not put us to shame. \\n\\n")
            continuation.yield(SSEParser.parse(lines: [line])[0])
            try await settle(0.1)
            if index % 5 == 0 {
                try sample("reply \(count)\(tag(keyboard)): chunk \(index)", shell, root)
            }
        }
        continuation.yield(SSEParser.parse(lines: [TestSupport.johnCompletion])[0])
        continuation.finish()
        await shell.chat.currentTask?.value
        try await settle(2)
        try sample("reply \(count)\(tag(keyboard)): finished", shell, root)
    }

    // MARK: Harness

    private func open(_ count: Int) async throws -> (ChatShellModel, UIView) {
        let store = try TestSupport.makeStore()
        try store.createConversation(id: "long", title: "Long", at: Date())
        let verse = Verse(book: "Psalms", chapter: 34, verse: 18, text: "The Lord is near to them.")
        for index in 0..<count {
            let isUser = index % 2 == 0
            let text = isUser
                ? "Question \(index)?"
                : String(repeating: "The Lord is near to the brokenhearted. ", count: 1 + (index * 7) % 23)
                    + "\n\n**Psalms 34:18** and a closing thought."
            try store.save(
                ChatMessage(
                    id: "m\(index)",
                    role: isUser ? .user : .assistant,
                    content: text,
                    followUps: isUser ? [] : ["What is love?", "How can I pray?"],
                    resolvedVerses: isUser || index % 3 != 1 ? [] : [verse]
                ),
                conversationId: "long"
            )
        }
        let environment = AppEnvironment(defaults: TestSupport.makeDefaults())
        let chat = ChatViewModel(api: api, store: store, preferences: TestSupport.makePreferences(max: 10_000))
        let shell = ChatShellModel(
            chat: chat,
            speech: SpeechController(engine: FakeSpeechEngine()),
            conversations: ConversationsViewModel(store: store),
            makeReaderModel: { _ in fatalError("not used") }
        )
        let host = UIHostingController(rootView: NavigationStack {
            ChatColumn(
                shell: shell,
                environment: environment,
                leading: .history,
                capsReadableWidth: false,
                onCopied: {}
            )
        })
        let scene = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.first)
        let window = UIWindow(windowScene: scene)
        window.frame = CGRect(x: 0, y: 0, width: 375, height: 667)
        window.rootViewController = host
        window.makeKeyAndVisible()
        self.window = window
        try await settle(1)
        // The app starts with an empty chat; a saved one is opened from history.
        if count > 0 { shell.openConversation(id: "long") }
        try await settle(3)
        return (shell, host.view)
    }

    private func tag(_ keyboard: Bool) -> String {
        return keyboard ? " kb" : ""
    }

    private func textInputs(in view: UIView) -> [UIView] {
        let own: [UIView] = view is UITextField || view is UITextView ? [view] : []
        return own + view.subviews.flatMap { textInputs(in: $0) }
    }

    private func openKeyboard(_ root: UIView) async throws {
        let input = try XCTUnwrap(textInputs(in: root).last)
        XCTAssertTrue(input.becomeFirstResponder())
        try await settle(1.5)
    }

    private func listView(in root: UIView) throws -> UIScrollView {
        let candidates = scrollViews(in: root).filter { !($0 is UITextView) }
        return try XCTUnwrap(candidates.max { $0.bounds.height < $1.bounds.height })
    }

    private func settle(_ seconds: Double) async throws {
        try await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000))
    }

    private func scrollViews(in view: UIView) -> [UIScrollView] {
        let own = (view as? UIScrollView).map { [$0] } ?? []
        return own + view.subviews.flatMap { scrollViews(in: $0) }
    }

    /// Prints where the list is and fails when its area is (almost) empty.
    private func sample(_ label: String, _ shell: ChatShellModel, _ root: UIView) throws {
        let list = try listView(in: root)
        let ink = inkShare(of: list, in: root)
        let bottom = list.contentSize.height + list.adjustedContentInset.bottom - list.bounds.height
        let line = "BLANKREPRO \(label) | ink \(String(format: "%.4f", ink))"
            + " | offset \(Int(list.contentOffset.y)) | height \(Int(list.contentSize.height))"
            + " | view \(Int(list.bounds.height)) | pastEnd \(Int(list.contentOffset.y - bottom))"
            + " | anchor \(shell.scrollAnchorId ?? "nil") | messages \(shell.chat.messages.count)"
        print(line)
        XCTAssertGreaterThan(ink, 0.1, "blank list: \(line)")
    }

    /// Share of pixels in the list's area that differ from its most common colour, from what is on
    /// screen now (no forced layout, which could repair the fault being looked for).
    private func inkShare(of list: UIScrollView, in root: UIView) -> Double {
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        let area = list.convert(list.bounds, to: root).intersection(root.bounds)
        let image = UIGraphicsImageRenderer(bounds: area, format: format).image { _ in
            root.drawHierarchy(in: root.bounds, afterScreenUpdates: false)
        }
        guard let source = image.cgImage else { return 0 }
        let width = source.width
        let height = source.height
        var pixels = [UInt32](repeating: 0, count: width * height)
        pixels.withUnsafeMutableBytes { buffer in
            let context = CGContext(
                data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8,
                bytesPerRow: width * 4, space: CGColorSpaceCreateDeviceRGB(),
                bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
            )
            context?.draw(source, in: CGRect(x: 0, y: 0, width: width, height: height))
        }
        var counts: [UInt32: Int] = [:]
        for pixel in pixels {
            counts[pixel, default: 0] += 1
        }
        let background = counts.values.max() ?? 0
        return pixels.isEmpty ? 0 : Double(pixels.count - background) / Double(pixels.count)
    }
}
