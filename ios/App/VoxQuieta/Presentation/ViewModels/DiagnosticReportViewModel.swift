import Foundation
import Observation

/// The diagnostic-report sheet (BITB-439): what Android's `LogCollector` collects, shown to the
/// person before anything is shared. Nothing is uploaded; the text only leaves the phone through
/// the iOS share sheet or the clipboard, when the person chooses to.
@MainActor
@Observable
final class DiagnosticReportViewModel {
    private(set) var info: DiagnosticDeviceInfo
    private(set) var lines: [String]
    /// True for a moment after Copy, for the confirmation line.
    private(set) var didCopy = false

    @ObservationIgnored private let log: DiagnosticLog
    @ObservationIgnored private let now: () -> Date
    @ObservationIgnored private let copyToClipboard: (String) -> Void

    init(
        info: DiagnosticDeviceInfo,
        log: DiagnosticLog = DiagnosticLog.shared,
        now: @escaping () -> Date = { Date() },
        copyToClipboard: @escaping (String) -> Void
    ) {
        self.info = info
        self.log = log
        self.now = now
        self.copyToClipboard = copyToClipboard
        self.lines = log.lines
    }

    /// Reads the log again (the sheet may stay open while the app logs more).
    func refresh() {
        lines = log.lines
    }

    /// The whole report as one text, for Share and Copy.
    var reportText: String {
        return DiagnosticReport.text(info: info, lines: lines, generatedAt: now())
    }

    func copy() {
        copyToClipboard(reportText)
        didCopy = true
    }
}
