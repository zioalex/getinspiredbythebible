import SwiftUI

/// The "What's New" sheet (BITB-444): the release's curated notes in the UI language (English
/// fallback), Got it, and See all which opens the full release history on the website. Mirrors
/// Android `WhatsNewBottomSheet`.
@MainActor
struct WhatsNewSheet: View {
    let entry: WhatsNewEntry
    let languageCode: String
    let onDismiss: () -> Void
    /// Opens the web changelog; nil hides the button.
    let seeAllURL: URL?
    @Environment(\.openURL) private var openURL

    private var lines: [WhatsNewLine] {
        return WhatsNew.lines(from: WhatsNew.pickNotes(entry, language: languageCode))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    Text(L10n.whatsNewTitle)
                        .font(Theme.serif(.title2, weight: .semibold))
                        .foregroundStyle(Theme.onBackground)
                        .accessibilityAddTraits(.isHeader)
                    Text(verbatim: entry.version)
                        .font(.headline)
                        .foregroundStyle(Theme.primary)
                    ForEach(Array(lines.enumerated()), id: \.offset) { _, line in
                        row(line)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .scrollBounceBehavior(.basedOnSize)
            HStack {
                Button(L10n.whatsNewDismiss, action: onDismiss)
                    .buttonStyle(.borderedProminent)
                    .frame(minHeight: 44)
                Spacer()
                if let url = seeAllURL {
                    Button(L10n.whatsNewSeeAll) {
                        openURL(url)
                        onDismiss()
                    }
                    .frame(minHeight: 44)
                }
            }
        }
        .padding(20)
        .background(Theme.background.ignoresSafeArea())
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
    }

    @ViewBuilder
    private func row(_ line: WhatsNewLine) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            if line.isBullet {
                Text(verbatim: "\u{2022}")
                    .foregroundStyle(Theme.primary)
                    .accessibilityHidden(true)
            }
            Text(rendered(line.text))
                .font(.body)
                .foregroundStyle(Theme.onSurface)
                .fixedSize(horizontal: false, vertical: true)
        }
    }

    /// Inline markdown (links, bold) when it parses, the plain line otherwise.
    private func rendered(_ text: String) -> AttributedString {
        let options = AttributedString.MarkdownParsingOptions(interpretedSyntax: .inlineOnlyPreservingWhitespace)
        return (try? AttributedString(markdown: text, options: options)) ?? AttributedString(text)
    }
}
