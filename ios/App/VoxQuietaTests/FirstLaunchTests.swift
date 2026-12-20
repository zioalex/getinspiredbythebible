import XCTest
@testable import VoxQuieta

/// About intro, What's New and spotlight tour logic (BITB-444): the show-once rule, notes parsing
/// and picking, the tour state machine and gate, the tooltip placement and the persisted flags.
@MainActor
final class FirstLaunchTests: XCTestCase {
    private let allLanguages = ["en", "it", "de", "es", "fr", "pt", "ar", "ru", "zh", "hi", "ko"]

    // MARK: LaunchModals.resolve (truth table, mirrors Android resolveLaunchModals)

    func testFreshInstallShowsTheIntroOnlyAndRecordsTheNotesVersion() {
        let decision = LaunchModals.resolve(
            aboutIntroSeen: false, storedNotesVersion: nil, currentNotesVersion: "1.64.0", hasNotes: true
        )
        XCTAssertEqual(decision, LaunchModalDecision(showAboutIntro: true, showWhatsNew: false, markNotesVersionSeen: true))
    }

    func testIntroWinsOverANewVersionAndWhatsNewNeverComesWithIt() {
        let decision = LaunchModals.resolve(
            aboutIntroSeen: false, storedNotesVersion: "1.63.0", currentNotesVersion: "1.64.0", hasNotes: true
        )
        XCTAssertTrue(decision.showAboutIntro)
        XCTAssertFalse(decision.showWhatsNew)
    }

    func testANewNotesVersionShowsWhatsNewOnceAfterTheIntro() {
        let decision = LaunchModals.resolve(
            aboutIntroSeen: true, storedNotesVersion: "1.63.0", currentNotesVersion: "1.64.0", hasNotes: true
        )
        XCTAssertEqual(decision, LaunchModalDecision(showAboutIntro: false, showWhatsNew: true, markNotesVersionSeen: true))
    }

    func testTheSameNotesVersionShowsNothing() {
        let decision = LaunchModals.resolve(
            aboutIntroSeen: true, storedNotesVersion: "1.64.0", currentNotesVersion: "1.64.0", hasNotes: true
        )
        XCTAssertEqual(decision, LaunchModalDecision(showAboutIntro: false, showWhatsNew: false, markNotesVersionSeen: false))
    }

    func testAReleaseWithoutNotesShowsNothingAndRecordsNothing() {
        let decision = LaunchModals.resolve(
            aboutIntroSeen: true, storedNotesVersion: "1.63.0", currentNotesVersion: nil, hasNotes: false
        )
        XCTAssertEqual(decision, LaunchModalDecision(showAboutIntro: false, showWhatsNew: false, markNotesVersionSeen: false))
        let noNotesIntro = LaunchModals.resolve(
            aboutIntroSeen: false, storedNotesVersion: nil, currentNotesVersion: nil, hasNotes: false
        )
        XCTAssertEqual(noNotesIntro, LaunchModalDecision(showAboutIntro: true, showWhatsNew: false, markNotesVersionSeen: false))
    }

    func testFirstNotesAfterANoNotesInstallShowWhatsNew() {
        let decision = LaunchModals.resolve(
            aboutIntroSeen: true, storedNotesVersion: nil, currentNotesVersion: "1.65.0", hasNotes: true
        )
        XCTAssertTrue(decision.showWhatsNew)
        XCTAssertTrue(decision.markNotesVersionSeen)
    }

    func testTheFlagsNeverShowBothSheets() {
        for introSeen in [false, true] {
            for stored in [nil, "1.63.0", "1.64.0"] as [String?] {
                for current in [nil, "1.64.0"] as [String?] {
                    for hasNotes in [false, true] {
                        let decision = LaunchModals.resolve(
                            aboutIntroSeen: introSeen, storedNotesVersion: stored,
                            currentNotesVersion: current, hasNotes: hasNotes
                        )
                        XCTAssertFalse(decision.showAboutIntro && decision.showWhatsNew)
                        XCTAssertEqual(decision.showAboutIntro, !introSeen)
                    }
                }
            }
        }
    }

    // MARK: Coordinator and persisted flags

    private func entry(_ version: String = "1.64.0") -> WhatsNewEntry {
        return WhatsNewEntry(version: version, body: "- Hello", notes: ["en": "- Hello"])
    }

    func testFreshInstallFlowAcrossLaunches() {
        let defaults = TestSupport.makeDefaults()
        let first = FirstLaunchCoordinator(preferences: AppPreferences(defaults: defaults, languageCode: "en"), whatsNew: entry())
        XCTAssertTrue(first.showAboutIntro)
        XCTAssertFalse(first.showWhatsNew)
        XCTAssertTrue(first.isModalShowing)

        // Killed before dismissing: the intro comes back, What's New still does not.
        let second = FirstLaunchCoordinator(preferences: AppPreferences(defaults: defaults, languageCode: "en"), whatsNew: entry())
        XCTAssertTrue(second.showAboutIntro)
        XCTAssertFalse(second.showWhatsNew)

        second.dismissAboutIntro()
        XCTAssertFalse(second.showAboutIntro)
        XCTAssertFalse(second.isModalShowing)

        let third = FirstLaunchCoordinator(preferences: AppPreferences(defaults: defaults, languageCode: "en"), whatsNew: entry())
        XCTAssertFalse(third.showAboutIntro)
        XCTAssertFalse(third.showWhatsNew, "the notes of the install release are never shown")
    }

    func testANewReleaseShowsWhatsNewOnceThenNever() {
        let defaults = TestSupport.makeDefaults()
        let preferences = AppPreferences(defaults: defaults, languageCode: "en")
        preferences.markAboutIntroSeen()
        preferences.markWhatsNewSeen(version: "1.63.0")

        let launch = FirstLaunchCoordinator(preferences: AppPreferences(defaults: defaults, languageCode: "en"), whatsNew: entry())
        XCTAssertTrue(launch.showWhatsNew)
        XCTAssertFalse(launch.showAboutIntro)
        XCTAssertTrue(launch.isModalShowing)
        launch.dismissWhatsNew()
        XCTAssertFalse(launch.isModalShowing)

        let next = FirstLaunchCoordinator(preferences: AppPreferences(defaults: defaults, languageCode: "en"), whatsNew: entry())
        XCTAssertFalse(next.showWhatsNew)
    }

    func testNoBundledNotesNeverShowsWhatsNew() {
        let preferences = TestSupport.makePreferences()
        preferences.markAboutIntroSeen()
        let launch = FirstLaunchCoordinator(preferences: preferences, whatsNew: nil)
        XCTAssertFalse(launch.showWhatsNew)
        XCTAssertFalse(launch.showAboutIntro)
    }

    func testPreferencesPersistTheFlags() {
        let defaults = TestSupport.makeDefaults()
        let preferences = AppPreferences(defaults: defaults, languageCode: "en")
        XCTAssertFalse(preferences.aboutIntroSeen)
        XCTAssertFalse(preferences.tourSeen)
        XCTAssertNil(preferences.lastSeenWhatsNewVersion)

        preferences.markAboutIntroSeen()
        preferences.markTourSeen()
        preferences.markWhatsNewSeen(version: "1.64.0")
        preferences.markWhatsNewSeen(version: "")

        let reloaded = AppPreferences(defaults: defaults, languageCode: "en")
        XCTAssertTrue(reloaded.aboutIntroSeen)
        XCTAssertTrue(reloaded.tourSeen)
        XCTAssertEqual(reloaded.lastSeenWhatsNewVersion, "1.64.0")

        reloaded.resetTourSeen()
        XCTAssertFalse(AppPreferences(defaults: defaults, languageCode: "en").tourSeen)
    }

    func testReplayClearsTheSeenFlagUntilTheTourFinishes() {
        let preferences = TestSupport.makePreferences()
        preferences.markTourSeen()
        let launch = FirstLaunchCoordinator(preferences: preferences, whatsNew: nil)
        launch.requestTourReplay()
        XCTAssertTrue(launch.tourReplayRequested)
        XCTAssertFalse(preferences.tourSeen)
        launch.tourFinished()
        XCTAssertFalse(launch.tourReplayRequested)
        XCTAssertTrue(preferences.tourSeen)
    }

    // MARK: Notes parsing and picking

    func testParseReadsTheAndroidShape() {
        let json = #"[{"version":"1.64.0","date":"2026-12-13","body":"- A","notes":{"en":"- A","it":"- B"}}]"#
        let parsed = WhatsNew.parse(Data(json.utf8))
        XCTAssertEqual(parsed?.version, "1.64.0")
        XCTAssertEqual(parsed?.date, "2026-12-13")
        XCTAssertEqual(parsed?.notes["it"], "- B")
    }

    func testParseToleratesMissingOptionalKeysAndRejectsEmptyOrBrokenInput() {
        XCTAssertEqual(WhatsNew.parse(Data(#"[{"version":"1","notes":{"en":"- A"}}]"#.utf8))?.date, "")
        XCTAssertNil(WhatsNew.parse(Data("[]".utf8)))
        XCTAssertNil(WhatsNew.parse(Data("not json".utf8)))
        XCTAssertNil(WhatsNew.parse(Data(#"[{"version":"1","notes":{"en":"  "}}]"#.utf8)))
        XCTAssertNil(WhatsNew.parse(Data(#"[{"notes":{"en":"- A"}}]"#.utf8)))
    }

    func testPickNotesUsesTheLanguageThenEnglishThenTheBody() {
        let notes = Dictionary(uniqueKeysWithValues: allLanguages.map { ($0, "- note \($0)") })
        let full = WhatsNewEntry(version: "1", body: "- body", notes: notes)
        for code in allLanguages {
            XCTAssertEqual(WhatsNew.pickNotes(full, language: code), "- note \(code)")
        }
        XCTAssertEqual(WhatsNew.pickNotes(full, language: "sv"), "- note en", "unknown language falls back to English")

        let partial = WhatsNewEntry(version: "1", body: "- body", notes: ["en": "- note en", "it": "- note it"])
        XCTAssertEqual(WhatsNew.pickNotes(partial, language: "ko"), "- note en")
        XCTAssertEqual(WhatsNew.pickNotes(WhatsNewEntry(version: "1", body: "- body"), language: "de"), "- body")
        let blank = WhatsNewEntry(version: "1", notes: ["en": "- note en", "de": "  "])
        XCTAssertEqual(WhatsNew.pickNotes(blank, language: "de"), "- note en")
    }

    func testBundledNotesParseWhenPresent() {
        // The file is generated at build time from release-notes/; it is `[]` for a release without
        // notes, so only check that a present entry has English text in every bundled language.
        guard let bundled = WhatsNew.loadBundled() else { return }
        XCTAssertFalse(bundled.version.isEmpty)
        for code in allLanguages {
            XCTAssertFalse(WhatsNew.pickNotes(bundled, language: code).isEmpty, code)
        }
    }

    func testLinesSplitBulletsAndParagraphs() {
        let markdown = "- One\n* Two with **bold**\n\nPlain line\r\n-   \n  - Indented"
        XCTAssertEqual(WhatsNew.lines(from: markdown), [
            WhatsNewLine(text: "One", isBullet: true),
            WhatsNewLine(text: "Two with **bold**", isBullet: true),
            WhatsNewLine(text: "Plain line", isBullet: false),
            WhatsNewLine(text: "-", isBullet: false),
            WhatsNewLine(text: "Indented", isBullet: true),
        ])
    }

    func testLinesSplitOnCRLFAndLoneCR() {
        let markdown = "- One\r\n- Two\r\n\r\nPlain\rLast"
        XCTAssertEqual(WhatsNew.lines(from: markdown), [
            WhatsNewLine(text: "One", isBullet: true),
            WhatsNewLine(text: "Two", isBullet: true),
            WhatsNewLine(text: "Plain", isBullet: false),
            WhatsNewLine(text: "Last", isBullet: false),
        ])
    }

    // MARK: Tour state machine and gate

    func testTourWalksTheFourStepsInOrderThenCompletes() {
        var flow = TourFlow()
        XCTAssertEqual(flow.stepCount, 4)
        XCTAssertEqual(flow.step, .history)
        XCTAssertEqual(flow.stepNumber, 1)
        XCTAssertFalse(flow.shouldMarkSeen)
        flow.next()
        XCTAssertEqual(flow.step, .bibleVersion)
        flow.next()
        XCTAssertEqual(flow.step, .language)
        XCTAssertFalse(flow.isLastStep)
        flow.next()
        XCTAssertEqual(flow.step, .input)
        XCTAssertTrue(flow.isLastStep)
        XCTAssertFalse(flow.isFinished)
        flow.next()
        XCTAssertEqual(flow.outcome, .completed)
        XCTAssertTrue(flow.shouldMarkSeen)
        XCTAssertEqual(flow.step, .input, "finishing does not run past the last step")
    }

    func testSkipEndsTheTourAtAnyStepAndIsFinal() {
        var flow = TourFlow()
        flow.next()
        flow.skip()
        XCTAssertEqual(flow.outcome, .skipped)
        XCTAssertTrue(flow.shouldMarkSeen)
        flow.next()
        XCTAssertEqual(flow.outcome, .skipped)
        XCTAssertEqual(flow.stepNumber, 2)
    }

    func testTourGate() {
        func start(
            seen: Bool = false, replay: Bool = false, modal: Bool = false, empty: Bool = true,
            history: Bool = true, input: Bool = true, waited: Bool = false
        ) -> Bool {
            return TourGate.shouldStart(
                tourSeen: seen, replayRequested: replay, modalShowing: modal, chatIsEmpty: empty,
                historyFrameKnown: history, inputFrameKnown: input, waitElapsed: waited
            )
        }
        XCTAssertTrue(start())
        XCTAssertFalse(start(seen: true), "shown once")
        XCTAssertFalse(start(modal: true), "waits for the intro and What's New")
        XCTAssertFalse(start(empty: false), "first launch only on an empty chat")
        XCTAssertFalse(start(history: false))
        XCTAssertFalse(start(input: false))
        XCTAssertTrue(start(history: false, input: false, waited: true), "starts after the bounded wait")
        XCTAssertFalse(start(modal: true, waited: true))
        XCTAssertTrue(start(seen: true, replay: true, empty: false), "a replay ignores seen and the chat")
        XCTAssertFalse(start(seen: true, replay: true, modal: true))
        XCTAssertTrue(TourGate.canWaitForFrames(tourSeen: false, replayRequested: false, modalShowing: false, chatIsEmpty: true))
        XCTAssertFalse(TourGate.canWaitForFrames(tourSeen: true, replayRequested: false, modalShowing: false, chatIsEmpty: true))
    }

    // MARK: Tooltip placement

    private let screen = CGSize(width: 390, height: 844)

    func testCardGoesBelowATopTargetAndAboveABottomTarget() {
        let top = CGRect(x: 16, y: 56, width: 44, height: 44)
        let below = TourPlacement.compute(target: top, container: screen, cardHeight: 160, topInset: 47, bottomInset: 34)
        XCTAssertTrue(below.below)
        XCTAssertGreaterThanOrEqual(below.top, top.maxY + TourPlacement.holePadding)

        let bottom = CGRect(x: 12, y: 760, width: 366, height: 52)
        let above = TourPlacement.compute(target: bottom, container: screen, cardHeight: 160, topInset: 47, bottomInset: 34)
        XCTAssertFalse(above.below)
        XCTAssertLessThanOrEqual(above.top + 160, bottom.minY - TourPlacement.holePadding)
    }

    func testCardStaysInsideTheMarginsAndTheArrowFollowsTheTarget() {
        let edge = CGRect(x: 8, y: 56, width: 40, height: 44)
        let placement = TourPlacement.compute(target: edge, container: screen, cardHeight: 150, topInset: 47, bottomInset: 34)
        XCTAssertEqual(placement.left, TourPlacement.margin)
        XCTAssertEqual(placement.width, 358)
        // The target is 12pt in from the card's edge, closer than the arrow's minimum inset (20pt).
        XCTAssertEqual(placement.arrowX ?? -1, TourPlacement.arrowEdgeInset + TourPlacement.arrowWidth / 2, accuracy: 0.5)

        let middle = CGRect(x: 150, y: 56, width: 40, height: 44)
        let middlePlacement = TourPlacement.compute(target: middle, container: screen, cardHeight: 150, topInset: 47, bottomInset: 34)
        XCTAssertEqual(middlePlacement.arrowX ?? -1, middle.midX - middlePlacement.left, accuracy: 0.5)

        let right = CGRect(x: 340, y: 56, width: 40, height: 44)
        let rightPlacement = TourPlacement.compute(target: right, container: screen, cardHeight: 150, topInset: 47, bottomInset: 34)
        XCTAssertEqual(rightPlacement.left + rightPlacement.width, screen.width - TourPlacement.margin)
        XCTAssertLessThanOrEqual(rightPlacement.arrowX ?? 0, rightPlacement.width - TourPlacement.arrowEdgeInset - TourPlacement.arrowWidth / 2)
    }

    func testCardWidthIsCappedOnAWideScreen() {
        let placement = TourPlacement.compute(
            target: CGRect(x: 600, y: 60, width: 40, height: 44),
            container: CGSize(width: 1000, height: 700), cardHeight: 120, topInset: 20, bottomInset: 20
        )
        XCTAssertEqual(placement.width, TourPlacement.maxCardWidth)
    }

    func testAnUnknownTargetCentresTheCardWithoutAnArrow() {
        let placement = TourPlacement.compute(target: nil, container: screen, cardHeight: 200, topInset: 47, bottomInset: 34)
        XCTAssertNil(placement.arrowX)
        XCTAssertEqual(placement.left + placement.width / 2, screen.width / 2, accuracy: 0.5)
        XCTAssertEqual(placement.top, (screen.height - 200) / 2, accuracy: 0.5)
    }

    func testPlacementNeverTrapsOnDegenerateInput() {
        let tiny = CGSize(width: 20, height: 40)
        let placement = TourPlacement.compute(
            target: CGRect(x: 5, y: 5, width: 10, height: 10), container: tiny, cardHeight: 0, topInset: 0, bottomInset: 0
        )
        XCTAssertGreaterThanOrEqual(placement.width, 0)
        let tall = TourPlacement.compute(
            target: CGRect(x: 100, y: 700, width: 40, height: 44), container: screen, cardHeight: 2000, topInset: 47, bottomInset: 34
        )
        XCTAssertEqual(tall.top, 47 + TourPlacement.margin, "the top bound wins when the card cannot fit")
    }

    func testOnlyUsableFramesGetACutout() {
        XCTAssertTrue(TourPlacement.isUsable(CGRect(x: 10, y: 10, width: 40, height: 44), in: screen))
        XCTAssertFalse(TourPlacement.isUsable(nil, in: screen))
        XCTAssertFalse(TourPlacement.isUsable(.zero, in: screen))
        XCTAssertFalse(TourPlacement.isUsable(CGRect(x: 10, y: 10, width: 0, height: 44), in: screen))
        XCTAssertFalse(TourPlacement.isUsable(CGRect(x: 900, y: 10, width: 40, height: 44), in: screen))
        XCTAssertFalse(TourPlacement.isUsable(CGRect(x: CGFloat.nan, y: 10, width: 40, height: 44), in: screen))
    }

    func testTargetsStoreIgnoresRepeatsAndReportsKnownFrames() {
        let store = TourTargets()
        XCTAssertFalse(store.isKnown(.history))
        let first = CGRect(x: 0, y: 0, width: 44, height: 44)
        store.update(.history, frame: first)
        XCTAssertTrue(store.isKnown(.history))
        store.update(.history, frame: CGRect(x: 0, y: 0, width: 44, height: 44))
        XCTAssertEqual(store.frame(for: .history), first)
        let moved = CGRect(x: 8, y: 4, width: 44, height: 44)
        store.update(.history, frame: moved)
        XCTAssertEqual(store.frame(for: .history), moved)
        store.clear(.history)
        XCTAssertNil(store.frame(for: .history))
        XCTAssertFalse(store.isKnown(.history))
        XCTAssertFalse(store.isKnown(.input))
        store.update(.input, frame: .zero)
        XCTAssertFalse(store.isKnown(.input), "an empty frame is not a frame")
    }

    // MARK: Tour in layouts without every target (BITB-428)

    func testTourFlowWalksOnlyTheStepsItWasGiven() {
        var flow = TourFlow(steps: [.history, .input])
        XCTAssertEqual(flow.stepCount, 2)
        XCTAssertEqual(flow.step, .history)
        flow.next()
        XCTAssertEqual(flow.step, .input)
        XCTAssertTrue(flow.isLastStep)
        flow.next()
        XCTAssertEqual(flow.outcome, .completed)
    }

    func testTourFlowWithNoStepsFallsBackToAllFour() {
        let flow = TourFlow(steps: [])
        XCTAssertEqual(flow.stepCount, 4)
        XCTAssertEqual(flow.step, .history)
    }

    func testAvailableStepsKeepTheCanonicalOrderAndDropUnknownTargets() {
        XCTAssertEqual(TourGate.availableSteps(known: [.input, .history]), [.history, .input])
        XCTAssertEqual(
            TourGate.availableSteps(known: [.language, .bibleVersion, .input, .history]),
            [.history, .bibleVersion, .language, .input]
        )
        XCTAssertEqual(TourGate.availableSteps(known: []), TourTarget.allCases)
    }

    func testClearAllForgetsEveryFrame() {
        let targets = TourTargets()
        targets.update(.history, frame: CGRect(x: 0, y: 0, width: 40, height: 40))
        targets.update(.input, frame: CGRect(x: 0, y: 500, width: 300, height: 50))
        XCTAssertTrue(targets.isKnown(.history))
        targets.clearAll()
        XCTAssertFalse(targets.isKnown(.history))
        XCTAssertFalse(targets.isKnown(.input))
        XCTAssertNil(targets.frame(for: .history))
    }

    // MARK: Strings and links

    func testOverlayStringsResolveInEveryLanguage() {
        LocalizedBundle.shared.select("en")
        let englishSkip = L10n.tourSkip
        let englishIntro = L10n.aboutIntroTitle
        for code in allLanguages {
            LocalizedBundle.shared.select(code)
            if code != "en" {
                // These two strings are translated differently from English in all ten other languages.
                XCTAssertNotEqual(L10n.tourSkip, englishSkip, code)
                XCTAssertNotEqual(L10n.aboutIntroTitle, englishIntro, code)
            }
            XCTAssertFalse(L10n.aboutIntroTitle.isEmpty, code)
            XCTAssertFalse(L10n.whatsNewTitle.isEmpty, code)
            XCTAssertFalse(TourText.title(for: .input).isEmpty, code)
            XCTAssertTrue(L10n.tourStepIndicator(2, of: 4).contains("2"), code)
            XCTAssertTrue(L10n.tourStepIndicator(2, of: 4).contains("4"), code)
        }
        LocalizedBundle.shared.select("en")
        XCTAssertEqual(L10n.tourStepIndicator(1, of: 4), "Step 1 of 4")
    }

    func testChangelogAndAboutLinksUseTheLocaleAndTheConfiguredBase() {
        let base = TestSupport.makeURL(path: "/app")
        XCTAssertEqual(LegalLinks.url(for: .changelog, languageCode: "de", base: base)?.path, "/app/de/changelog")
        XCTAssertEqual(LegalLinks.url(for: .about, languageCode: "xx", base: base)?.path, "/app/en/about")
        XCTAssertNil(LegalLinks.url(for: .changelog, languageCode: "en", base: nil))
    }
}
