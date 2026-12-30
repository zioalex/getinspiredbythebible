/// Which part of the conversation the chat list builds (BITB-558). The list is a plain `VStack`, so
/// every row has its real height; only the newest messages are in it, and older ones are added a
/// page at a time when the reader scrolls up.
struct MessageWindow: Equatable {
    static let pageSize = 10

    /// The oldest message in the list. Nil, or a message of another conversation, means "the newest
    /// page": a new chat or another conversation resets the window by itself.
    private(set) var firstId: String?

    /// The index in `ids` where the list starts.
    func start(in ids: [String]) -> Int {
        if let firstId = firstId, let index = ids.firstIndex(of: firstId) {
            return index
        }
        return max(0, ids.count - MessageWindow.pageSize)
    }

    /// Holds the start where it is, so messages appended later never push out what is being read.
    mutating func pin(_ ids: [String]) {
        let index = start(in: ids)
        firstId = ids.indices.contains(index) ? ids[index] : nil
    }

    /// Adds one page of older messages; false when there is none.
    mutating func loadEarlier(_ ids: [String]) -> Bool {
        let index = start(in: ids)
        guard index > 0 else { return false }
        firstId = ids[max(0, index - MessageWindow.pageSize)]
        return true
    }
}
