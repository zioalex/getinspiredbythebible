import SwiftUI

/// Asked before the first message is sent (BITB-530, App Review Guideline 5.1.2(i)): what is sent,
/// which AI services receive it and why. Both buttons stay outside the scrolling text, so they are
/// reachable at every Dynamic Type size.
@MainActor
struct AIConsentSheet: View {
    /// Allow and send.
    let onAllow: () -> Void
    /// Not now (a swipe down is handled by the sheet's binding).
    let onDecline: () -> Void
    /// The privacy policy page; nil hides the link (no web address configured).
    let privacyURL: URL?

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    Text(L10n.aiConsentTitle)
                        .font(Theme.serif(.title2, weight: .semibold))
                        .foregroundStyle(Theme.onBackground)
                        .accessibilityAddTraits(.isHeader)
                    paragraph(L10n.aiConsentBody)
                    serviceRow(L10n.aiConsentOpenRouter)
                    serviceRow(L10n.aiConsentAzure)
                    serviceRow(L10n.aiConsentOpenAI)
                    paragraph(L10n.aiConsentChoice)
                    if let url = privacyURL {
                        Link(L10n.privacy, destination: url)
                            .frame(minHeight: 44)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .scrollBounceBehavior(.basedOnSize)
            VStack(spacing: 8) {
                Button(action: onAllow) {
                    Text(L10n.aiConsentAllow)
                        .frame(maxWidth: .infinity, minHeight: 44)
                }
                .buttonStyle(.borderedProminent)
                Button(action: onDecline) {
                    Text(L10n.aiConsentNotNow)
                        .frame(maxWidth: .infinity, minHeight: 44)
                }
                .buttonStyle(.bordered)
            }
        }
        .padding(20)
        .background(Theme.background.ignoresSafeArea())
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
    }

    private func paragraph(_ text: String) -> some View {
        return Text(text)
            .font(.body)
            .foregroundStyle(Theme.onSurface)
            .fixedSize(horizontal: false, vertical: true)
    }

    /// One service; VoiceOver reads the text without the bullet.
    private func serviceRow(_ text: String) -> some View {
        return HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text(verbatim: "\u{2022}")
                .foregroundStyle(Theme.onSurface)
                .accessibilityHidden(true)
            paragraph(text)
        }
    }
}
