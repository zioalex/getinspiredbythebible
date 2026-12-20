import Foundation

/// The message a failed church search or contact submission shows. Reuses the chat error wording
/// (offline, server, verification, generic); the contact form adds Android's 422 rule: a rejected
/// body there means the email was missing or malformed, not "message too long".
@MainActor
enum SupportErrorText {
    static func message(for error: Error, contactForm: Bool = false) -> String {
        if contactForm, let api = error as? APIError, case .http(let status, _) = api, status == 422 {
            return L10n.errorContactEmailInvalid
        }
        switch ChatViewModel.classify(error) {
        case .sessionLimit:
            // Only the chat endpoint answers that; elsewhere a 429 reads as a server problem.
            return L10n.errorServer
        case .message(let text):
            return text
        }
    }
}
