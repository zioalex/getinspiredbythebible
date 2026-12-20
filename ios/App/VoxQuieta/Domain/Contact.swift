import Foundation

/// The subject categories of `POST /api/v1/feedback/contact` (the backend's literal enum), in the
/// order Android lists them. The raw value is what goes on the wire.
enum ContactSubject: String, CaseIterable, Identifiable, Sendable {
    case spiritual
    case feedback
    case bug
    case feature
    case other

    var id: String { rawValue }

    var title: String {
        switch self {
        case .spiritual:
            return L10n.contactSubjectSpiritual
        case .feedback:
            return L10n.contactSubjectFeedback
        case .bug:
            return L10n.contactSubjectBug
        case .feature:
            return L10n.contactSubjectFeature
        case .other:
            return L10n.contactSubjectOther
        }
    }
}

/// What the user typed into the contact form, with Android's validation rules
/// (`ContactFormBottomSheet.kt`): the email is always required and must look valid; a bug report
/// needs both of its two answers, every other subject needs a message.
struct ContactDraft: Equatable {
    enum EmailProblem: Equatable {
        case required
        case invalid
    }

    var subject: ContactSubject = .spiritual
    var message = ""
    var steps = ""
    var expected = ""
    var email = ""

    var isBug: Bool {
        return subject == .bug
    }

    var emailProblem: EmailProblem? {
        if SupportText.trimmed(email).isEmpty { return .required }
        return EmailValidator.isValid(email) ? nil : .invalid
    }

    var messageMissing: Bool {
        return !isBug && SupportText.trimmed(message).isEmpty
    }

    var stepsMissing: Bool {
        return isBug && SupportText.trimmed(steps).isEmpty
    }

    var expectedMissing: Bool {
        return isBug && SupportText.trimmed(expected).isEmpty
    }

    var isValid: Bool {
        return emailProblem == nil && !messageMissing && !stepsMissing && !expectedMissing
    }

    /// The message sent to the server. A bug report joins its two answers under their labels, like
    /// Android; every other subject sends the message as typed.
    func messageBody(stepsLabel: String, expectedLabel: String) -> String {
        if isBug {
            return "\(stepsLabel):\n\(SupportText.trimmed(steps))\n\n\(expectedLabel):\n\(SupportText.trimmed(expected))"
        }
        return message
    }
}
