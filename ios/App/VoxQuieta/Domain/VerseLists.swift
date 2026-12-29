import Foundation
import VoxQuietaCore

/// The two lists behind the verses panel (BITB-429 P3), mirroring Android `VersesPanel.kt`.
///
/// Deliberate difference from Android (BITB-087, the no-regex rule): "Cited" is the server's
/// structured `resolved_verses` of the conversation's assistant replies, never a scan of the
/// answer text on the phone. "All Related" is `scripture_context.verses` plus the cited ones.
/// Both are de-duplicated by book, chapter and verse and keep the order of first appearance.
struct VersesPanelLists: Equatable {
    var cited: [Verse]
    var allRelated: [Verse]

    static let empty = VersesPanelLists(cited: [], allRelated: [])

    /// Re-derives both lists from the messages, so a reloaded conversation shows the same panel
    /// as a live one. A message saved before these fields existed contributes nothing.
    static func derive(from messages: [ChatMessage]) -> VersesPanelLists {
        var cited: [Verse] = []
        var related: [Verse] = []
        for message in messages where message.role == .assistant && message.kind == .normal {
            cited.append(contentsOf: message.resolvedVerses)
            related.append(contentsOf: message.contextVerses)
            related.append(contentsOf: message.resolvedVerses)
        }
        return VersesPanelLists(cited: VerseList.unique(cited), allRelated: VerseList.unique(related))
    }
}

extension ChatMessage {
    /// The verses shown as cards under a finished answer: the cited ones the server sent with text
    /// (BITB-550). Placeholder texts are left out.
    var verseCards: [Verse] {
        guard role == .assistant, kind == .normal, !isStreaming else { return [] }
        return VerseList.unique(resolvedVerses).filter { !VerseList.isPlaceholder($0.text) }
    }
}

enum VerseList {
    /// Identity of a verse for de-duplication (the English book name is stable across languages).
    static func key(_ verse: Verse) -> String {
        return verse.book.lowercased() + "|" + String(verse.chapter) + "|" + String(verse.verse)
    }

    /// Drops repeated verses, keeping the first of each.
    static func unique(_ verses: [Verse]) -> [Verse] {
        var seen = Set<String>()
        var result: [Verse] = []
        for verse in verses {
            if seen.insert(key(verse)).inserted {
                result.append(verse)
            }
        }
        return result
    }

    /// True for empty text and for text made only of whitespace, punctuation, symbols or
    /// underscores (the backend's placeholder verse data such as slashes). Mirrors Android
    /// `isPlaceholderVerseText`; written with character sets so no pattern matching is involved.
    static func isPlaceholder(_ text: String?) -> Bool {
        guard let text = text else { return true }
        let ignorable = CharacterSet.whitespacesAndNewlines
            .union(.punctuationCharacters)
            .union(.symbols)
            .union(CharacterSet(charactersIn: "_"))
        for scalar in text.unicodeScalars {
            if !ignorable.contains(scalar) {
                return false
            }
        }
        return true
    }
}
