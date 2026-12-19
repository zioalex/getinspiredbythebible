import Foundation
import CoreGraphics

/// A button in the chat header's trailing group.
enum HeaderButton: Hashable {
    case relatedVerses
    case bibleVersion
    case language
    case newChat
}

/// The trailing header buttons, in order (BITB-446). They all sit in ONE toolbar item so iOS cannot
/// fold some of them into an inert "..." overflow on a narrow iPhone.
enum HeaderButtons {
    /// 4 x 40 plus the 44pt history button and the title fit a 375pt wide iPhone.
    static let buttonWidth: CGFloat = 40
    static let buttonHeight: CGFloat = 44

    /// Related verses first (only once there are some), then Bible version, language, new chat.
    static func trailing(hasRelatedVerses: Bool) -> [HeaderButton] {
        var buttons: [HeaderButton] = []
        if hasRelatedVerses {
            buttons.append(.relatedVerses)
        }
        buttons.append(contentsOf: [.bibleVersion, .language, .newChat])
        return buttons
    }
}
