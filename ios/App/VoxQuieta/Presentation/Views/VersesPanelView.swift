import SwiftUI
import VoxQuietaCore

/// Verses panel (BITB-429 P3), mirrors Android `VersesPanel.kt`: a "Cited" / "All Related (N)"
/// segmented control over the conversation's verses; a row opens the chapter reader.
@MainActor
struct VersesPanelView: View {
    enum Filter: Hashable {
        case cited
        case allRelated
    }

    private let lists: VersesPanelLists
    private let makeSheetModel: (VerseTarget) -> VerseSheetViewModel
    /// When set (the wide layout), a row hands its verse to the reader pane and closes the panel
    /// instead of opening the chapter in a nested sheet (BITB-428).
    private let onOpenVerse: ((VerseTarget) -> Void)?
    @State private var filter: Filter = .cited
    @State private var selected: VerseTarget?
    @Environment(\.dismiss) private var dismiss

    init(
        lists: VersesPanelLists,
        makeSheetModel: @escaping (VerseTarget) -> VerseSheetViewModel,
        onOpenVerse: ((VerseTarget) -> Void)? = nil
    ) {
        self.lists = lists
        self.makeSheetModel = makeSheetModel
        self.onOpenVerse = onOpenVerse
    }

    private var shown: [Verse] {
        return filter == .cited ? lists.cited : lists.allRelated
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 12) {
                Picker(L10n.versesTitle, selection: $filter) {
                    Text(L10n.versesFilterCited).tag(Filter.cited)
                    Text(L10n.versesFilterAllRelated(lists.allRelated.count)).tag(Filter.allRelated)
                }
                .pickerStyle(.segmented)
                .padding(.horizontal)

                if shown.isEmpty {
                    Text(L10n.versesEmpty)
                        .font(.body)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                        .frame(maxWidth: .infinity, maxHeight: .infinity)
                        .padding()
                } else {
                    List(shown, id: \.versePanelKey) { verse in
                        Button {
                            let target = VerseTarget(verse: verse)
                            if let onOpenVerse = onOpenVerse {
                                onOpenVerse(target)
                                dismiss()
                            } else {
                                selected = target
                            }
                        } label: {
                            VerseRow(verse: verse)
                        }
                        .buttonStyle(.plain)
                        .listRowBackground(Theme.surface)
                    }
                    .listStyle(.plain)
                    .scrollContentBackground(.hidden)
                }
            }
            .navigationTitle(L10n.versesTitle)
            .navigationBarTitleDisplayMode(.inline)
            .vqNavigationBar()
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button(L10n.done) { dismiss() }
                }
            }
        }
        .vqScreen()
        .presentationDetents([.medium, .large])
        .sheet(item: $selected) { target in
            VerseSheet(model: makeSheetModel(target))
        }
    }
}

extension Verse {
    /// Stable row identity inside the panel (the lists are already de-duplicated by it).
    var versePanelKey: String {
        return VerseList.key(self)
    }
}

@MainActor
private struct VerseRow: View {
    let verse: Verse

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(verse.reference)
                .font(.headline)
            if !VerseList.isPlaceholder(verse.text) {
                Text(verse.text)
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .lineLimit(3)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}
