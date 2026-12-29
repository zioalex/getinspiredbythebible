import UIKit
import XCTest

/// Takes the App Store screenshots (BITB-536). Not a test of the app: it walks the real app, built
/// against the mock server in `scripts/ios_screenshots.py`, and writes one PNG per screen to
/// `SCREENSHOT_DIR`. iPhone runs in portrait, iPad in landscape (sidebar, chat and reader).
final class StoreScreenshots: XCTestCase {
    /// Must match `CONVERSATIONS` in scripts/ios_screenshots.py. The last one is on top of the
    /// list and is the one shown.
    private let conversations: [(question: String, firstFollowUp: String)] = [
        ("How can I forgive someone who hurt me?", "What if I still feel angry?"),
        ("Help me find peace before a hard day", "How can I pray when I am anxious?"),
        ("I feel alone and lost. Where can I find comfort?", "How can I pray when I have no words?"),
    ]
    private let citation = "Psalms 34:18"
    private let timeout: TimeInterval = 60

    private var isPad: Bool { UIDevice.current.userInterfaceIdiom == .pad }

    /// Ends the walkthrough when a screen really is missing.
    private struct MissingElement: Error {
        let what: String
    }

    override func setUp() {
        // `require` decides when to stop; see `record`.
        continueAfterFailure = true
    }

    /// Simulators on shared runners stall for 30 s at a time and XCTest reports that as a failure.
    /// It is only logged here: `require` tries again, and a missing screen still fails the run.
    override func record(_ issue: XCTIssue) {
        if issue.compactDescription.contains("main thread busy") {
            print("SIMULATOR STALL: \(issue.compactDescription)")
            return
        }
        super.record(issue)
    }

    @MainActor
    func testTakeStoreScreenshots() throws {
        XCUIDevice.shared.orientation = isPad ? .landscapeLeft : .portrait
        let app = XCUIApplication()

        // The first launch records the What's New notes as seen, so no sheet covers later launches.
        launch(app, introSeen: false)
        let introButton = app.buttons["Continue"].firstMatch
        try require(introButton, "intro sheet", in: app)
        introButton.tap()

        launch(app, introSeen: true)
        for (index, conversation) in conversations.enumerated() {
            if index > 0 { app.buttons["New chat"].firstMatch.tap() }
            try ask(conversation.question, in: app)
            try require(app.buttons[conversation.firstFollowUp].firstMatch, "reply to: \(conversation.question)", in: app)
        }

        // A fresh launch shows the welcome screen, and later the chat, without the keyboard.
        launch(app, introSeen: true)
        try require(app.staticTexts["Get inspired daily by God's Word"].firstMatch, "welcome screen", in: app)
        try capture(isPad ? "02-welcome" : "03-welcome")

        app.buttons["Language"].firstMatch.tap()
        try require(app.buttons["Italiano"].firstMatch, "language list", in: app)
        if !isPad { app.swipeUp() }
        try capture(isPad ? "03-languages" : "04-languages")
        app.buttons["Done"].firstMatch.tap()

        let shown = conversations[conversations.count - 1].question
        let row = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", String(shown.prefix(20)))).firstMatch
        if !isPad {
            app.buttons["Conversations"].firstMatch.tap()
            try require(row, "history", in: app)
            try capture("05-history")
        }
        try require(row, "conversation row", in: app)
        row.tap()

        let link = app.links[citation].firstMatch
        try require(link, "verse link", in: app)
        if !isPad { try capture("01-chat") }
        link.tap()
        let chapter = app.staticTexts["Psalms 34"].firstMatch
        try require(chapter, "chapter reader", in: app)
        try capture(isPad ? "01-chat-and-reader" : "02-verse")
    }

    @MainActor
    private func launch(_ app: XCUIApplication, introSeen: Bool) {
        app.terminate()
        // "-key value" pairs override UserDefaults for this launch only (AppPreferences.Keys).
        app.launchArguments = [
            "-AppleLanguages", "(en)", "-AppleLocale", "en_US",
            "-language_override", "en",
            "-theme_mode", "light",
            "-preferred_translation_en", "kjv",
            "-tour_seen", "YES",
            "-ai_disclosure_version_accepted", "1",
        ]
        if introSeen { app.launchArguments += ["-about_intro_seen", "YES"] }
        app.launch()
    }

    @MainActor
    private func ask(_ question: String, in app: XCUIApplication) throws {
        // A growing SwiftUI TextField is a text view or a text field depending on the iOS version.
        let isInput = NSPredicate(format: "elementType == %d OR elementType == %d",
                                  XCUIElement.ElementType.textField.rawValue,
                                  XCUIElement.ElementType.textView.rawValue)
        let input = app.descendants(matching: .any).matching(isInput).firstMatch
        try require(input, "message field", in: app)
        input.tap()
        input.typeText(question)
        // By label: the keyboard's return key also has the identifier "Send" (its label is "send"),
        // and tapping it only adds a line break here.
        let send = app.buttons.matching(NSPredicate(format: "label == %@", "Send")).firstMatch
        try require(send, "send button", in: app)
        send.tap()
    }

    /// Waits for an element. When it never appears, the screen's elements go to the job log, so a
    /// failure can be understood without opening the result bundle on a Mac.
    @MainActor
    private func require(_ element: XCUIElement, _ what: String, in app: XCUIApplication) throws {
        for _ in 1...3 where element.waitForExistence(timeout: timeout) { return }
        print("SCREEN CONTENT, missing \(what):\n\(app.debugDescription)")
        throw MissingElement(what: what)
    }

    @MainActor
    private func capture(_ name: String) throws {
        // Let sheets, scrolling and rotation settle.
        Thread.sleep(forTimeInterval: 2)
        let image = XCUIScreen.main.screenshot().image
        // Redrawn upright, opaque and in sRGB: App Store Connect rejects an alpha channel.
        let format = UIGraphicsImageRendererFormat()
        format.scale = image.scale
        format.opaque = true
        format.preferredRange = .standard
        let data = UIGraphicsImageRenderer(size: image.size, format: format).pngData { _ in
            image.draw(at: .zero)
        }
        let folder = try XCTUnwrap(ProcessInfo.processInfo.environment["SCREENSHOT_DIR"], "SCREENSHOT_DIR")
        let directory = URL(fileURLWithPath: folder, isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try data.write(to: directory.appendingPathComponent(name + ".png"))
    }
}
