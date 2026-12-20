import SwiftUI

/// What a finished assistant answer's rail needs; `nil` on a message means no rail.
struct MessageRailActions {
    var speechState: SpeechState
    var shareText: String
    var copyText: String
    var onToggleListen: () -> Void
    var onCopy: () -> Void
}

/// Vertical Listen / Copy / Share column beside a finished assistant answer (BITB-455, Android
/// `MessageActionRail`). 44 pt targets, VoiceOver labels, Listen also reads its state.
@MainActor
struct MessageActionRail: View {
    let actions: MessageRailActions

    var body: some View {
        VStack(spacing: 0) {
            listenButton
            Button(action: actions.onCopy) {
                railIcon("doc.on.doc")
            }
            .accessibilityLabel(L10n.messageCopy)
            ShareLink(item: actions.shareText) {
                railIcon("square.and.arrow.up")
            }
            .accessibilityLabel(L10n.messageShare)
        }
        .accessibilityElement(children: .contain)
    }

    private var listenButton: some View {
        Button(action: actions.onToggleListen) {
            railIcon(listenSymbol)
        }
        .accessibilityLabel(listenLabel)
        .accessibilityValue(listenStateText)
    }

    private var listenSymbol: String {
        switch actions.speechState {
        case .idle: return "speaker.wave.2"
        case .speaking: return "pause"
        case .paused: return "play"
        }
    }

    private var listenLabel: String {
        return MessageRailLabels.listenLabel(for: actions.speechState)
    }

    private var listenStateText: String {
        return MessageRailLabels.listenStateText(for: actions.speechState)
    }

    private func railIcon(_ name: String) -> some View {
        Image(systemName: name)
            .font(.body)
            .foregroundStyle(Theme.onSurfaceVariant)
            .frame(minWidth: 44, minHeight: 44)
            .contentShape(Rectangle())
    }
}

/// The accessible names of the Listen button per state (Android `ListenButton`).
enum MessageRailLabels {
    static func listenLabel(for state: SpeechState) -> String {
        switch state {
        case .idle: return L10n.messageListen
        case .speaking: return L10n.messagePauseListening
        case .paused: return L10n.messageResumeListening
        }
    }

    static func listenStateText(for state: SpeechState) -> String {
        switch state {
        case .idle: return L10n.messageStateIdle
        case .speaking: return L10n.messageStateListening
        case .paused: return L10n.messageStatePaused
        }
    }
}
