import XCTest
@testable import VoxQuieta

/// The adaptive layout rule (BITB-428): which of the compact, medium and wide layouts a window
/// gets, which panes show, how wide they are, where a verse opens and what Return does.
final class AdaptiveLayoutTests: XCTestCase {
    private func mode(_ width: CGFloat, _ sizeClass: SizeClassHint, ax: Bool = false) -> LayoutMode {
        return AdaptiveLayout.mode(width: width, sizeClass: sizeClass, isAccessibilityTextSize: ax)
    }

    // MARK: Mode

    func testModeTableForCommonWindows() {
        // iPhone and narrow windows.
        XCTAssertEqual(mode(393, .compact), .compact)
        XCTAssertEqual(mode(320, .compact), .compact)
        XCTAssertEqual(mode(590, .compact), .compact)
        XCTAssertEqual(mode(560, .regular), .compact)
        // iPad portrait and Split View halves.
        XCTAssertEqual(mode(678, .regular), .medium)
        XCTAssertEqual(mode(744, .regular), .medium)
        XCTAssertEqual(mode(820, .regular), .medium)
        XCTAssertEqual(mode(834, .regular), .medium)
        XCTAssertEqual(mode(1024, .regular), .medium)
        XCTAssertEqual(mode(1032, .regular), .medium)
        // iPad landscape.
        XCTAssertEqual(mode(1080, .regular), .wide)
        XCTAssertEqual(mode(1133, .regular), .wide)
        XCTAssertEqual(mode(1194, .regular), .wide)
        XCTAssertEqual(mode(1366, .regular), .wide)
    }

    func testAnUnknownSizeClassFollowsTheWidthAlone() {
        XCTAssertEqual(mode(1100, .unknown), .wide)
        XCTAssertEqual(mode(500, .unknown), .compact)
        XCTAssertEqual(mode(800, .unknown), .medium)
    }

    func testThresholdsAreInclusiveAtTheLowerEdge() {
        XCTAssertEqual(mode(599, .regular), .compact)
        XCTAssertEqual(mode(600, .regular), .medium)
        XCTAssertEqual(mode(1059, .regular), .medium)
        XCTAssertEqual(mode(1060, .regular), .wide)
    }

    func testAccessibilityTextSizesNeedMoreRoom() {
        XCTAssertEqual(mode(1194, .regular, ax: true), .medium)
        XCTAssertEqual(mode(1366, .regular, ax: true), .wide)
        XCTAssertEqual(mode(650, .regular, ax: true), .compact)
        XCTAssertEqual(mode(700, .regular, ax: true), .medium)
        XCTAssertEqual(mode(1279, .regular, ax: true), .medium)
        XCTAssertEqual(mode(1280, .regular, ax: true), .wide)
    }

    func testTheFirstFrameWithNoWidthYet() {
        XCTAssertEqual(mode(0, .regular), .medium)
        XCTAssertEqual(mode(0, .compact), .compact)
        XCTAssertEqual(mode(0, .unknown), .compact)
    }

    func testACompactSizeClassAlwaysWinsOverWidth() {
        XCTAssertEqual(mode(1366, .compact), .compact)
    }

    // MARK: Panes and widths

    func testPanesPerMode() {
        XCTAssertEqual(AdaptiveLayout.panes(for: .compact, sidebarVisible: true), [.chat])
        XCTAssertEqual(AdaptiveLayout.panes(for: .compact, sidebarVisible: false), [.chat])
        XCTAssertEqual(AdaptiveLayout.panes(for: .medium, sidebarVisible: true), [.sidebar, .chat])
        XCTAssertEqual(AdaptiveLayout.panes(for: .medium, sidebarVisible: false), [.chat])
        XCTAssertEqual(AdaptiveLayout.panes(for: .wide, sidebarVisible: true), [.sidebar, .chat, .reader])
        XCTAssertEqual(AdaptiveLayout.panes(for: .wide, sidebarVisible: false), [.chat, .reader])
    }

    func testSortPrioritiesReadSidebarThenChatThenReader() {
        XCTAssertGreaterThan(AdaptiveLayout.sortPriority(.sidebar), AdaptiveLayout.sortPriority(.chat))
        XCTAssertGreaterThan(AdaptiveLayout.sortPriority(.chat), AdaptiveLayout.sortPriority(.reader))
    }

    func testWidthsAddUpToTheWindowInEveryCase() {
        let cases: [(LayoutMode, CGFloat, Bool)] = [
            (.compact, 393, false), (.medium, 600, false), (.medium, 744, false), (.medium, 1059, false),
            (.wide, 1060, false), (.wide, 1194, false), (.wide, 1366, false),
            (.medium, 700, true), (.wide, 1280, true), (.wide, 1366, true),
        ]
        for (layout, width, ax) in cases {
            for sidebar in [true, false] {
                let widths = AdaptiveLayout.widths(
                    for: layout, totalWidth: width, sidebarVisible: sidebar, isAccessibilityTextSize: ax
                )
                let panes = AdaptiveLayout.panes(for: layout, sidebarVisible: sidebar)
                let dividers = CGFloat(panes.count - 1) * AdaptiveLayout.dividerWidth
                let sum = (widths.sidebar ?? 0) + widths.chat + (widths.reader ?? 0) + dividers
                XCTAssertEqual(sum, width, accuracy: 0.001, "\(layout) \(width) sidebar=\(sidebar) ax=\(ax)")
                XCTAssertGreaterThanOrEqual(widths.chat, layout == .compact ? 0 : 320, "\(layout) \(width) ax=\(ax)")
            }
        }
    }

    func testPaneWidthClamps() {
        let at1060 = AdaptiveLayout.widths(for: .wide, totalWidth: 1060, sidebarVisible: true, isAccessibilityTextSize: false)
        XCTAssertEqual(at1060.sidebar!, 275.6, accuracy: 0.001)
        XCTAssertEqual(at1060.reader!, 320, accuracy: 0.001)
        let at1194 = AdaptiveLayout.widths(for: .wide, totalWidth: 1194, sidebarVisible: true, isAccessibilityTextSize: false)
        XCTAssertEqual(at1194.sidebar!, 310.44, accuracy: 0.001)
        XCTAssertEqual(at1194.reader!, 358.2, accuracy: 0.001)
        let at1366 = AdaptiveLayout.widths(for: .wide, totalWidth: 1366, sidebarVisible: true, isAccessibilityTextSize: false)
        XCTAssertEqual(at1366.sidebar!, 340, accuracy: 0.001)
        XCTAssertEqual(at1366.reader!, 409.8, accuracy: 0.001)
        let at600 = AdaptiveLayout.widths(for: .medium, totalWidth: 600, sidebarVisible: true, isAccessibilityTextSize: false)
        XCTAssertEqual(at600.sidebar!, 260, accuracy: 0.001)
        let ax = AdaptiveLayout.widths(for: .medium, totalWidth: 700, sidebarVisible: true, isAccessibilityTextSize: true)
        XCTAssertEqual(ax.sidebar!, 300, accuracy: 0.001)
    }

    func testHiddenAndAbsentPanesHaveNoWidth() {
        let compact = AdaptiveLayout.widths(for: .compact, totalWidth: 393, sidebarVisible: true, isAccessibilityTextSize: false)
        XCTAssertNil(compact.sidebar)
        XCTAssertNil(compact.reader)
        XCTAssertEqual(compact.chat, 393, accuracy: 0.001)
        let hidden = AdaptiveLayout.widths(for: .medium, totalWidth: 800, sidebarVisible: false, isAccessibilityTextSize: false)
        XCTAssertNil(hidden.sidebar)
        XCTAssertNil(hidden.reader)
        let medium = AdaptiveLayout.widths(for: .medium, totalWidth: 800, sidebarVisible: true, isAccessibilityTextSize: false)
        XCTAssertNotNil(medium.sidebar)
        XCTAssertNil(medium.reader)
    }

    // MARK: Verse routing

    private let target = VerseTarget(book: "John", chapter: 3, verse: 16, verseEnd: nil, title: "John 3:16")

    func testVersesOpenInThePaneOnlyInTheWideLayout() {
        XCTAssertEqual(VerseRouting.destination(for: .wide), .pane)
        XCTAssertEqual(VerseRouting.destination(for: .medium), .sheet)
        XCTAssertEqual(VerseRouting.destination(for: .compact), .sheet)
    }

    func testAnOpenSheetMovesIntoThePaneWhenTheWindowGetsWide() {
        let toWide = ReaderPlacement.reflow(to: .wide, sheetTarget: target)
        XCTAssertNil(toWide.sheetTarget)
        XCTAssertTrue(toWide.movesSheetToPane)
        let toMedium = ReaderPlacement.reflow(to: .medium, sheetTarget: target)
        XCTAssertEqual(toMedium.sheetTarget, target)
        XCTAssertFalse(toMedium.movesSheetToPane)
        let wideWithoutSheet = ReaderPlacement.reflow(to: .wide, sheetTarget: nil)
        XCTAssertNil(wideWithoutSheet.sheetTarget)
        XCTAssertFalse(wideWithoutSheet.movesSheetToPane)
        XCTAssertEqual(ReaderPlacement.reflow(to: .compact, sheetTarget: target).sheetTarget, target)
    }

    // MARK: Return key

    func testReturnKeyActionForEveryCombination() {
        for shift in [true, false] {
            for canSend in [true, false] {
                for streaming in [true, false] {
                    let action = KeyboardInput.returnAction(shiftHeld: shift, canSend: canSend, isStreaming: streaming)
                    if shift {
                        XCTAssertEqual(action, .newline)
                    } else if canSend && !streaming {
                        XCTAssertEqual(action, .send)
                    } else {
                        XCTAssertEqual(action, .swallow)
                    }
                }
            }
        }
    }
}

/// BITB-546: the keyboard closes after sending from the screen, not after a hardware Return.
final class KeyboardDismissalTests: XCTestCase {
    func testSendingFromTheScreenClosesTheKeyboard() {
        XCTAssertTrue(KeyboardInput.dismissesKeyboard(after: .button))
        XCTAssertTrue(KeyboardInput.dismissesKeyboard(after: .submit))
        XCTAssertFalse(KeyboardInput.dismissesKeyboard(after: .hardwareReturn))
    }
}
