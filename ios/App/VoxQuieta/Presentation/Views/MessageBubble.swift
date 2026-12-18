import SwiftUI

/// One chat message. Assistant replies render server citation spans as tappable verse links.
@MainActor
struct MessageBubble: View {
    let message: ChatMessage
    let onCitationTap: (VerseTarget) -> Void
    /// Rating controls for this message; nil when the thumbs do not apply (user messages, notices,
    /// replies with no server id).
    var feedback: FeedbackViewModel?
    /// The language the card's country names are shown in.
    var languageCode: String = "en"
    var onCrisisCountry: (String) -> Void = { _ in }

    private var isUser: Bool {
        return message.role == .user
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // The crisis card sits above the answer, full width.
            if !isUser, let crisis = message.crisis {
                CrisisCardView(resources: crisis, languageCode: languageCode, onCountrySelected: onCrisisCountry)
            }
            if showsBubble {
                HStack(alignment: .top, spacing: 0) {
                    if isUser {
                        Spacer(minLength: 40)
                    }
                    bubble
                    if !isUser {
                        Spacer(minLength: 40)
                    }
                }
            }
            if let feedback = feedback {
                FeedbackControlsView(model: feedback)
            }
        }
    }

    /// A reply that is only a crisis card (no text yet, or none at all) shows no empty bubble.
    private var showsBubble: Bool {
        if message.crisis != nil && !message.isStreaming && message.content.isEmpty {
            return false
        }
        return true
    }

    private var bubble: some View {
        VStack(alignment: .leading, spacing: 6) {
            if message.isStreaming && message.content.isEmpty {
                ProgressView()
            } else {
                content
            }
            if message.isInterrupted && message.kind == .normal {
                Text(L10n.responseStopped)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
        .padding(12)
        .background(background, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
        .accessibilityElement(children: hasCitationLinks ? .contain : .combine)
        .accessibilityLabel(accessibilityText)
    }

    private var hasCitationLinks: Bool {
        return !isUser && !message.citations.isEmpty
    }

    private var roleLabel: String {
        return isUser ? L10n.youSaid : L10n.assistantSaid
    }

    /// A message with verse links keeps its text as a child (so the links stay reachable) and
    /// only names the speaker; any other message is one element that reads speaker and text.
    private var accessibilityText: String {
        if hasCitationLinks || message.isStreaming && message.content.isEmpty {
            return roleLabel
        }
        return roleLabel + ": " + message.content
    }

    @ViewBuilder
    private var content: some View {
        if isUser || message.citations.isEmpty {
            Text(message.content)
                .font(.body)
                .textSelection(.enabled)
        } else {
            let rendered = MessageText.render(content: message.content, citations: message.citations)
            Text(rendered.attributed)
                .font(.body)
                .environment(\.openURL, OpenURLAction { url in
                    if let target = rendered.target(for: url) {
                        onCitationTap(target)
                        return .handled
                    }
                    return .discarded
                })
        }
    }

    private var background: Color {
        if message.kind == .error {
            return Color.red.opacity(0.15)
        }
        if message.kind == .notice {
            return Color.orange.opacity(0.15)
        }
        return isUser ? Color.accentColor.opacity(0.18) : Color(.secondarySystemBackground)
    }
}
