import SwiftUI

/// "Looking for a faith community?" with Find a Church and a close button. The banner above the
/// input (after the third exchange) and the inline card in the message list (after Find a Church) are
/// the same view, like Android `ChurchFinderBanner`. Layout uses leading/trailing, so it mirrors
/// in Arabic; the close button is 44 pt and the text wraps at the largest Dynamic Type size.
@MainActor
struct ChurchFinderBannerView: View {
    let onFind: () -> Void
    let onDismiss: () -> Void

    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            Image(systemName: "mappin.and.ellipse")
                .foregroundStyle(Theme.primary)
                .frame(width: 24, height: 44)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 0) {
                Text(L10n.churchBannerText)
                    .font(.footnote)
                    .foregroundStyle(Theme.onPrimaryContainer)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.top, 10)
                Button(action: onFind) {
                    Text(L10n.churchFind)
                        .font(.subheadline.weight(.semibold))
                        .frame(minHeight: 44, alignment: .leading)
                }
                .buttonStyle(.plain)
                .foregroundStyle(Theme.primary)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            Button(action: onDismiss) {
                Image(systemName: "xmark")
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Theme.onPrimaryContainer)
                    .frame(minWidth: 44, minHeight: 44)
            }
            .accessibilityLabel(L10n.churchDismiss)
        }
        .padding(.horizontal, 12)
        .background(Theme.primaryContainer, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
        .accessibilityElement(children: .contain)
    }
}
