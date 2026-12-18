import XCTest
@testable import VoxQuietaCore

final class CrisisContactTests: XCTestCase {
    func testDialableNumberStripsSpacesDashesDotsAndParentheses() {
        XCTAssertEqual(CrisisContact.dialableNumber("(800) 273-8255"), "8002738255")
        XCTAssertEqual(CrisisContact.dialableNumber("0800 111 123"), "0800111123")
        XCTAssertEqual(CrisisContact.dialableNumber("01.23.45.67.89"), "0123456789")
        XCTAssertEqual(CrisisContact.dialableNumber(" 988 "), "988")
        XCTAssertEqual(CrisisContact.dialableNumber("1\t2\n3"), "123")
        XCTAssertEqual(CrisisContact.dialableNumber("1\r\n2"), "12", "CRLF is one Character but two scalars")
    }

    func testDialableNumberKeepsTheLeadingPlus() {
        XCTAssertEqual(CrisisContact.dialableNumber("+39 02 2327 2327"), "+390223272327")
        XCTAssertEqual(CrisisContact.dialableNumber("+1 (800) 273-8255"), "+18002738255")
        XCTAssertEqual(CrisisContact.dialableNumber("+82-2-2203-0053"), "+82222030053")
    }

    func testDialableNumberOfBlankOrEmptyIsEmpty() {
        XCTAssertEqual(CrisisContact.dialableNumber(""), "")
        XCTAssertEqual(CrisisContact.dialableNumber(" ( - ) "), "")
    }

    func testTelAndSmsUrlsUseTheDialableNumber() {
        XCTAssertEqual(CrisisContact.telURL("+1 (800) 273-8255")?.absoluteString, "tel:+18002738255")
        XCTAssertEqual(CrisisContact.smsURL("741 741")?.absoluteString, "sms:741741")
        XCTAssertEqual(CrisisContact.telURL(CrisisContact.fallbackEmergencyNumber)?.absoluteString, "tel:112")
    }

    func testNoDialableDigitsGivesNoUrl() {
        XCTAssertNil(CrisisContact.telURL(" - "))
        XCTAssertNil(CrisisContact.smsURL(""))
    }

    func testWebUrlOnlyAcceptsHttpAndHttps() {
        XCTAssertNotNil(CrisisContact.webURL("https://example.test/help"))
        XCTAssertNotNil(CrisisContact.webURL("http://example.test"))
        XCTAssertNil(CrisisContact.webURL("javascript:alert(1)"))
        XCTAssertNil(CrisisContact.webURL("tel:112"))
        XCTAssertNil(CrisisContact.webURL(""))
        XCTAssertNil(CrisisContact.webURL("example.test"))
    }

    func testDisplayUrlDropsTheScheme() {
        XCTAssertEqual(CrisisContact.displayURL("https://example.test/help"), "example.test/help")
        XCTAssertEqual(CrisisContact.displayURL("http://example.test"), "example.test")
        XCTAssertEqual(CrisisContact.displayURL("example.test"), "example.test")
    }
}
