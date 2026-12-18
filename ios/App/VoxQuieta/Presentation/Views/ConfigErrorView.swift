import SwiftUI

/// Shown instead of the chat when the build has no API base address or Turnstile site key.
@MainActor
struct ConfigErrorView: View {
    let missing: [String]

    var body: some View {
        VStack(spacing: 16) {
            Image(systemName: "exclamationmark.triangle")
                .font(.largeTitle)
                .foregroundStyle(.orange)
                .accessibilityHidden(true)
            Text(L10n.configErrorTitle)
                .font(.title2.weight(.semibold))
                .multilineTextAlignment(.center)
            Text(L10n.configErrorBody)
                .font(.body)
                .multilineTextAlignment(.center)
            if !missing.isEmpty {
                Text(L10n.configErrorMissing(missing.joined(separator: ", ")))
                    .font(.footnote.monospaced())
                    .multilineTextAlignment(.center)
                    .foregroundStyle(.secondary)
            }
        }
        .padding(24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .accessibilityElement(children: .combine)
    }
}
