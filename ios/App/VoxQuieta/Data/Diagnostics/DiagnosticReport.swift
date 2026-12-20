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

/// The text a report shares or sends: device facts and the recent log, in English (for the
/// maintainers), like Android's bug report body.
enum DiagnosticReport {
    private static func timestamp(_ date: Date) -> String {
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime]
        return formatter.string(from: date)
    }

    private static func headerLines(info: DiagnosticDeviceInfo, generatedAt: Date) -> [String] {
        return [
            "Vox Quieta diagnostic report",
            "Generated: \(timestamp(generatedAt))",
            "App version: \(info.appVersion) (\(info.build))",
            "iOS: \(info.systemVersion)",
            "Device: \(info.deviceModel)",
            "Language: \(info.languageCode)",
            "",
            "Diagnostic log:",
        ]
    }

    /// The report as shared through the share sheet or copied: no answers, the whole log.
    static func text(info: DiagnosticDeviceInfo, lines: [String], generatedAt: Date) -> String {
        var out = headerLines(info: info, generatedAt: generatedAt)
        if lines.isEmpty {
            out.append("(no log entries captured)")
        } else {
            out.append(contentsOf: lines)
        }
        return out.joined(separator: "\n")
    }

    /// Each answer is capped (Android has no cap, but the server takes 5000 characters in all):
    /// two answers at the cap plus the header still fit, and the log shrinks to what is left.
    static let maxAnswerLength = 2000
    /// The longest address the form accepts (RFC 5321).
    static let maxEmailLength = 254

    /// Room kept for the "older lines omitted" note when the log has to be cut.
    private static let omissionNoteReserve = 48

    /// The message sent through the contact endpoint (subject "bug"): the person's two answers
    /// first, then the report. The server accepts `limit` characters, so when the whole thing is
    /// too long the OLDEST log lines are dropped. Each answer is held to `maxAnswerLength` (the form
    /// stops typing there; this clip is the safety net) so the log part is what shrinks.
    static func message(
        doing: String,
        expected: String,
        info: DiagnosticDeviceInfo,
        lines: [String],
        generatedAt: Date,
        limit: Int = ContactRequest.maxMessageLength
    ) -> String {
        let doingText = SupportText.clip(SupportText.trimmed(doing), maxAnswerLength)
        let expectedText = SupportText.clip(SupportText.trimmed(expected), maxAnswerLength)
        let answers = "What were you doing?\n\(doingText)\n\n"
            + "What did you expect to happen?\n\(expectedText)\n\n---\n"
        let budget = limit - answers.unicodeScalars.count
        let header = headerLines(info: info, generatedAt: generatedAt).joined(separator: "\n")
        let headerCost = header.unicodeScalars.count
        guard budget >= headerCost else { return answers }
        if lines.isEmpty {
            let empty = header + "\n(no log entries captured)"
            return empty.unicodeScalars.count <= budget ? answers + empty : answers + header
        }
        var used = headerCost + omissionNoteReserve
        var kept: [String] = []
        for line in lines.reversed() {
            let cost = 1 + line.unicodeScalars.count
            if used + cost > budget { break }
            kept.append(line)
            used += cost
        }
        kept.reverse()
        var out = header
        if kept.count < lines.count {
            out += "\n(\(lines.count - kept.count) older log lines omitted)"
        }
        for line in kept {
            out += "\n" + line
        }
        return answers + out
    }
}
