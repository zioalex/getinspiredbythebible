import Foundation

/// One release's curated user notes (BITB-175), from `whats_new.json` which
/// `scripts/generate_ios_whats_new.py` builds from `release-notes/<version>/<locale>.md`. `body` is
/// the English text; `notes` holds every available language. Same shape as Android's asset.
struct WhatsNewEntry: Codable, Equatable {
    let version: String
    let date: String
    let body: String
    let notes: [String: String]

    init(version: String, date: String = "", body: String = "", notes: [String: String] = [:]) {
        self.version = version
        self.date = date
        self.body = body
        self.notes = notes
    }

    private enum CodingKeys: String, CodingKey {
        case version, date, body, notes
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.version = try container.decode(String.self, forKey: .version)
        self.date = try container.decodeIfPresent(String.self, forKey: .date) ?? ""
        self.body = try container.decodeIfPresent(String.self, forKey: .body) ?? ""
        self.notes = try container.decodeIfPresent([String: String].self, forKey: .notes) ?? [:]
    }
}

/// One rendered line of the notes: a bullet or a plain paragraph.
struct WhatsNewLine: Equatable {
    let text: String
    let isBullet: Bool
}

/// Parsing, language choice and the show rule for the What's New sheet. Mirrors Android
/// `WhatsNewBottomSheet.kt` (`parseWhatsNew`, `pickWhatsNewNotes`).
enum WhatsNew {
    static let resourceName = "whats_new"

    /// The release's notes, or nil when the file is empty (`[]`), malformed or has no English text.
    static func parse(_ data: Data) -> WhatsNewEntry? {
        guard let entries = try? JSONDecoder().decode([WhatsNewEntry].self, from: data),
              let first = entries.first else {
            return nil
        }
        return pickNotes(first, language: "en").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? nil : first
    }

    /// The notes in the UI language, else English, else the entry body. Never the developer changelog.
    static func pickNotes(_ entry: WhatsNewEntry, language: String) -> String {
        if let text = entry.notes[language], !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            return text
        }
        return entry.notes["en"] ?? entry.body
    }

    /// Reads the bundled `whats_new.json`; nil when this build has no curated notes.
    static func loadBundled(bundle: Bundle = Bundle(for: LocalizedBundle.self)) -> WhatsNewEntry? {
        guard let url = bundle.url(forResource: resourceName, withExtension: "json"),
              let data = try? Data(contentsOf: url) else {
            return nil
        }
        return parse(data)
    }

    /// Splits the notes markdown into lines: `- ` and `* ` lines become bullets, other non-empty
    /// lines plain paragraphs. Inline markdown (links, bold) stays in the text for the renderer.
    /// Line parsing only, no regular expressions.
    static func lines(from markdown: String) -> [WhatsNewLine] {
        var result: [WhatsNewLine] = []
        for raw in markdown.split(whereSeparator: { $0 == "\n" || $0 == "\r" }) {
            let line = raw.trimmingCharacters(in: .whitespaces)
            if line.isEmpty { continue }
            if line.hasPrefix("- ") || line.hasPrefix("* ") {
                let body = String(line.dropFirst(2)).trimmingCharacters(in: .whitespaces)
                if !body.isEmpty { result.append(WhatsNewLine(text: body, isBullet: true)) }
            } else {
                result.append(WhatsNewLine(text: line, isBullet: false))
            }
        }
        return result
    }
}
