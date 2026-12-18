import Foundation

/// Result of parsing one SSE line.
public enum SSELineResult: Equatable, Sendable {
    /// Not a `data:` line, malformed JSON, or an unknown event type: ignored.
    case skip
    /// The `[DONE]` sentinel.
    case done
    case event(StreamEvent)
}

/// Parses the backend's `POST /api/v1/chat/stream` Server-Sent Events.
/// Mirrors Android `EventSourceParser.kt`: `data:` prefix, `[DONE]` sentinel, `type`
/// discriminator, lenient about unknown keys and malformed payloads (never throws on a bad
/// payload; the backend adds optional fields over time on purpose).
public enum SSEParser {
    /// Parses a single line.
    public static func parse(line: String) -> SSELineResult {
        guard line.hasPrefix("data:") else { return .skip }
        let payload = String(line.dropFirst(5)).trimmingCharacters(in: .whitespacesAndNewlines)
        if payload == "[DONE]" { return .done }
        guard let data = payload.data(using: .utf8),
              let raw = try? JSONDecoder().decode(RawChunk.self, from: data)
        else {
            return .skip
        }
        return map(raw)
    }

    /// Synchronous helper for tests and offline use. Stops at `[DONE]` or a `done` content chunk.
    public static func parse(lines: [String]) -> [StreamEvent] {
        var events: [StreamEvent] = []
        for line in lines {
            switch parse(line: line) {
            case .skip:
                continue
            case .done:
                return events
            case .event(let event):
                events.append(event)
                if event.endsStream {
                    return events
                }
            }
        }
        return events
    }

    /// Streaming variant: feed it `URLSession.bytes(for:).lines`. The sequence ends at
    /// `[DONE]`, at a `done` content chunk, or when the line sequence ends. It rethrows errors
    /// of the underlying sequence (network failures) but never throws on a bad payload.
    /// No Sendable requirement: lines are pulled directly by the consumer's iterator.
    public static func events<S: AsyncSequence>(from lines: S) -> SSEEventSequence<S> where S.Element == String {
        return SSEEventSequence(lines)
    }

    private static func map(_ raw: RawChunk) -> SSELineResult {
        // A present, non-null, non-string `type` is unknown: skip it (Android parity).
        if raw.typeIsInvalid { return .skip }
        switch raw.type ?? "" {
        case "metadata":
            return .event(.metadata(StreamMetadata(
                messageId: raw.messageId ?? "",
                model: raw.model ?? "",
                detectedTranslation: raw.detectedTranslation ?? "",
                languageSuggestion: raw.languageSuggestion,
                verses: raw.scriptureVerses
            )))
        case "completion":
            return .event(.completion(StreamCompletion(
                versesCited: raw.versesCited,
                resolvedVerses: raw.resolvedVerses,
                correctedMessage: raw.correctedMessage,
                corrections: raw.corrections,
                followUps: raw.followUps,
                citations: raw.citations
            )))
        case "crisis_resources":
            // A missing or malformed payload still yields a card: the client told the server it
            // renders the card, so the server sent no text fallback and dropping the event would
            // leave the person with no helpline at all. An empty card shows the fallback
            // emergency hint. The reply that follows renders as usual.
            return .event(.crisisResources(raw.resources ?? CrisisResources()))
        case "error":
            return .event(.error(StreamError(
                message: raw.errorText ?? "",
                code: raw.errorCode ?? "",
                partial: raw.partial,
                messageId: raw.messageId ?? ""
            )))
        case "content", "":
            return .event(.content(StreamContent(
                text: raw.content ?? "",
                done: raw.done ?? false,
                verses: raw.verses
            )))
        default:
            // Unknown type: skip to stay forward-compatible.
            return .skip
        }
    }
}

/// Lazily maps a sequence of SSE lines to stream events.
public struct SSEEventSequence<Base: AsyncSequence>: AsyncSequence where Base.Element == String {
    public typealias Element = StreamEvent

    private let base: Base

    public init(_ base: Base) {
        self.base = base
    }

    public struct AsyncIterator: AsyncIteratorProtocol {
        var inner: Base.AsyncIterator
        var finished = false

        public mutating func next() async throws -> StreamEvent? {
            if finished { return nil }
            while let line = try await inner.next() {
                switch SSEParser.parse(line: line) {
                case .skip:
                    continue
                case .done:
                    finished = true
                    return nil
                case .event(let event):
                    if event.endsStream {
                        finished = true
                    }
                    return event
                }
            }
            finished = true
            return nil
        }
    }

    public func makeAsyncIterator() -> AsyncIterator {
        return AsyncIterator(inner: base.makeAsyncIterator())
    }
}

/// Lenient superset of every SSE payload shape. Every field is optional on the wire.
struct RawChunk: Decodable {
    var type: String?
    var typeIsInvalid: Bool
    var content: String?
    var done: Bool?
    var verses: [Verse]
    var messageId: String?
    var model: String?
    var detectedTranslation: String?
    var languageSuggestion: String?
    var scriptureVerses: [Verse]
    var versesCited: [String]
    var resolvedVerses: [Verse]
    var correctedMessage: String?
    var corrections: [Correction]
    var followUps: [String]
    var citations: [CitationSpan]?
    var resources: CrisisResources?
    var errorText: String?
    var errorCode: String?
    var partial: Bool

    enum CodingKeys: String, CodingKey {
        case type, content, done, verses, model, resources, corrections, citations, partial, error
        case messageId = "message_id"
        case detectedTranslation = "detected_translation"
        case languageSuggestion = "language_suggestion"
        case scriptureContext = "scripture_context"
        case versesCited = "verses_cited"
        case resolvedVerses = "resolved_verses"
        case correctedMessage = "corrected_message"
        case followUps = "follow_ups"
        case errorCode = "error_code"
    }

    private struct ScriptureContext: Decodable {
        let verses: [Verse]

        enum Keys: String, CodingKey {
            case verses
        }

        init(from decoder: Decoder) throws {
            let c = try decoder.container(keyedBy: Keys.self)
            verses = c.lossyArray(Verse.self, .verses) ?? []
        }
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        type = c.lenient(String.self, .type)
        let typePresent = c.contains(.type)
        let typeIsNull = (try? c.decodeNil(forKey: .type)) ?? false
        typeIsInvalid = typePresent && !typeIsNull && type == nil
        content = c.lenient(String.self, .content)
        done = c.lenient(Bool.self, .done)
        verses = c.lossyArray(Verse.self, .verses) ?? []
        messageId = c.lenient(String.self, .messageId)
        model = c.lenient(String.self, .model)
        detectedTranslation = c.lenient(String.self, .detectedTranslation)
        languageSuggestion = c.lenient(String.self, .languageSuggestion)
        scriptureVerses = c.lenient(ScriptureContext.self, .scriptureContext)?.verses ?? []
        versesCited = c.lossyArray(String.self, .versesCited) ?? []
        resolvedVerses = c.lossyArray(Verse.self, .resolvedVerses) ?? []
        correctedMessage = c.lenient(String.self, .correctedMessage)
        corrections = c.lossyArray(Correction.self, .corrections) ?? []
        followUps = c.lossyArray(String.self, .followUps) ?? []
        citations = c.lossyArray(CitationSpan.self, .citations)
        resources = c.lenient(CrisisResources.self, .resources)
        errorText = c.lenient(String.self, .error)
        errorCode = c.lenient(String.self, .errorCode)
        if let flag = c.lenient(Bool.self, .partial) {
            partial = flag
        } else if let text = c.lenient(String.self, .partial) {
            partial = (text == "true")
        } else {
            partial = false
        }
    }
}
