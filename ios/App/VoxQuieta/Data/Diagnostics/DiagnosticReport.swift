import Foundation
import UIKit

/// The device and app facts a report carries: nothing that identifies the person or the phone
/// (no name, no identifier for vendors, no address). Android sends the same kind of data.
struct DiagnosticDeviceInfo: Equatable {
    var appVersion: String
    var build: String
    var systemVersion: String
    /// The hardware identifier such as "iPhone15,2" (not the name the user gave the phone).
    var deviceModel: String
    var languageCode: String

    /// One line for the sheet: "iPhone15,2 · iOS 17.5 · 1.0 (61) · en".
    var summary: String {
        return "\(deviceModel) \u{00B7} iOS \(systemVersion) \u{00B7} \(appVersion) (\(build)) \u{00B7} \(languageCode)"
    }

    @MainActor
    static func current(languageCode: String, bundle: Bundle = .main) -> DiagnosticDeviceInfo {
        let info = bundle.infoDictionary
        return DiagnosticDeviceInfo(
            appVersion: info?["CFBundleShortVersionString"] as? String ?? "?",
            build: info?["CFBundleVersion"] as? String ?? "?",
            systemVersion: UIDevice.current.systemVersion,
            deviceModel: hardwareIdentifier(),
            languageCode: languageCode
        )
    }

    private static func hardwareIdentifier() -> String {
        var system = utsname()
        uname(&system)
        return withUnsafeBytes(of: &system.machine) { raw -> String in
            let bytes = raw.prefix(while: { $0 != 0 })
            return String(decoding: bytes, as: UTF8.self)
        }
    }
}

/// The text a report shares: device facts and the recent log, in English (for the maintainers),
/// like Android's bug report body.
enum DiagnosticReport {
    static func text(info: DiagnosticDeviceInfo, lines: [String], generatedAt: Date) -> String {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime]
        var out = [
            "Vox Quieta diagnostic report",
            "Generated: \(formatter.string(from: generatedAt))",
            "App version: \(info.appVersion) (\(info.build))",
            "iOS: \(info.systemVersion)",
            "Device: \(info.deviceModel)",
            "Language: \(info.languageCode)",
            "",
            "Diagnostic log:",
        ]
        if lines.isEmpty {
            out.append("(no log entries captured)")
        } else {
            out.append(contentsOf: lines)
        }
        return out.joined(separator: "\n")
    }
}
