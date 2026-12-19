import Foundation

/// The wire values of `FeedbackRequest.rating`.
enum FeedbackRating: String, Codable, Equatable, Sendable {
    case positive
    case negative
}

/// The wire values of `FeedbackRequest.reason` (thumbs-down only). Same five chips as Android.
enum FeedbackReason: String, CaseIterable, Identifiable, Sendable {
    case inaccurate
    case unhelpful
    case wrongVerse = "wrong_verse"
    case tone
    case other

    var id: String { rawValue }

    var title: String {
        switch self {
        case .inaccurate:
            return L10n.feedbackReasonInaccurate
        case .unhelpful:
            return L10n.feedbackReasonUnhelpful
        case .wrongVerse:
            return L10n.feedbackReasonWrongVerse
        case .tone:
            return L10n.feedbackReasonTone
        case .other:
            return L10n.feedbackReasonOther
        }
    }
}

/// What the user decided, handed from the controls to the view model that sends it.
struct FeedbackSubmission: Equatable {
    var rating: FeedbackRating
    /// Trimmed; empty when the user wrote nothing.
    var comment: String
    /// Only ever set for a negative rating.
    var reason: FeedbackReason?
}
