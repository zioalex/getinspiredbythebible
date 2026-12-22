import Foundation

/// The small count on the header's related-verses button (BITB-437): hidden at zero, capped at
/// 99+, and named for VoiceOver with the count.
enum VersesBadge {
    static let maximumShown = 99

    /// The badge text for `count` verses, or nil when there is nothing to show.
    static func text(for count: Int) -> String? {
        if count <= 0 {
            return nil
        }
        return count > maximumShown ? "\(maximumShown)+" : String(count)
    }

    /// The button's accessibility label: the base label, plus the count when there is one.
    static func accessibilityLabel(base: String, count: Int) -> String {
        if count <= 0 {
            return base
        }
        return base + ", " + String(count)
    }
}
