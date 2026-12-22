import XCTest
@testable import VoxQuietaCore

/// The hand-written `**bold**` scan (BITB-448): markers go, unpaired or odd runs stay.
final class InlineBoldTests: XCTestCase {
    func testPlainBold() {
        XCTAssertEqual(InlineBold.strip("a **bold** b"), "a bold b")
        let found = InlineBold.scan("a **bold** b")
        XCTAssertEqual(found.markers, [2..<4, 8..<10])
        XCTAssertEqual(found.bold, [4..<8])
    }

    func testSpacesInsideTheMarkersAreKept() {
        XCTAssertEqual(InlineBold.strip("see ** luca 1:1 ** now"), "see  luca 1:1  now")
    }

    func testUnpairedMarkersStayAsWritten() {
        XCTAssertEqual(InlineBold.strip("a **b"), "a **b")
        XCTAssertEqual(InlineBold.strip("**a** and **b"), "a and **b")
        XCTAssertEqual(InlineBold.strip("**"), "**")
    }

    func testBulletsAreNotEmphasis() {
        let text = "* one\n* two\n- three\n* four"
        XCTAssertEqual(InlineBold.strip(text), text)
        XCTAssertEqual(InlineBold.strip("* a *b* c"), "* a *b* c")
    }

    func testAPairNeverSpansALineBreak() {
        let text = "**a\nb**"
        XCTAssertEqual(InlineBold.strip(text), text)
    }

    func testMarkersInsideAWord() {
        XCTAssertEqual(InlineBold.strip("a**b**c"), "abc")
        XCTAssertEqual(InlineBold.scan("a**b**c").bold, [3..<4])
        XCTAssertEqual(InlineBold.strip("这是**重点**文字"), "这是重点文字")
    }

    func testEmptyAndLongRunsStayLiteral() {
        XCTAssertEqual(InlineBold.strip("****"), "****")
        XCTAssertEqual(InlineBold.strip("a **** b"), "a **** b")
        XCTAssertEqual(InlineBold.strip("***x***"), "***x***")
        XCTAssertEqual(InlineBold.strip("** **"), "** **")
    }

    func testTwoPairsOnOneLine() {
        XCTAssertEqual(InlineBold.strip("**a** b **c**"), "a b c")
        XCTAssertEqual(InlineBold.scan("**a** b **c**").bold.count, 2)
    }

    func testScriptsInsideBold() {
        let samples = ["العالم", "यूहन्ना ५:२४", "요한복음 3:16", "約翰福音 3:16", "Читайте 1:1", "João 3:16"]
        for sample in samples {
            XCTAssertEqual(InlineBold.strip("x **\(sample)** y"), "x \(sample) y", sample)
        }
    }

    func testOffsetsAreUTF16WithSurrogates() {
        let text = "😀 **a**"
        let found = InlineBold.scan(text)
        XCTAssertEqual(found.markers, [3..<5, 6..<8])
        XCTAssertEqual(InlineBold.strip(text), "😀 a")
    }

    func testTextWithoutMarkersIsReturnedUnchanged() {
        XCTAssertEqual(InlineBold.strip("Peace."), "Peace.")
        XCTAssertEqual(InlineBold.strip(""), "")
        XCTAssertEqual(InlineBold.scan("Peace."), InlineBold.none)
    }
}
