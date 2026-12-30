import CoreGraphics

/// Whether the app may still move the chat list by itself (BITB-558). After a send or when a chat
/// is opened it may, until the reply's top reaches the top of the screen or the user drags. Then
/// the list stays where it is until the next send or chat switch.
struct ReplyFollowRule: Equatable {
    /// How close to the screen's top counts as reached.
    static let tolerance: CGFloat = 2

    private(set) var userHasScrolled = false
    private(set) var replyTopReached = false

    mutating func restart() {
        userHasScrolled = false
        replyTopReached = false
    }

    mutating func userDragged() {
        userHasScrolled = true
    }

    /// `replyTop` is how far below the top of the screen the reply starts (negative: above it);
    /// nil when it is not a reply or has no size yet.
    mutating func shouldMove(replyTop: CGFloat?) -> Bool {
        guard !userHasScrolled, !replyTopReached else { return false }
        if let replyTop = replyTop, replyTop <= ReplyFollowRule.tolerance {
            replyTopReached = true
            return false
        }
        return true
    }
}
