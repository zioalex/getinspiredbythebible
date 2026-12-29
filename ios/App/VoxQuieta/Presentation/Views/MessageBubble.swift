import SwiftUI
import VoxQuietaCore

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
    /// Listen / Copy / Share beside a finished assistant answer (BITB-455); nil shows no rail.
    var rail: MessageRailActions?

    private var isUser: Bool {
        return message.role == .user
    }

    /// The text used for VoiceOver and the emptiness checks: assistant text without the machine trailer and the `**bold**` markers (BITB-448)
    /// (`<!-- VERSES: ... -->`, also a half-received one). The stored content stays raw (BITB-446).
    private var displayContent: String {
        return isUser ? message.content : MessageText.plainText(message.content, isStreaming: message.isStreaming)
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
                        if let rail = rail {
                            Spacer(minLength: 4)
                            MessageActionRail(actions: rail)
                        } else {
                            Spacer(minLength: 40)
                        }
                    }
                }
            }
            // The text of each cited verse, under the answer, as on Android and web (BITB-550).
            ForEach(message.verseCards, id: \.versePanelKey) { verse in
                InlineVerseCard(verse: verse) { onCitationTap(VerseTarget(verse: verse)) }
            }
            if let feedback = feedback {
                FeedbackControlsView(model: feedback)
            }
        }
    }

    /// A reply that is only a crisis card (no text yet, or none at all) shows no empty bubble.
    private var showsBubble: Bool {
        if message.crisis != nil && !message.isStreaming && displayContent.isEmpty {
            return false
        }
        return true
    }

    private var bubble: some View {
        VStack(alignment: .leading, spacing: 6) {
            if message.isStreaming && displayContent.isEmpty {
                ProgressView()
            } else {
                content
            }
            if message.isInterrupted && message.kind == .normal {
                Text(L10n.responseStopped)
                    .font(.caption)
                    .foregroundStyle(Theme.onSurfaceVariant)
            }
        }
        .padding(12)
        .foregroundStyle(textColor)
        .background(background, in: RoundedRectangle(cornerRadius: Theme.bubbleRadius, style: .continuous))
        .overlay {
            if showsOutline {
                RoundedRectangle(cornerRadius: Theme.bubbleRadius, style: .continuous)
                    .strokeBorder(Theme.outlineVariant, lineWidth: 1)
            }
        }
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
        if hasCitationLinks || message.isStreaming && displayContent.isEmpty {
            return roleLabel
        }
        return roleLabel + ": " + displayContent
    }

    @ViewBuilder
    private var content: some View {
        if isUser {
            Text(displayContent)
                .font(.body)
                .textSelection(.enabled)
        } else if message.citations.isEmpty {
            // No verse links: still rendered, so quoted passages are coloured, and selectable.
            Text(MessageText.render(content: message.content, citations: [], isStreaming: message.isStreaming).attributed)
                .font(.body)
                .textSelection(.enabled)
        } else {
            // Verse links take the amber tint.
            let rendered = MessageText.render(content: message.content, citations: message.citations, isStreaming: message.isStreaming)
            Text(rendered.attributed)
                .font(.body)
                .tint(Theme.tertiary)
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
            return Theme.errorContainer
        }
        if message.kind == .notice {
            return Theme.tertiaryContainer
        }
        return isUser ? Theme.primaryContainer : Theme.surface
    }

    private var textColor: Color {
        if message.kind == .error {
            return Theme.onErrorContainer
        }
        if message.kind == .notice {
            return Theme.onTertiaryContainer
        }
        return isUser ? Theme.onPrimaryContainer : Theme.onSurface
    }

    /// Assistant replies sit on a white surface with a thin outline; the other bubbles are tinted fills.
    private var showsOutline: Bool {
        return !isUser && message.kind == .normal
    }
}

/// One cited verse with its text; tapping it opens the chapter at that verse.
@MainActor
private struct InlineVerseCard: View {
    let verse: Verse
    let onTap: () -> Void

    var body: some View {
        Button(action: onTap) {
            VStack(alignment: .leading, spacing: 4) {
                HStack(alignment: .firstTextBaseline) {
                    Text(verse.reference)
                        .font(.subheadline.weight(.semibold))
                    Spacer(minLength: 8)
                    Text(verse.translation.uppercased())
                        .font(.caption2)
                }
                .foregroundStyle(Theme.tertiary)
                Text(verse.text)
                    .font(.body.italic())
                    .foregroundStyle(Theme.onSurface)
                    .multilineTextAlignment(.leading)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(12)
            .background(Theme.surface, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
            .overlay {
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .strokeBorder(Theme.tertiary.opacity(0.4), lineWidth: 1)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityElement(children: .combine)
    }
}
