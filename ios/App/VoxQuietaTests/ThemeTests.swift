import SwiftUI
import UIKit
import XCTest
@testable import VoxQuieta

/// Theme helpers (BITB-437). The palette values themselves are pinned against Android's
/// `Theme.kt` by `scripts/test_ios_theme_parity.py`.
final class ThemeTests: XCTestCase {
    func testParseAcceptsHashPrefixAndPlainDigits() {
        XCTAssertEqual(ThemeHex.parse("#A35F38"), 0xA35F38)
        XCTAssertEqual(ThemeHex.parse("a35f38"), 0xA35F38)
        XCTAssertEqual(ThemeHex.parse("0xF8F5F0"), 0xF8F5F0)
        XCTAssertEqual(ThemeHex.parse(" #121212 "), 0x121212)
    }

    func testParseRejectsMalformedInput() {
        XCTAssertNil(ThemeHex.parse(""))
        XCTAssertNil(ThemeHex.parse("#FFF"))
        XCTAssertNil(ThemeHex.parse("#GG0000"))
        XCTAssertNil(ThemeHex.parse("#A35F3800"))
    }

    func testComponentsAreScaledToZeroOne() {
        let white = ThemeHex.components(0xFFFFFF)
        XCTAssertEqual(white.red, 1, accuracy: 0.0001)
        XCTAssertEqual(white.green, 1, accuracy: 0.0001)
        XCTAssertEqual(white.blue, 1, accuracy: 0.0001)
        let brown = ThemeHex.components(0xA35F38)
        XCTAssertEqual(brown.red, 163.0 / 255.0, accuracy: 0.0001)
        XCTAssertEqual(brown.green, 95.0 / 255.0, accuracy: 0.0001)
        XCTAssertEqual(brown.blue, 56.0 / 255.0, accuracy: 0.0001)
    }

    func testThemeColoursFollowTheAppearance() {
        let light = UITraitCollection(userInterfaceStyle: .light)
        let dark = UITraitCollection(userInterfaceStyle: .dark)
        let background = Theme.uiColor(\.background)
        XCTAssertEqual(hex(of: background, traits: light), ThemePalette.light.background)
        XCTAssertEqual(hex(of: background, traits: dark), ThemePalette.dark.background)
        let accent = Theme.uiColor(\.primary)
        XCTAssertEqual(hex(of: accent, traits: light), 0xA35F38)
        XCTAssertEqual(hex(of: accent, traits: dark), 0x90CAF9)
    }

    func testContrastHelperMatchesKnownRatios() {
        XCTAssertEqual(ThemeHex.contrastRatio(0x000000, 0xFFFFFF), 21, accuracy: 0.01)
        XCTAssertEqual(ThemeHex.contrastRatio(0xFFFFFF, 0xFFFFFF), 1, accuracy: 0.0001)
    }

    func testOnErrorIsReadableOnErrorInBothModesAtAA() {
        XCTAssertEqual(ThemePalette.light.onError, 0xFFFFFF)
        XCTAssertEqual(ThemePalette.dark.onError, 0x7F0000)
        XCTAssertGreaterThanOrEqual(ThemeHex.contrastRatio(ThemePalette.light.onError, ThemePalette.light.error), 4.5)
        XCTAssertGreaterThanOrEqual(ThemeHex.contrastRatio(ThemePalette.dark.onError, ThemePalette.dark.error), 4.5)
    }

    func testPaletteKeepsAndroidsBrandColours() {
        XCTAssertEqual(ThemePalette.light.background, 0xF8F5F0)
        XCTAssertEqual(ThemePalette.light.tertiary, 0xD97706)
        XCTAssertEqual(ThemePalette.dark.primary, 0x90CAF9)
    }

    private func hex(of color: UIColor, traits: UITraitCollection) -> UInt32 {
        let resolved = color.resolvedColor(with: traits)
        var red: CGFloat = 0
        var green: CGFloat = 0
        var blue: CGFloat = 0
        var alpha: CGFloat = 0
        resolved.getRed(&red, green: &green, blue: &blue, alpha: &alpha)
        let r = UInt32((red * 255).rounded())
        let g = UInt32((green * 255).rounded())
        let b = UInt32((blue * 255).rounded())
        return (r << 16) | (g << 8) | b
    }
}
