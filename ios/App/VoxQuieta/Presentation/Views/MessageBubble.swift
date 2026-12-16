import SwiftUI

/// One chat message. Assistant replies render server citation spans as tappable verse links.
@MainActor
struct MessageBubble: View {
    let message: ChatMessage
    let onCitationTap: (VerseTarget) -> Void

    private var isUser: Bool {
        return message.role == .user
    }

    var body: some View {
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

    private var bubble: some View {
        VStack(alignment: .leading, spacing: 6) {
            if message.isStreaming && message.content.isEmpty {
                HStack(spacing: 8) {
                    ProgressView()
                    Text(L10n.thinking)
                        .font(.body)
                        .foregroundStyle(.secondary)
                }
                .accessibilityElement(children: .combine)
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
                .accessibilityHint(L10n.verseLinkHint)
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
