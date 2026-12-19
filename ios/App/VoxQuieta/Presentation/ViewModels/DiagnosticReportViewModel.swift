import Foundation
import Observation

/// The diagnostic-report sheet (BITB-439). Mirrors Android `DiagnosticReportBottomSheet`: two short
/// answers and a required email, then **Send report with log**, which posts a bug report through
/// the contact endpoint (subject "bug") with the answers, device facts and the recent log. The
/// secondary action saves the report through the iOS share sheet (Android's "save the log to this
/// device") and Copy puts it on the clipboard. The sheet also shows what a report contains, so the
/// person sees it before sending. Nothing is sent without pressing Send.
@MainActor
@Observable
final class DiagnosticReportViewModel {
    enum State: Equatable {
        case idle
        case submitting
        case success
        case failed(String)
    }

    private(set) var info: DiagnosticDeviceInfo
    private(set) var lines: [String]
    /// True for a moment after Copy, for the confirmation line.
    private(set) var didCopy = false
    /// Bound to the form's fields.
    var doing = ""
    var expected = ""
    var email = ""
    private(set) var state: State = .idle
    /// True once Send was pressed with an incomplete form, so the field errors show.
    private(set) var touched = false

    @ObservationIgnored private let api: any SupportAPI
    @ObservationIgnored private let log: DiagnosticLog
    @ObservationIgnored private let now: () -> Date
    @ObservationIgnored private let copyToClipboard: (String) -> Void

    init(
        api: any SupportAPI,
        info: DiagnosticDeviceInfo,
        log: DiagnosticLog = DiagnosticLog.shared,
        now: @escaping () -> Date = { Date() },
        copyToClipboard: @escaping (String) -> Void
    ) {
        self.api = api
        self.info = info
        self.log = log
        self.now = now
        self.copyToClipboard = copyToClipboard
        self.lines = log.lines
    }

    // MARK: Preview, share and copy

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

    // MARK: Send (Android sendDiagnosticEmail)

    var isSubmitting: Bool {
        return state == .submitting
    }

    /// Holds the three fields to their limits; the sheet calls it whenever one changes.
    func enforceLimits() {
        if doing.unicodeScalars.count > DiagnosticReport.maxAnswerLength {
            doing = SupportText.clip(doing, DiagnosticReport.maxAnswerLength)
        }
        if expected.unicodeScalars.count > DiagnosticReport.maxAnswerLength {
            expected = SupportText.clip(expected, DiagnosticReport.maxAnswerLength)
        }
        if email.unicodeScalars.count > DiagnosticReport.maxEmailLength {
            email = SupportText.clip(email, DiagnosticReport.maxEmailLength)
        }
    }

    var emailProblem: ContactDraft.EmailProblem? {
        if SupportText.trimmed(email).isEmpty { return .required }
        return EmailValidator.isValid(email) ? nil : .invalid
    }

    var doingMissing: Bool {
        return SupportText.trimmed(doing).isEmpty
    }

    var expectedMissing: Bool {
        return SupportText.trimmed(expected).isEmpty
    }

    /// Android: both answers and a valid email are required.
    var isValid: Bool {
        return !doingMissing && !expectedMissing && emailProblem == nil
    }

    var canSubmit: Bool {
        return isValid && !isSubmitting
    }

    var emailErrorText: String? {
        guard touched, let problem = emailProblem else { return nil }
        switch problem {
        case .required:
            return L10n.contactEmailRequired
        case .invalid:
            return L10n.contactEmailInvalid
        }
    }

    func submit() async {
        if isSubmitting { return }
        touched = true
        guard isValid else { return }
        enforceLimits()
        refresh()
        let message = DiagnosticReport.message(
            doing: doing,
            expected: expected,
            info: info,
            lines: lines,
            generatedAt: now()
        )
        let request = ContactRequest(subject: .bug, message: message, email: email)
        state = .submitting
        do {
            try await api.submitContact(request)
            state = .success
            log.record(.info, .contact, "diagnostic report sent")
        } catch {
            if error is CancellationError { return }
            state = .failed(SupportErrorText.message(for: error, contactForm: true))
            log.record(.warning, .contact, "diagnostic report failed: \(DiagnosticLog.describe(error))")
        }
    }

    /// The sheet closed: back to an empty, untouched form (Android `resetDiagnosticReport`).
    func reset() {
        state = .idle
        touched = false
        doing = ""
        expected = ""
        email = ""
        didCopy = false
    }
}
