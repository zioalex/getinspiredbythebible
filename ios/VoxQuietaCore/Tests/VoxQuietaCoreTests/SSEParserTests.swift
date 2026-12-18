import XCTest
@testable import VoxQuietaCore

final class SSEParserTests: XCTestCase {
    // Realistic lines, shaped like the backend's POST /api/v1/chat/stream output
    // (api/chat/service.py): metadata, content chunks, completion, then the sentinel.
    private let metadataLine = #"data: {"type":"metadata","message_id":"msg-123","provider":"claude","model":"test-model","detected_translation":"web","language_suggestion":"it","scripture_context":{"verses":[{"book":"John","chapter":3,"verse":16,"text":"For God so loved the world.","translation":"web","relevance_score":0.91,"localized_book":"Giovanni"},{"nope":true}]},"future_field":{"anything":[1,2,3]}}"#
    private let contentOne = #"data: {"type":"content","content":"God loved the world ","done":false}"#
    private let contentTwo = #"data: {"content":"(John 3:16).","done":false}"#
    private let completionLine = #"data: {"type":"completion","verses_cited":["John 3:16"],"resolved_verses":[{"book":"John","chapter":3,"verse":16,"text":"For God so loved the world.","translation":"web"}],"corrected_message":"God loved the world (John 3:16).","corrections":[{"reference":"John 3:16","reason":"text_mismatch"}],"follow_ups":["What does love mean?"],"citations":[{"text":"John 3:16","start":21,"end":30,"occurrence":0,"book":"John","chapter":3,"verse":16,"verse_end":null}]}"#

    func testFullStreamMetadataContentCompletionDone() {
        let lines = [metadataLine, "", contentOne, "", contentTwo, "", completionLine, "", "data: [DONE]", #"data: {"content":"after done"}"#]
        let events = SSEParser.parse(lines: lines)
        guard events.count == 4 else { return XCTFail("expected 4 events, got \(events.count)") }

        guard case .metadata(let meta) = events[0] else { return XCTFail("expected metadata") }
        XCTAssertEqual(meta.messageId, "msg-123")
        XCTAssertEqual(meta.model, "test-model")
        XCTAssertEqual(meta.detectedTranslation, "web")
        XCTAssertEqual(meta.languageSuggestion, "it")
        XCTAssertEqual(meta.verses.count, 1, "the malformed verse must be dropped, the good one kept")
        XCTAssertEqual(meta.verses[0].reference, "Giovanni 3:16")
        XCTAssertEqual(meta.verses[0].translation, "web")

        guard case .content(let first) = events[1] else { return XCTFail("expected content") }
        XCTAssertEqual(first.text, "God loved the world ")
        XCTAssertFalse(first.done)
        guard case .content(let second) = events[2] else { return XCTFail("expected legacy content") }
        XCTAssertEqual(second.text, "(John 3:16).")

        guard case .completion(let done) = events[3] else { return XCTFail("expected completion") }
        XCTAssertEqual(done.versesCited, ["John 3:16"])
        XCTAssertEqual(done.resolvedVerses.count, 1)
        XCTAssertEqual(done.resolvedVerses[0].translation, "web")
        XCTAssertEqual(done.correctedMessage, "God loved the world (John 3:16).")
        XCTAssertEqual(done.corrections, [Correction(reference: "John 3:16", reason: "text_mismatch")])
        XCTAssertEqual(done.followUps, ["What does love mean?"])
        XCTAssertEqual(done.citations?.count, 1)
        XCTAssertEqual(done.citations?.first?.text, "John 3:16")
        XCTAssertEqual(done.citations?.first?.occurrence, 0)
        XCTAssertEqual(done.citations?.first?.chapter, 3)
        XCTAssertNil(done.citations?.first?.verseEnd)
    }

    func testMalformedAndNonDataLinesAreSkipped() {
        let lines = [
            ": keep-alive comment",
            "event: ping",
            "id: 7",
            "data: {not json",
            "data: [1,2,3]",
            "data: \"just a string\"",
            "data:",
            "data: ",
            contentOne,
        ]
        let events = SSEParser.parse(lines: lines)
        guard events.count == 1 else { return XCTFail("expected 1 events, got \(events.count)") }
        guard case .content(let chunk) = events[0] else { return XCTFail("expected content") }
        XCTAssertEqual(chunk.text, "God loved the world ")
    }

    func testDataPrefixWithoutSpaceAndTrailingWhitespace() {
        let events = SSEParser.parse(lines: [#"data:{"content":"hi","done":false}  "#])
        guard events.count == 1 else { return XCTFail("expected 1 events, got \(events.count)") }
    }

    func testUnknownTypeIsIgnored() {
        let events = SSEParser.parse(lines: [
            #"data: {"type":"future_thing","x":1}"#,
            contentOne,
        ])
        guard events.count == 1 else { return XCTFail("expected 1 events, got \(events.count)") }
        guard case .content = events[0] else { return XCTFail("expected content") }
    }

    func testDoneContentChunkEndsStream() {
        let events = SSEParser.parse(lines: [
            #"data: {"content":"last","done":true}"#,
            contentOne,
        ])
        guard events.count == 1 else { return XCTFail("expected 1 events, got \(events.count)") }
        guard case .content(let chunk) = events[0] else { return XCTFail("expected content") }
        XCTAssertTrue(chunk.done)
    }

    func testCrisisResourcesEvent() {
        let line = #"data: {"type":"crisis_resources","resources":{"kind":"self_harm","country":"US","country_source":"locale","emergency":{"number":"911"},"lines":[{"name":"Line A","phone":"988","sms":"741741","hours":"24/7","url":"line-url","verified":true},{"phone":"no name"}],"international_url":"intl-url","available_countries":["US","GB"],"unknown":1}}"#
        let events = SSEParser.parse(lines: [line, contentOne])
        guard events.count == 2 else { return XCTFail("expected 2 events, got \(events.count)") }
        guard case .crisisResources(let crisis) = events[0] else { return XCTFail("expected crisis_resources") }
        XCTAssertEqual(crisis.kind, "self_harm")
        XCTAssertEqual(crisis.country, "US")
        XCTAssertEqual(crisis.countrySource, "locale")
        XCTAssertEqual(crisis.emergencyNumber, "911")
        XCTAssertEqual(crisis.lines.count, 1, "a line without a name is dropped")
        XCTAssertEqual(crisis.lines[0].phone, "988")
        XCTAssertEqual(crisis.lines[0].sms, "741741")
        XCTAssertEqual(crisis.availableCountries, ["US", "GB"])
        XCTAssertEqual(crisis.internationalUrl, "intl-url")
    }

    func testCrisisResourcesWithOnlyDefaultsStillRenders() {
        let events = SSEParser.parse(lines: [#"data: {"type":"crisis_resources","resources":{}}"#])
        guard events.count == 1 else { return XCTFail("expected 1 events, got \(events.count)") }
        guard case .crisisResources(let crisis) = events[0] else { return XCTFail("expected crisis_resources") }
        XCTAssertEqual(crisis.kind, "self_harm")
        XCTAssertEqual(crisis.countrySource, "none")
        XCTAssertTrue(crisis.lines.isEmpty)
        XCTAssertNil(crisis.emergencyNumber)
    }

    func testMalformedCrisisPayloadBecomesAnEmptyCardAndStreamContinues() {
        let events = SSEParser.parse(lines: [
            #"data: {"type":"crisis_resources","resources":"nope"}"#,
            #"data: {"type":"crisis_resources"}"#,
            contentOne,
        ])
        guard events.count == 3 else { return XCTFail("expected 3 events, got \(events.count)") }
        for index in 0..<2 {
            guard case .crisisResources(let crisis) = events[index] else { return XCTFail("expected an empty card at \(index)") }
            XCTAssertEqual(crisis, CrisisResources())
            XCTAssertNil(crisis.emergencyNumber)
            XCTAssertTrue(crisis.lines.isEmpty)
        }
        guard case .content = events[2] else { return XCTFail("expected content") }
    }

    func testErrorEvent() {
        let line = #"data: {"type":"error","error":"upstream failed","error_code":"llm_error","partial":true,"message_id":"msg-9"}"#
        let events = SSEParser.parse(lines: [contentOne, line])
        guard events.count == 2 else { return XCTFail("expected 2 events, got \(events.count)") }
        guard case .error(let err) = events[1] else { return XCTFail("expected error") }
        XCTAssertEqual(err.message, "upstream failed")
        XCTAssertEqual(err.code, "llm_error")
        XCTAssertTrue(err.partial)
        XCTAssertEqual(err.messageId, "msg-9")
    }

    func testErrorEventPartialAsStringAndDefaults() {
        let events = SSEParser.parse(lines: [
            #"data: {"type":"error","partial":"true"}"#,
            #"data: {"type":"error"}"#,
        ])
        guard events.count == 2 else { return XCTFail("expected 2 events, got \(events.count)") }
        guard case .error(let first) = events[0], case .error(let second) = events[1] else {
            return XCTFail("expected two errors")
        }
        XCTAssertTrue(first.partial)
        XCTAssertEqual(first.message, "")
        XCTAssertFalse(second.partial)
        XCTAssertEqual(second.code, "")
    }

    func testCitationsAbsentEmptyAndLossy() {
        let absent = SSEParser.parse(lines: [#"data: {"type":"completion","verses_cited":[]}"#])
        let empty = SSEParser.parse(lines: [#"data: {"type":"completion","citations":[]}"#])
        let nulled = SSEParser.parse(lines: [#"data: {"type":"completion","citations":null}"#])
        let notArray = SSEParser.parse(lines: [#"data: {"type":"completion","citations":"oops"}"#])
        let lossy = SSEParser.parse(lines: [
            #"data: {"type":"completion","citations":[{"text":"John 3:16","occurrence":0,"book":"John","chapter":3,"verse":16},{"foo":1},42,{"text":"Psalm 23:1","occurrence":"bad","chapter":23,"verse":1,"verse_end":3}]}"#,
        ])

        guard case .completion(let a) = absent[0],
              case .completion(let b) = empty[0],
              case .completion(let c) = nulled[0],
              case .completion(let d) = notArray[0],
              case .completion(let e) = lossy[0]
        else {
            return XCTFail("expected completions")
        }
        XCTAssertNil(a.citations)
        XCTAssertEqual(b.citations, [])
        XCTAssertNil(c.citations)
        XCTAssertNil(d.citations)
        XCTAssertEqual(e.citations?.count, 2)
        XCTAssertEqual(e.citations?[1].text, "Psalm 23:1")
        XCTAssertEqual(e.citations?[1].occurrence, 0, "a wrongly typed occurrence falls back to 0")
        XCTAssertEqual(e.citations?[1].verseEnd, 3)
    }

    func testAsyncStreamMatchesSynchronousParse() async throws {
        let lines = [metadataLine, contentOne, "data: {oops", completionLine, "data: [DONE]", contentTwo]
        let stream = AsyncStream<String> { continuation in
            for line in lines {
                continuation.yield(line)
            }
            continuation.finish()
        }
        var collected: [StreamEvent] = []
        for try await event in SSEParser.events(from: stream) {
            collected.append(event)
        }
        XCTAssertEqual(collected, SSEParser.parse(lines: lines))
        XCTAssertEqual(collected.count, 3)
    }

    func testAsyncStreamFinishesWhenSequenceEndsWithoutDone() async throws {
        let stream = AsyncStream<String> { continuation in
            continuation.yield(self.contentOne)
            continuation.finish()
        }
        var count = 0
        for try await _ in SSEParser.events(from: stream) {
            count += 1
        }
        XCTAssertEqual(count, 1)
    }

    func testNonStringTypeIsSkippedAsUnknown() {
        let events = SSEParser.parse(lines: [
            #"data: {"type":42,"content":"x"}"#,
            #"data: {"type":["content"],"content":"x"}"#,
            #"data: {"type":null,"content":"kept"}"#,
        ])
        guard events.count == 1 else { return XCTFail("expected 1 events, got \(events.count)") }
        guard case .content(let chunk) = events[0] else { return XCTFail("expected content") }
        XCTAssertEqual(chunk.text, "kept", "a null type is a legacy content chunk, a non-string type is unknown")
    }

    func testAsyncSequenceNeedNotBeSendable() async throws {
        let source = NonSendableLines(lines: [metadataLine, contentOne, "data: [DONE]", contentTwo])
        var collected: [StreamEvent] = []
        for try await event in SSEParser.events(from: source) {
            collected.append(event)
        }
        guard collected.count == 2 else { return XCTFail("expected 2 events, got \(collected.count)") }
    }
}

/// A class-based (non-Sendable) AsyncSequence, like a URLSession lines sequence may be.
final class NonSendableLines: AsyncSequence {
    typealias Element = String

    fileprivate var lines: [String]

    init(lines: [String]) {
        self.lines = lines
    }

    struct Iterator: AsyncIteratorProtocol {
        let source: NonSendableLines
        var position = 0

        mutating func next() async -> String? {
            if position >= source.lines.count { return nil }
            let line = source.lines[position]
            position += 1
            return line
        }
    }

    func makeAsyncIterator() -> Iterator {
        return Iterator(source: self)
    }
}
