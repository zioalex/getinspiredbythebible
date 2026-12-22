import SwiftUI

/// The one-time "Why Vox Quieta" intro (BITB-444). Mirrors Android `AboutIntroBottomSheet`: title,
/// body, Continue, and Read more which opens the website About page. Shown once per install.
@MainActor
struct AboutIntroSheet: View {
    /// Continue, or a swipe down: the intro counts as seen.
    let onContinue: () -> Void
    /// Opens the About page; nil hides the button (no web address configured).
    let aboutURL: URL?
    @Environment(\.openURL) private var openURL

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    Text(L10n.aboutIntroTitle)
                        .font(Theme.serif(.title2, weight: .semibold))
                        .foregroundStyle(Theme.onBackground)
                        .accessibilityAddTraits(.isHeader)
                    Text(L10n.aboutIntroBody)
                        .font(.body)
                        .foregroundStyle(Theme.onSurface)
                        .fixedSize(horizontal: false, vertical: true)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .scrollBounceBehavior(.basedOnSize)
            HStack {
                Button(L10n.aboutIntroContinue, action: onContinue)
                    .frame(minHeight: 44)
                Spacer()
                if let url = aboutURL {
                    Button(L10n.aboutIntroReadMore) {
                        openURL(url)
                        onContinue()
                    }
                    .buttonStyle(.borderedProminent)
                    .frame(minHeight: 44)
                }
            }
        }
        .padding(20)
        .background(Theme.background.ignoresSafeArea())
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
    }
}
