import SwiftUI

/// A wrapping layout: children flow left to right (right to left in Arabic) and wrap to new rows.
/// A child is proposed at most the full width, so a long chip wraps its text instead of overflowing.
struct FlowLayout: Layout {
    var spacing: CGFloat = 8

    private func sizes(_ subviews: Subviews, width: CGFloat?) -> [CGSize] {
        return subviews.map { $0.sizeThatFits(ProposedViewSize(width: width, height: nil)) }
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let width = proposal.width
        let packed = FlowPacking.place(
            sizes: sizes(subviews, width: width),
            maxWidth: width ?? .infinity,
            spacing: spacing
        )
        return packed.size
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let packed = FlowPacking.place(
            sizes: sizes(subviews, width: bounds.width),
            maxWidth: bounds.width,
            spacing: spacing
        )
        let rightToLeft = subviews.layoutDirection == .rightToLeft
        for (index, subview) in subviews.enumerated() {
            let frame = packed.frames[index]
            let x = rightToLeft ? bounds.maxX - frame.maxX : bounds.minX + frame.minX
            subview.place(
                at: CGPoint(x: x, y: bounds.minY + frame.minY),
                anchor: .topLeading,
                proposal: ProposedViewSize(width: frame.width, height: frame.height)
            )
        }
    }
}

/// Suggested follow-up questions under the latest answer (BITB-438). Same look as the welcome
/// starter chips; tapping one sends its text.
@MainActor
struct FollowUpChipsView: View {
    let suggestions: [String]
    let onSelect: (String) -> Void

    var body: some View {
        FlowLayout(spacing: 8) {
            ForEach(Array(suggestions.enumerated()), id: \.offset) { _, suggestion in
                Button { onSelect(suggestion) } label: {
                    Text(suggestion)
                        .font(.subheadline)
                        .foregroundStyle(Theme.onSurface)
                        .multilineTextAlignment(.leading)
                        .frame(minHeight: 44)
                        .padding(.horizontal, 12)
                        .background(Theme.surface, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                        .overlay {
                            RoundedRectangle(cornerRadius: 12, style: .continuous)
                                .strokeBorder(Theme.primary.opacity(0.3), lineWidth: 1)
                        }
                        .contentShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                }
                .buttonStyle(.plain)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .contain)
        .accessibilityLabel(L10n.followUpsLabel)
    }
}

/// The "switch the app language?" banner above the input bar (BITB-438).
@MainActor
struct LanguageSwitchBannerView: View {
    let languageName: String
    let onSwitch: () -> Void
    let onDismiss: () -> Void

    var body: some View {
        HStack(alignment: .center, spacing: 8) {
            Image(systemName: "globe")
                .foregroundStyle(Theme.tertiary)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 0) {
                Text(L10n.languageSwitchText(languageName))
                    .font(.footnote)
                    .foregroundStyle(Theme.onTertiaryContainer)
                    .fixedSize(horizontal: false, vertical: true)
                Button(action: onSwitch) {
                    Text(L10n.languageSwitchSwitch)
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(Theme.tertiary)
                        .frame(minHeight: 44, alignment: .leading)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
            Button(action: onDismiss) {
                Image(systemName: "xmark")
                    .font(.footnote)
                    .foregroundStyle(Theme.onTertiaryContainer)
                    .frame(minWidth: 44, minHeight: 44)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(L10n.languageSwitchDismiss)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 4)
        .background(Theme.tertiaryContainer, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
        .accessibilityElement(children: .contain)
    }
}
