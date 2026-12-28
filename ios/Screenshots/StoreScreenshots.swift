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

    override func setUp() {
        continueAfterFailure = false
    }

    @MainActor
    func testTakeStoreScreenshots() throws {
        XCUIDevice.shared.orientation = isPad ? .landscapeLeft : .portrait
        let app = XCUIApplication()

        // The first launch records the What's New notes as seen, so no sheet covers later launches.
        launch(app, introSeen: false)
        let introButton = app.buttons["Continue"].firstMatch
        XCTAssertTrue(introButton.waitForExistence(timeout: timeout), "intro sheet")
        introButton.tap()

        launch(app, introSeen: true)
        for (index, conversation) in conversations.enumerated() {
            if index > 0 { app.buttons["New chat"].firstMatch.tap() }
            ask(conversation.question, in: app)
            XCTAssertTrue(
                app.buttons[conversation.firstFollowUp].firstMatch.waitForExistence(timeout: timeout),
                "reply to: \(conversation.question)"
            )
        }

        // A fresh launch shows the welcome screen, and later the chat, without the keyboard.
        launch(app, introSeen: true)
        XCTAssertTrue(app.staticTexts["Get inspired daily by God's Word"].waitForExistence(timeout: timeout))
        try capture(isPad ? "02-welcome" : "03-welcome")

        app.buttons["Language"].firstMatch.tap()
        XCTAssertTrue(app.buttons["Italiano"].firstMatch.waitForExistence(timeout: timeout))
        if !isPad { app.swipeUp() }
        try capture(isPad ? "03-languages" : "04-languages")
        app.buttons["Done"].firstMatch.tap()

        let shown = conversations[conversations.count - 1].question
        let row = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", String(shown.prefix(20)))).firstMatch
        if !isPad {
            app.buttons["Conversations"].firstMatch.tap()
            XCTAssertTrue(row.waitForExistence(timeout: timeout), "history")
            try capture("05-history")
        }
        XCTAssertTrue(row.waitForExistence(timeout: timeout), "conversation row")
        row.tap()

        let link = app.links[citation].firstMatch
        XCTAssertTrue(link.waitForExistence(timeout: timeout), "verse link")
        if !isPad { try capture("01-chat") }
        link.tap()
        let chapter = app.staticTexts["Psalms 34"].firstMatch
        XCTAssertTrue(chapter.waitForExistence(timeout: timeout), "chapter reader")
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
    private func ask(_ question: String, in app: XCUIApplication) {
        // A growing SwiftUI TextField is a text view or a text field depending on the iOS version.
        let isInput = NSPredicate(format: "elementType == %d OR elementType == %d",
                                  XCUIElement.ElementType.textField.rawValue,
                                  XCUIElement.ElementType.textView.rawValue)
        let input = app.descendants(matching: .any).matching(isInput).firstMatch
        XCTAssertTrue(input.waitForExistence(timeout: timeout), "message field")
        input.tap()
        input.typeText(question)
        app.buttons["Send"].firstMatch.tap()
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
