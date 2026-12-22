import Foundation
import Observation

/// The contact-form sheet (BITB-439). Mirrors Android `ContactFormBottomSheet` and
/// `ChatViewModel.submitContact`. Nothing the person typed is logged; the diagnostic log only gets
/// "contact ok" or the error kind.
@MainActor
@Observable
final class ContactViewModel {
    enum State: Equatable {
        case idle
        case submitting
        case success
        case failed(String)
    }

    /// Bound to the form's fields.
    var draft = ContactDraft()
    private(set) var state: State = .idle
    /// True once Send was pressed with an incomplete form, so the field errors show.
    private(set) var touched = false

    @ObservationIgnored private let api: any SupportAPI
    @ObservationIgnored private let diagnostics: DiagnosticLog

    init(api: any SupportAPI, diagnostics: DiagnosticLog = DiagnosticLog.shared) {
        self.api = api
        self.diagnostics = diagnostics
    }

    var isSubmitting: Bool {
        return state == .submitting
    }

    /// Android disables Send until the form is valid and while a send is running.
    var canSubmit: Bool {
        return draft.isValid && !isSubmitting
    }

    var showsEmailError: Bool {
        return touched && draft.emailProblem != nil
    }

    var emailErrorText: String? {
        guard showsEmailError, let problem = draft.emailProblem else { return nil }
        switch problem {
        case .required:
            return L10n.contactEmailRequired
        case .invalid:
            return L10n.contactEmailInvalid
        }
    }

    var showsMessageError: Bool {
        return touched && draft.messageMissing
    }

    var showsStepsError: Bool {
        return touched && draft.stepsMissing
    }

    var showsExpectedError: Bool {
        return touched && draft.expectedMissing
    }

    func submit() async {
        if isSubmitting { return }
        touched = true
        guard draft.isValid else { return }
        let body = draft.messageBody(stepsLabel: L10n.contactBugStepsLabel, expectedLabel: L10n.contactBugExpectedLabel)
        let request = ContactRequest(subject: draft.subject, message: body, email: draft.email)
        state = .submitting
        do {
            try await api.submitContact(request)
            state = .success
            diagnostics.record(.info, .contact, "submit ok")
        } catch {
            if error is CancellationError { return }
            state = .failed(SupportErrorText.message(for: error, contactForm: true))
            diagnostics.record(.warning, .contact, "submit failed: \(DiagnosticLog.describe(error))")
        }
    }

    /// The sheet closed: back to an empty, untouched form (Android `resetContactForm`).
    func reset() {
        state = .idle
        touched = false
        draft = ContactDraft()
    }
}
