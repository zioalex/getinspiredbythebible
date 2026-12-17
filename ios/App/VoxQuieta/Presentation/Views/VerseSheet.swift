import SwiftUI

/// Bottom sheet with the text of a tapped citation in the selected translation.
@MainActor
struct VerseSheet: View {
    @State private var model: VerseSheetViewModel
    @Environment(\.dismiss) private var dismiss

    init(model: VerseSheetViewModel) {
        _model = State(initialValue: model)
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    switch model.state {
                    case .loading:
                        HStack(spacing: 8) {
                            ProgressView()
                            Text(L10n.verseLoading)
                        }
                    case .loaded(let text):
                        Text(text)
                            .font(.title3)
                            .textSelection(.enabled)
                        if let name = model.translationName {
                            Text(name)
                                .font(.footnote)
                                .foregroundStyle(.secondary)
                        }
                    case .failed:
                        Text(L10n.verseFailed)
                            .foregroundStyle(.secondary)
                        Button(L10n.verseRetry) {
                            Task { await model.load() }
                        }
                        .buttonStyle(.bordered)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding()
            }
            .navigationTitle(model.target.title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button(L10n.done) { dismiss() }
                }
            }
        }
        .presentationDetents([.medium, .large])
        .task { await model.load() }
    }
}
