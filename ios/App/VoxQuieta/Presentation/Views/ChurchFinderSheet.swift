import SwiftUI

/// The church finder (BITB-439). Mirrors Android `ChurchFinderBottomSheet`: a typed city or place
/// (no device location and no permission prompt), a Search button, and loading / empty / error /
/// results below. Opening a website or composing an email goes through the system.
@MainActor
struct ChurchFinderSheet: View {
    @State private var model: ChurchFinderViewModel
    @Environment(\.dismiss) private var dismiss
    @FocusState private var locationFocused: Bool

    init(model: ChurchFinderViewModel) {
        _model = State(initialValue: model)
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    searchField
                    searchButton
                    Divider()
                    results
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
            }
            .scrollDismissesKeyboard(.interactively)
            .background(Theme.background.ignoresSafeArea())
            .navigationTitle(L10n.churchFind)
            .navigationBarTitleDisplayMode(.inline)
            .vqNavigationBar()
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button {
                        dismiss()
                    } label: {
                        Image(systemName: "xmark")
                            .frame(minWidth: 44, minHeight: 44)
                    }
                    .accessibilityLabel(L10n.churchClose)
                }
            }
        }
        .vqScreen()
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
        .onDisappear { model.reset() }
    }

    private var searchField: some View {
        VStack(alignment: .leading, spacing: 4) {
            TextField(L10n.churchSearchPlaceholder, text: $model.location)
                .textInputAutocapitalization(.words)
                .autocorrectionDisabled()
                .accessibilityLabel(L10n.churchSearchPlaceholder)
                .submitLabel(.search)
                .focused($locationFocused)
                .onSubmit { startSearch() }
                .padding(12)
                .background(Theme.surface, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                .overlay {
                    RoundedRectangle(cornerRadius: 10, style: .continuous)
                        .strokeBorder(model.showsLocationError ? Theme.error : Theme.outline, lineWidth: 1)
                }
            if model.showsLocationError {
                Text(L10n.churchLocationRequired)
                    .font(.footnote)
                    .foregroundStyle(Theme.error)
            } else {
                Text(L10n.churchSearchHint)
                    .font(.footnote)
                    .foregroundStyle(Theme.onSurfaceVariant)
            }
        }
    }

    private var searchButton: some View {
        Button(action: startSearch) {
            Group {
                if model.isLoading {
                    ProgressView()
                } else {
                    Text(L10n.churchSearchButton)
                }
            }
            .frame(maxWidth: .infinity, minHeight: 44)
        }
        .buttonStyle(.borderedProminent)
        .disabled(!model.canSearch)
        .accessibilityLabel(L10n.churchSearchButton)
    }

    private func startSearch() {
        locationFocused = false
        Task { await model.search() }
    }

    @ViewBuilder
    private var results: some View {
        switch model.state {
        case .idle:
            Text(L10n.churchEnterLocation)
                .font(.subheadline)
                .foregroundStyle(Theme.onSurfaceVariant)
                .frame(maxWidth: .infinity, alignment: .center)
                .padding(.vertical, 8)
        case .loading:
            ProgressView()
                .frame(maxWidth: .infinity, minHeight: 100)
        case .failed(let message):
            VStack(alignment: .leading, spacing: 4) {
                Text(message)
                    .font(.subheadline)
                    .foregroundStyle(Theme.error)
                Button(L10n.feedbackRetry) { startSearch() }
                    .frame(minHeight: 44)
            }
        case .loaded(let churches):
            if churches.isEmpty {
                VStack(spacing: 4) {
                    Text(L10n.churchNoneFound)
                        .font(.subheadline)
                    Text(L10n.churchNoneHint)
                        .font(.footnote)
                        .foregroundStyle(Theme.onSurfaceVariant)
                        .multilineTextAlignment(.center)
                }
                .frame(maxWidth: .infinity)
                .padding(.vertical, 16)
                .accessibilityElement(children: .combine)
            } else {
                LazyVStack(alignment: .leading, spacing: 0) {
                    ForEach(Array(churches.enumerated()), id: \.offset) { _, church in
                        ChurchRow(church: church)
                    }
                }
            }
        }
    }
}

/// One church: name, where it is, and Website / Email buttons when the directory has them.
@MainActor
private struct ChurchRow: View {
    let church: Church
    @Environment(\.openURL) private var openURL

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(church.name)
                .font(.body.weight(.semibold))
                .foregroundStyle(Theme.onSurface)
                .accessibilityAddTraits(.isHeader)
            if !church.locationLine.isEmpty {
                Text(church.locationLine)
                    .font(.footnote)
                    .foregroundStyle(Theme.onSurfaceVariant)
            }
            if let address = church.address {
                Text(address)
                    .font(.footnote)
                    .foregroundStyle(Theme.onSurfaceVariant)
            }
            HStack(spacing: 16) {
                if let url = ChurchLinks.websiteURL(church.website) {
                    Button(L10n.churchWebsite) { openURL(url) }
                        .font(.footnote.weight(.semibold))
                        .frame(minHeight: 44)
                        .accessibilityLabel("\(L10n.churchWebsite), \(church.name)")
                }
                if let url = ChurchLinks.emailURL(church.email) {
                    Button(L10n.churchEmail) { openURL(url) }
                        .font(.footnote.weight(.semibold))
                        .frame(minHeight: 44)
                        .accessibilityLabel("\(L10n.churchEmail), \(church.name)")
                }
            }
            Divider()
        }
        .padding(.vertical, 4)
        .accessibilityElement(children: .contain)
    }
}
