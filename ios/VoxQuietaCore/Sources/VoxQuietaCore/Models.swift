import Foundation

/// A Bible verse as returned by the backend. Mirrors Android `VerseDto` / `Verse`.
public struct Verse: Codable, Equatable, Sendable {
    public var book: String
    public var chapter: Int
    public var verse: Int
    public var text: String
    public var translation: String
    public var relevanceScore: Double
    public var localizedBook: String?

    public init(
        book: String,
        chapter: Int,
        verse: Int,
        text: String,
        translation: String = "kjv",
        relevanceScore: Double = 0,
        localizedBook: String? = nil
    ) {
        self.book = book
        self.chapter = chapter
        self.verse = verse
        self.text = text
        self.translation = translation
        self.relevanceScore = relevanceScore
        self.localizedBook = localizedBook
    }

    enum CodingKeys: String, CodingKey {
        case book, chapter, verse, text, translation
        case relevanceScore = "relevance_score"
        case localizedBook = "localized_book"
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        book = try c.decode(String.self, forKey: .book)
        chapter = try c.decode(Int.self, forKey: .chapter)
        verse = try c.decode(Int.self, forKey: .verse)
        text = try c.decode(String.self, forKey: .text)
        translation = c.lenient(String.self, .translation) ?? "kjv"
        relevanceScore = c.lenient(Double.self, .relevanceScore) ?? 0
        localizedBook = c.lenient(String.self, .localizedBook)
    }

    /// Human-readable reference, for example "John 3:16" (localized book name when known).
    public var reference: String {
        return "\(localizedBook ?? book) \(chapter):\(verse)"
    }
}

/// A scripture-fidelity correction reported in the completion event.
public struct Correction: Codable, Equatable, Sendable {
    public var reference: String
    public var reason: String

    public init(reference: String = "", reason: String = "") {
        self.reference = reference
        self.reason = reason
    }

    enum CodingKeys: String, CodingKey {
        case reference, reason
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        reference = c.lenient(String.self, .reference) ?? ""
        reason = c.lenient(String.self, .reason) ?? ""
    }
}

/// One server-emitted citation span from the completion event's `citations` array
/// (BITB-086: `api/utils/verse_parser.py` `extract_citation_spans`).
///
/// `text` is the exact substring of the message that is the verse reference and
/// `occurrence` is the zero-based index of that substring among the matching spans.
/// `start` / `end` are UTF-16 offsets; the renderer uses them when the message holds `text`
/// there and otherwise falls back to `text` + `occurrence` (BITB-422).
public struct CitationSpan: Codable, Equatable, Sendable {
    public var text: String
    public var start: Int?
    public var end: Int?
    public var occurrence: Int
    public var book: String
    public var chapter: Int
    public var verse: Int
    public var verseEnd: Int?

    public init(
        text: String,
        start: Int? = nil,
        end: Int? = nil,
        occurrence: Int = 0,
        book: String = "",
        chapter: Int = 0,
        verse: Int = 0,
        verseEnd: Int? = nil
    ) {
        self.text = text
        self.start = start
        self.end = end
        self.occurrence = occurrence
        self.book = book
        self.chapter = chapter
        self.verse = verse
        self.verseEnd = verseEnd
    }

    enum CodingKeys: String, CodingKey {
        case text, start, end, occurrence, book, chapter, verse
        case verseEnd = "verse_end"
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        text = try c.decode(String.self, forKey: .text)
        start = c.lenient(Int.self, .start)
        end = c.lenient(Int.self, .end)
        occurrence = c.lenient(Int.self, .occurrence) ?? 0
        book = c.lenient(String.self, .book) ?? ""
        chapter = c.lenient(Int.self, .chapter) ?? 0
        verse = c.lenient(Int.self, .verse) ?? 0
        verseEnd = c.lenient(Int.self, .verseEnd)
    }
}
