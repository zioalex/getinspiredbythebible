import CoreGraphics
import Foundation

/// The horizontal size class as the layout rule sees it. SwiftUI's own type is mapped to this by the
/// view, so the rule stays a pure function that unit tests can drive (BITB-428).
enum SizeClassHint: Equatable {
    case compact
    case regular
    /// No size class known (not yet read).
    case unknown
}

/// How much of the three-pane layout the window has room for.
enum LayoutMode: Equatable {
    /// Today's single-screen iPhone layout: chat only, history and reader in sheets.
    case compact
    /// Sidebar and chat; the reader is a sheet.
    case medium
    /// Sidebar, chat and the verse reader pane.
    case wide
}

/// The three panes, in logical (leading to trailing) order, which is also the VoiceOver order.
enum Pane: Int, CaseIterable, Identifiable {
    case sidebar
    case chat
    case reader

    var id: Int { rawValue }
}

/// Widths of the visible panes. `chat` takes what the others leave; a nil pane is not shown.
struct PaneWidths: Equatable {
    let sidebar: CGFloat?
    let chat: CGFloat
    let reader: CGFloat?
}

/// The layout rule (BITB-428). The layout follows the width of the window, never the device, so
/// Split View, Slide Over and Stage Manager re-flow for free. No device idiom is read anywhere.
///
/// Thresholds: 600 pt is the narrowest window that fits a 260 pt sidebar beside a usable chat.
/// 1060 pt sits between the widest portrait iPad window (1024 to 1032 pt, 12.9 and 13 inch) and the
/// narrowest current landscape one (1080 pt, the 10.2 inch iPad); only the 9.7 inch iPad in
/// landscape (1024 pt) therefore gets the medium layout: three panes would leave the chat too
/// narrow there. At an accessibility text size the thresholds grow, because the same text needs
/// more room.
enum AdaptiveLayout {
    static let mediumMinWidth: CGFloat = 600
    static let wideMinWidth: CGFloat = 1060
    static let mediumMinWidthAccessibility: CGFloat = 700
    static let wideMinWidthAccessibility: CGFloat = 1280
    /// Width of the line between two panes (same as `Theme.hairline`).
    static let dividerWidth: CGFloat = 0.5

    static func mode(width: CGFloat, sizeClass: SizeClassHint, isAccessibilityTextSize: Bool) -> LayoutMode {
        if sizeClass == .compact { return .compact }
        // The first frame reports no width yet: a regular class gets the medium layout so the
        // screen does not flash the iPhone layout, anything else stays compact.
        if width <= 0 {
            return sizeClass == .regular ? .medium : .compact
        }
        let mediumMin = isAccessibilityTextSize ? mediumMinWidthAccessibility : mediumMinWidth
        let wideMin = isAccessibilityTextSize ? wideMinWidthAccessibility : wideMinWidth
        if width < mediumMin { return .compact }
        if width >= wideMin { return .wide }
        return .medium
    }

    /// The visible panes in logical order. A right-to-left layout mirrors them with no extra code.
    static func panes(for mode: LayoutMode, sidebarVisible: Bool) -> [Pane] {
        switch mode {
        case .compact:
            return [.chat]
        case .medium:
            return sidebarVisible ? [.sidebar, .chat] : [.chat]
        case .wide:
            return sidebarVisible ? [.sidebar, .chat, .reader] : [.chat, .reader]
        }
    }

    static func widths(
        for mode: LayoutMode,
        totalWidth: CGFloat,
        sidebarVisible: Bool,
        isAccessibilityTextSize: Bool
    ) -> PaneWidths {
        let visible = panes(for: mode, sidebarVisible: sidebarVisible)
        var sidebar: CGFloat?
        var reader: CGFloat?
        if visible.contains(.sidebar) {
            let range: (CGFloat, CGFloat) = isAccessibilityTextSize ? (300, 380) : (260, 340)
            sidebar = clamp(totalWidth * 0.26, range.0, range.1)
        }
        if visible.contains(.reader) {
            let range: (CGFloat, CGFloat) = isAccessibilityTextSize ? (360, 460) : (320, 420)
            reader = clamp(totalWidth * 0.30, range.0, range.1)
        }
        let dividers = CGFloat(max(visible.count - 1, 0)) * dividerWidth
        let chat = totalWidth - (sidebar ?? 0) - (reader ?? 0) - dividers
        return PaneWidths(sidebar: sidebar, chat: chat, reader: reader)
    }

    /// VoiceOver reads the sidebar, then the chat, then the reader (higher first).
    static func sortPriority(_ pane: Pane) -> Double {
        switch pane {
        case .sidebar: return 3
        case .chat: return 2
        case .reader: return 1
        }
    }

    private static func clamp(_ value: CGFloat, _ low: CGFloat, _ high: CGFloat) -> CGFloat {
        return min(max(value, low), high)
    }
}

/// Where a tapped verse opens.
enum VerseDestination: Equatable {
    case pane
    case sheet
}

enum VerseRouting {
    /// The reader pane in the wide layout, a sheet everywhere else.
    static func destination(for mode: LayoutMode) -> VerseDestination {
        return mode == .wide ? .pane : .sheet
    }
}

/// What happens to an open verse sheet when the layout changes.
struct ReaderReflow: Equatable {
    /// The sheet target to keep presenting (nil when the sheet closes).
    let sheetTarget: VerseTarget?
    /// True when the sheet's chapter moves into the reader pane.
    let movesSheetToPane: Bool
}

enum ReaderPlacement {
    /// Entering the wide layout with a sheet open moves its chapter into the pane; every other
    /// change leaves the sheet alone.
    static func reflow(to mode: LayoutMode, sheetTarget: VerseTarget?) -> ReaderReflow {
        if mode == .wide, sheetTarget != nil {
            return ReaderReflow(sheetTarget: nil, movesSheetToPane: true)
        }
        return ReaderReflow(sheetTarget: sheetTarget, movesSheetToPane: false)
    }
}

/// What the Return key does in the message field (hardware keyboard).
enum ReturnKeyAction: Equatable {
    case send
    case newline
    /// Nothing is sent and no line break is inserted (empty text, or a reply is streaming).
    case swallow
}

enum KeyboardInput {
    /// Shift+Return inserts a line break; Return sends when sending is possible.
    static func returnAction(shiftHeld: Bool, canSend: Bool, isStreaming: Bool) -> ReturnKeyAction {
        if shiftHeld { return .newline }
        if canSend && !isStreaming { return .send }
        return .swallow
    }

    /// Sending closes the on-screen keyboard so the reply is readable, as Android does (BITB-546).
    /// A hardware Return keeps the focus: no keyboard covers the screen and the next question
    /// can be typed straight away.
    static func dismissesKeyboard(after source: SendSource) -> Bool {
        return source != .hardwareReturn
    }
}

/// How a message was sent.
enum SendSource {
    case button
    case submit
    case hardwareReturn
}
