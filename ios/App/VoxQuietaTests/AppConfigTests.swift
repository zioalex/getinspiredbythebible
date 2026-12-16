import XCTest
@testable import VoxQuieta

@MainActor
final class AppConfigTests: XCTestCase {
    private func info(api: Any? = nil, key: Any? = nil, frontend: Any? = nil) -> [String: Any] {
        var values: [String: Any] = [:]
        if let api = api { values[AppConfig.apiBaseURLKey] = api }
        if let key = key { values[AppConfig.turnstileSiteKeyKey] = key }
        if let frontend = frontend { values[AppConfig.frontendURLKey] = frontend }
        return values
    }

    func testEmptyPlaceholdersAreAConfigurationError() {
        let config = AppConfig(info: info(api: "", key: "", frontend: ""))
        XCTAssertFalse(config.isValid)
        XCTAssertEqual(config.missingSettings, ["API_BASE_URL", "TURNSTILE_SITE_KEY"])
        XCTAssertNil(config.apiBaseURL)
        XCTAssertNil(config.turnstileSiteKey)
    }

    func testMissingKeysAreAConfigurationError() {
        let config = AppConfig(info: [:])
        XCTAssertFalse(config.isValid)
        XCTAssertEqual(config.missingSettings.count, 2)
    }

    func testUnexpandedBuildVariablesCountAsMissing() {
        let config = AppConfig(info: info(api: "$(API_BASE_URL)", key: "$(TURNSTILE_SITE_KEY)"))
        XCTAssertFalse(config.isValid)
    }

    func testValidValues() {
        let base = TestSupport.makeURL(host: "api-host")
        let config = AppConfig(info: info(api: base.absoluteString, key: "site-key_01"))
        XCTAssertTrue(config.isValid)
        XCTAssertEqual(config.apiBaseURL, base)
        XCTAssertEqual(config.turnstileSiteKey, "site-key_01")
        XCTAssertTrue(config.missingSettings.isEmpty)
    }

    func testOnlyOneMissingSettingIsReported() {
        let config = AppConfig(info: info(api: TestSupport.makeURL().absoluteString, key: ""))
        XCTAssertEqual(config.missingSettings, ["TURNSTILE_SITE_KEY"])
    }

    func testMalformedURLsAreRejected() {
        XCTAssertNil(AppConfig.parseURL("not a url"))
        XCTAssertNil(AppConfig.parseURL("ftp:" + "//" + "host"))
        XCTAssertNil(AppConfig.parseURL("https:"))
        XCTAssertNil(AppConfig.parseURL(42))
    }

    func testSiteKeyWithUnsafeCharactersIsRejected() {
        XCTAssertNil(AppConfig.parseSiteKey("abc'); alert(1);//"))
        XCTAssertNil(AppConfig.parseSiteKey("has space"))
        XCTAssertEqual(AppConfig.parseSiteKey("  0xKEY-1_a  "), "0xKEY-1_a")
    }

    func testTurnstileBaseFallsBackToTheAPIWhenNoFrontendIsSet() {
        let api = TestSupport.makeURL(host: "api-host")
        let web = TestSupport.makeURL(host: "web-host")
        XCTAssertEqual(AppConfig(info: info(api: api.absoluteString, key: "k")).turnstileBaseURL, api)
        XCTAssertEqual(AppConfig(info: info(api: api.absoluteString, key: "k", frontend: web.absoluteString)).turnstileBaseURL, web)
    }

    func testWidgetPageContainsTheSiteKeyAndMessageHandlerName() {
        let page = TurnstileHTML.page(siteKey: "site-key_01")
        XCTAssertTrue(page.contains("site-key_01"))
        XCTAssertTrue(page.contains("messageHandlers." + TurnstileWebController.messageHandlerName))
        XCTAssertTrue(page.contains("resetWidget"))
        XCTAssertTrue(TurnstileHTML.scriptSource.hasPrefix("https://"))
    }
}
