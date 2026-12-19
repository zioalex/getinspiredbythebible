import Foundation

/// What the chapter reader needs from an offline cache of chapters it has already shown.
@MainActor
protocol ChapterCaching: AnyObject {
    func read(translation: String, book: String, chapter: Int) -> ChapterResponse?
    func write(_ response: ChapterResponse, translation: String, book: String, chapter: Int)
}

/// Stand-in for code paths and tests that need no cache: never has anything.
@MainActor
final class NoChapterCache: ChapterCaching {
    nonisolated init() {}

    func read(translation: String, book: String, chapter: Int) -> ChapterResponse? {
        return nil
    }

    func write(_ response: ChapterResponse, translation: String, book: String, chapter: Int) {}
}

/// Plain JSON files, one per chapter, in a directory the caller chooses (the Caches folder in the
/// app, a temporary folder in tests). Keyed by translation + English book name + chapter. At most
/// `limit` chapters are kept: when a write goes over, the chapter read longest ago is removed
/// (reading a chapter counts as using it). A file that cannot be decoded is treated as missing.
/// Not SwiftData: the text is disposable and the OS may clear Caches at any time.
@MainActor
final class ChapterCache: ChapterCaching {
    static let defaultLimit = 100
    private static let fileExtension = "json"

    private let directory: URL
    private let limit: Int
    private let now: () -> Date

    init(directory: URL, limit: Int = ChapterCache.defaultLimit, now: @escaping () -> Date = { Date() }) {
        self.directory = directory
        self.limit = max(1, limit)
        self.now = now
    }

    /// Production location: a `chapters` folder inside the app's Caches directory.
    static func defaultDirectory() -> URL {
        let base = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask).first
            ?? FileManager.default.temporaryDirectory
        return base.appendingPathComponent("chapters", isDirectory: true)
    }

    func read(translation: String, book: String, chapter: Int) -> ChapterResponse? {
        let url = fileURL(translation: translation, book: book, chapter: chapter)
        guard let data = try? Data(contentsOf: url) else { return nil }
        guard let response = try? JSONDecoder().decode(ChapterResponse.self, from: data) else {
            // Corrupt or from an incompatible version: a miss, and the file is cleared.
            try? FileManager.default.removeItem(at: url)
            return nil
        }
        touch(url)
        return response
    }

    func write(_ response: ChapterResponse, translation: String, book: String, chapter: Int) {
        guard let data = try? JSONEncoder().encode(response) else { return }
        let manager = FileManager.default
        try? manager.createDirectory(at: directory, withIntermediateDirectories: true)
        let url = fileURL(translation: translation, book: book, chapter: chapter)
        do {
            try data.write(to: url, options: .atomic)
        } catch {
            return
        }
        touch(url)
        evictIfNeeded()
    }

    /// Number of chapter files on disk (tests).
    var storedCount: Int {
        return chapterFiles().count
    }

    /// File name for one key: lowercase ASCII letters and digits are kept, everything else becomes
    /// an underscore, so a book name or translation code can never escape the directory.
    static func fileName(translation: String, book: String, chapter: Int) -> String {
        return sanitize(translation) + "__" + sanitize(book) + "__" + String(chapter) + "." + fileExtension
    }

    // MARK: Internals

    private func fileURL(translation: String, book: String, chapter: Int) -> URL {
        let name = ChapterCache.fileName(translation: translation, book: book, chapter: chapter)
        return directory.appendingPathComponent(name, isDirectory: false)
    }

    private static func sanitize(_ text: String) -> String {
        var result = ""
        for scalar in text.lowercased().unicodeScalars {
            let isLetter = scalar.value >= 97 && scalar.value <= 122
            let isDigit = scalar.value >= 48 && scalar.value <= 57
            result.unicodeScalars.append((isLetter || isDigit) ? scalar : "_")
        }
        return result.isEmpty ? "_" : result
    }

    private func touch(_ url: URL) {
        try? FileManager.default.setAttributes([.modificationDate: now()], ofItemAtPath: url.path)
    }

    private func chapterFiles() -> [URL] {
        let listed = try? FileManager.default.contentsOfDirectory(
            at: directory,
            includingPropertiesForKeys: nil
        )
        return (listed ?? []).filter { $0.pathExtension == ChapterCache.fileExtension }
    }

    private func modified(_ url: URL) -> Date {
        let attributes = try? FileManager.default.attributesOfItem(atPath: url.path)
        return (attributes?[.modificationDate] as? Date) ?? Date.distantPast
    }

    private func evictIfNeeded() {
        let files = chapterFiles()
        if files.count <= limit { return }
        let oldestFirst = files
            .map { (url: $0, date: modified($0)) }
            .sorted { lhs, rhs in
                if lhs.date != rhs.date { return lhs.date < rhs.date }
                return lhs.url.lastPathComponent < rhs.url.lastPathComponent
            }
        for entry in oldestFirst.prefix(files.count - limit) {
            try? FileManager.default.removeItem(at: entry.url)
        }
    }
}
