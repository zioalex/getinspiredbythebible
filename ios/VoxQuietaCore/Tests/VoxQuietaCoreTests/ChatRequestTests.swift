import XCTest
@testable import VoxQuietaCore

final class ChatRequestTests: XCTestCase {
    private func encode(_ request: ChatRequest) throws -> [String: Any] {
        let data = try JSONEncoder().encode(request)
        let object = try JSONSerialization.jsonObject(with: data)
        return try XCTUnwrap(object as? [String: Any])
    }

    func testMinimalRequestUsesSnakeCaseAndOmitsNilOptionals() throws {
        let json = try encode(ChatRequest(message: "Hello", sessionId: "s-1"))
        XCTAssertEqual(json["message"] as? String, "Hello")
        XCTAssertEqual(json["session_id"] as? String, "s-1")
        XCTAssertEqual(json["include_search"] as? Bool, true)
        XCTAssertEqual(json["region_override"] as? Bool, false)
        XCTAssertEqual(json["supports_crisis_card"] as? Bool, true)
        XCTAssertEqual((json["conversation_history"] as? [Any])?.count, 0)
        XCTAssertNil(json["preferred_translation"])
        XCTAssertNil(json["language"])
        XCTAssertNil(json["region"])
        XCTAssertNil(json["sessionId"])
    }

    func testFullRequestRoundTrips() throws {
        let request = ChatRequest(
            message: "Qual è il tema?",
            sessionId: "s-2",
            conversationHistory: [
                ConversationMessage(role: "user", content: "Ciao"),
                ConversationMessage(role: "assistant", content: "Salve", followUps: ["Di più?"]),
            ],
            preferredTranslation: "web",
            language: "it",
            region: "IT",
            regionOverride: true
        )
        let json = try encode(request)
        XCTAssertEqual(json["preferred_translation"] as? String, "web")
        XCTAssertEqual(json["language"] as? String, "it")
        XCTAssertEqual(json["region"] as? String, "IT")
        XCTAssertEqual(json["region_override"] as? Bool, true)
        let history = try XCTUnwrap(json["conversation_history"] as? [[String: Any]])
        XCTAssertNil(history[0]["follow_ups"])
        XCTAssertEqual(history[1]["follow_ups"] as? [String], ["Di più?"])

        let data = try JSONEncoder().encode(request)
        let decoded = try JSONDecoder().decode(ChatRequest.self, from: data)
        XCTAssertEqual(decoded, request)
    }

    func testVerseDecodingDefaultsAndRequiredFields() throws {
        let good = Data(#"{"book":"Psalm","chapter":23,"verse":1,"text":"The Lord is my shepherd."}"#.utf8)
        let verse = try JSONDecoder().decode(Verse.self, from: good)
        XCTAssertEqual(verse.translation, "kjv")
        XCTAssertEqual(verse.relevanceScore, 0)
        XCTAssertNil(verse.localizedBook)
        XCTAssertEqual(verse.reference, "Psalm 23:1")

        let bad = Data(#"{"book":"Psalm","chapter":23}"#.utf8)
        XCTAssertThrowsError(try JSONDecoder().decode(Verse.self, from: bad))
    }
}
