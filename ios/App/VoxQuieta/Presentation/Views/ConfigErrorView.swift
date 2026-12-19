import SwiftUI

/// Shown instead of the chat when the build has no API base address or Turnstile site key.
/// Release builds are always configured (the TestFlight workflow checks it), so users only see the
/// generic error text; the missing setting names appear in debug builds only, as plain text that
/// is deliberately outside the string catalog.
@MainActor
struct ConfigErrorView: View {
    let missing: [String]

    var body: some View {
        VStack(spacing: 16) {
            Image(systemName: "exclamationmark.triangle")
                .font(.largeTitle)
                .foregroundStyle(.orange)
                .accessibilityHidden(true)
            Text(L10n.errorGeneric)
                .font(.title2.weight(.semibold))
                .multilineTextAlignment(.center)
            #if DEBUG
            if !missing.isEmpty {
                Text(verbatim: "Missing build settings: " + missing.joined(separator: ", "))
                    .font(.footnote.monospaced())
                    .multilineTextAlignment(.center)
                    .foregroundStyle(.secondary)
            }
            #endif
        }
        .padding(24)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .accessibilityElement(children: .combine)
        .vqScreen()
    }
}
