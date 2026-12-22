import SwiftUI
import UIKit

/// One palette of the Android theme (`presentation/theme/Theme.kt`), as 24-bit RGB values.
/// Every colour from `lightColorScheme` / `darkColorScheme` is copied by name;
/// `scripts/test_ios_theme_parity.py` fails when a value here drifts from the Android file.
struct ThemePalette: Equatable {
    let primary: UInt32
    let onPrimary: UInt32
    let primaryContainer: UInt32
    let onPrimaryContainer: UInt32
    let secondary: UInt32
    let onSecondary: UInt32
    let secondaryContainer: UInt32
    let onSecondaryContainer: UInt32
    let tertiary: UInt32
    let onTertiary: UInt32
    let tertiaryContainer: UInt32
    let onTertiaryContainer: UInt32
    let background: UInt32
    let onBackground: UInt32
    let surface: UInt32
    let onSurface: UInt32
    let surfaceVariant: UInt32
    let onSurfaceVariant: UInt32
    let outline: UInt32
    let outlineVariant: UInt32
    let error: UInt32
    let onError: UInt32
    let errorContainer: UInt32
    let onErrorContainer: UInt32
}

extension ThemePalette {
    /// Android `LightColorScheme`: parchment background, warm brown accent, amber verse links.
    static let light = ThemePalette(
        primary: 0xA35F38,
        onPrimary: 0xFFFFFF,
        primaryContainer: 0xF3E8DB,
        onPrimaryContainer: 0x3D1A0A,
        secondary: 0x8B6914,
        onSecondary: 0xFFFFFF,
        secondaryContainer: 0xFFDEA8,
        onSecondaryContainer: 0x2B1D00,
        tertiary: 0xD97706,
        onTertiary: 0xFFFFFF,
        tertiaryContainer: 0xFFF3CD,
        onTertiaryContainer: 0x3B1F00,
        background: 0xF8F5F0,
        onBackground: 0x1C1B1F,
        surface: 0xFFFFFF,
        onSurface: 0x1C1B1F,
        surfaceVariant: 0xEFEBE5,
        onSurfaceVariant: 0x49454F,
        outline: 0x79747E,
        outlineVariant: 0xCAC4D0,
        error: 0xB3261E,
        onError: 0xFFFFFF,
        errorContainer: 0xF9DEDC,
        onErrorContainer: 0x410E0B
    )

    /// Android `DarkColorScheme`, copied exactly (light-blue accent on near-black).
    static let dark = ThemePalette(
        primary: 0x90CAF9,
        onPrimary: 0x0D47A1,
        primaryContainer: 0x1565C0,
        onPrimaryContainer: 0xE3F2FD,
        secondary: 0xD4A853,
        onSecondary: 0x3B1F00,
        secondaryContainer: 0x4A2C00,
        onSecondaryContainer: 0xFFDEA8,
        tertiary: 0xFFCC80,
        onTertiary: 0x3B1F00,
        tertiaryContainer: 0x4A2C00,
        onTertiaryContainer: 0xFFDEA8,
        background: 0x121212,
        onBackground: 0xE0E0E0,
        surface: 0x1E1E1E,
        onSurface: 0xE0E0E0,
        surfaceVariant: 0x2C2C2C,
        onSurfaceVariant: 0xBDBDBD,
        outline: 0x938F99,
        outlineVariant: 0x49454F,
        error: 0xEF9A9A,
        onError: 0x7F0000,
        errorContainer: 0x4A0000,
        onErrorContainer: 0xFFDAD6
    )
}

/// Hex helpers behind the theme colours.
enum ThemeHex {
    /// "#A35F38", "A35F38" or "0xA35F38" to 0xA35F38; nil unless exactly six hex digits.
    static func parse(_ text: String) -> UInt32? {
        var digits = text.trimmingCharacters(in: .whitespaces)
        if digits.hasPrefix("#") {
            digits = String(digits.dropFirst())
        } else if digits.lowercased().hasPrefix("0x") {
            digits = String(digits.dropFirst(2))
        }
        guard digits.count == 6 else { return nil }
        return UInt32(digits, radix: 16)
    }

    /// WCAG relative luminance of a colour, 0 (black) to 1 (white).
    static func relativeLuminance(_ hex: UInt32) -> Double {
        let parts = components(hex)
        func linear(_ channel: Double) -> Double {
            return channel <= 0.03928 ? channel / 12.92 : pow((channel + 0.055) / 1.055, 2.4)
        }
        return 0.2126 * linear(parts.red) + 0.7152 * linear(parts.green) + 0.0722 * linear(parts.blue)
    }

    /// WCAG contrast ratio between two colours, 1 to 21.
    static func contrastRatio(_ first: UInt32, _ second: UInt32) -> Double {
        let a = relativeLuminance(first)
        let b = relativeLuminance(second)
        return (max(a, b) + 0.05) / (min(a, b) + 0.05)
    }

    /// Red, green and blue as 0...1 components.
    static func components(_ hex: UInt32) -> (red: Double, green: Double, blue: Double) {
        let red = Double((hex >> 16) & 0xFF) / 255.0
        let green = Double((hex >> 8) & 0xFF) / 255.0
        let blue = Double(hex & 0xFF) / 255.0
        return (red: red, green: green, blue: blue)
    }
}

extension UIColor {
    convenience init(themeHex hex: UInt32) {
        let parts = ThemeHex.components(hex)
        self.init(red: CGFloat(parts.red), green: CGFloat(parts.green), blue: CGFloat(parts.blue), alpha: 1)
    }
}

/// The app theme: Android's colours as dynamic colours that follow the light or dark appearance
/// (the in-app theme setting is applied at the root with `preferredColorScheme`), and the type
/// choices: serif for the welcome heading and scripture quotes, the system font for the rest.
enum Theme {
    /// A UIKit colour that resolves to the light or dark palette value for the current appearance.
    static func uiColor(_ keyPath: KeyPath<ThemePalette, UInt32>) -> UIColor {
        let lightValue = ThemePalette.light[keyPath: keyPath]
        let darkValue = ThemePalette.dark[keyPath: keyPath]
        return UIColor(dynamicProvider: { traits in
            return UIColor(themeHex: traits.userInterfaceStyle == .dark ? darkValue : lightValue)
        })
    }

    private static func themeColor(_ keyPath: KeyPath<ThemePalette, UInt32>) -> Color {
        return Color(uiColor(keyPath))
    }

    static let primary = themeColor(\.primary)
    static let onPrimary = themeColor(\.onPrimary)
    static let primaryContainer = themeColor(\.primaryContainer)
    static let onPrimaryContainer = themeColor(\.onPrimaryContainer)
    static let secondary = themeColor(\.secondary)
    static let tertiary = themeColor(\.tertiary)
    static let tertiaryContainer = themeColor(\.tertiaryContainer)
    static let onTertiaryContainer = themeColor(\.onTertiaryContainer)
    static let background = themeColor(\.background)
    static let onBackground = themeColor(\.onBackground)
    static let surface = themeColor(\.surface)
    static let onSurface = themeColor(\.onSurface)
    static let surfaceVariant = themeColor(\.surfaceVariant)
    static let onSurfaceVariant = themeColor(\.onSurfaceVariant)
    static let outline = themeColor(\.outline)
    static let outlineVariant = themeColor(\.outlineVariant)
    static let error = themeColor(\.error)
    static let onError = themeColor(\.onError)
    static let errorContainer = themeColor(\.errorContainer)
    static let onErrorContainer = themeColor(\.onErrorContainer)

    // Quoted scripture: Android paints the text 0x78350F on 0xFFFBEB. Dark mode uses the amber
    // container pair of the dark palette so the quote stays readable on the dark bubble.
    static let quoteBackground = Color(UIColor(dynamicProvider: { traits in
        return UIColor(themeHex: traits.userInterfaceStyle == .dark ? ThemePalette.dark.tertiaryContainer : 0xFFFBEB)
    }))
    static let quoteText = Color(UIColor(dynamicProvider: { traits in
        return UIColor(themeHex: traits.userInterfaceStyle == .dark ? ThemePalette.dark.onTertiaryContainer : 0x78350F)
    }))

    // MARK: Type

    /// Serif face for the welcome heading and scripture quotes; scales with Dynamic Type.
    static func serif(_ style: Font.TextStyle, weight: Font.Weight = .regular) -> Font {
        return Font.system(style, design: .serif, weight: weight)
    }

    /// Italic serif for quoted scripture.
    static func quoteFont(_ style: Font.TextStyle = .body) -> Font {
        return Font.system(style, design: .serif, weight: .regular).italic()
    }

    // MARK: Shape

    static let bubbleRadius: CGFloat = 16
    static let hairline: CGFloat = 0.5
}

extension View {
    /// Theme for a whole screen or sheet: brown accent for controls and links, theme text colour
    /// and the parchment background behind everything.
    func vqScreen() -> some View {
        return self
            .tint(Theme.primary)
            .foregroundStyle(Theme.onBackground)
            .background(Theme.background.ignoresSafeArea())
    }

    /// A native grouped list restyled: parchment behind, white (surface) rows.
    func vqList() -> some View {
        return self
            .scrollContentBackground(.hidden)
            .background(Theme.background.ignoresSafeArea())
            .tint(Theme.primary)
            .foregroundStyle(Theme.onBackground)
    }

    /// Navigation bar in the parchment colour.
    func vqNavigationBar() -> some View {
        return self
            .toolbarBackground(Theme.background, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
    }
}
