import SwiftUI

/// Chapter reader (BITB-429 P3), mirrors Android `VerseDetailBottomSheet`: the chapter of a tapped
/// citation opens in the user's translation, with a header (book, chapter, translation chip), the
/// cited text in a highlighted quote, and the whole chapter with the cited range highlighted and
/// scrolled into view.
@MainActor
struct VerseSheet: View {
    @State private var model: VerseSheetViewModel
    @Environment(\.dismiss) private var dismiss

    init(model: VerseSheetViewModel) {
        _model = State(initialValue: model)
    }

    var body: some View {
        NavigationStack {
            ChapterReaderContent(model: model)
                .navigationTitle(model.target.title)
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) {
                        Button(L10n.done) { dismiss() }
                    }
                }
                .vqNavigationBar()
        }
        .vqScreen()
        .presentationDetents([.medium, .large])
        .task { await model.load() }
    }
}

/// The chapter reader's body: a spinner, the chapter, or the failure with a retry. Shared by the
/// sheet and the iPad reader pane (BITB-428).
@MainActor
struct ChapterReaderContent: View {
    let model: VerseSheetViewModel

    var body: some View {
        switch model.state {
        case .loading:
            ProgressView()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        case .loaded(let chapter):
            // A new chapter, translation or cited verse remounts the reader, so it scrolls again.
            ChapterReaderView(chapter: chapter)
                .id(chapter.header + "|" + chapter.translationLabel + "|" + String(chapter.scrollTarget ?? 0))
        case .failed(let kind):
            VStack(spacing: 12) {
                Text(kind == .offline ? L10n.errorOffline : L10n.verseFailed)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                Button(L10n.verseReadChapter) {
                    Task { await model.load() }
                }
                .buttonStyle(.bordered)
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .padding()
        }
    }
}

@MainActor
struct ChapterReaderView: View {
    let chapter: ChapterContent

    var body: some View {
        // Header and quote scroll with the verses, so a large text size can never squeeze the
        // chapter list down to nothing.
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    header
                    if let quote = chapter.quote {
                        Text(quote)
                            .font(Theme.quoteFont())
                            .textSelection(.enabled)
                            .frame(maxWidth: .infinity, alignment: .leading)
                            .padding(12)
                            .background(Theme.primaryContainer, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                    }
                    VStack(alignment: .leading, spacing: 8) {
                        ForEach(chapter.verses, id: \.verse) { verse in
                            ChapterVerseRow(verse: verse, isHighlighted: chapter.highlighted.contains(verse.verse))
                                .id(verse.verse)
                        }
                    }
                }
                .padding(.horizontal)
                .padding(.vertical, 8)
            }
            .onAppear {
                scrollToTarget(proxy)
                // Once more after layout: one scroll call alone can land before the rows have a size.
                DispatchQueue.main.async {
                    scrollToTarget(proxy)
                }
            }
            .task {
                try? await Task.sleep(nanoseconds: 200_000_000)
                scrollToTarget(proxy)
            }
        }
    }

    private var header: some View {
        HStack(alignment: .firstTextBaseline) {
            Text(chapter.header)
                .font(.title2.weight(.semibold))
                .accessibilityAddTraits(.isHeader)
            Spacer()
            if !chapter.translationLabel.isEmpty {
                Text(chapter.translationLabel)
                    .font(.caption.weight(.semibold))
                    .padding(.horizontal, 10)
                    .padding(.vertical, 4)
                    .background(Theme.surfaceVariant, in: Capsule())
            }
        }
    }

    private func scrollToTarget(_ proxy: ScrollViewProxy) {
        if let target = chapter.scrollTarget {
            proxy.scrollTo(target, anchor: .top)
        }
    }
}

@MainActor
private struct ChapterVerseRow: View {
    let verse: ChapterVerse
    let isHighlighted: Bool

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: 8) {
            Text(String(verse.verse))
                .font(.footnote.weight(isHighlighted ? .bold : .regular))
                .foregroundStyle(isHighlighted ? Theme.primary : Color.secondary)
            Text(verse.text)
                .font(.body.weight(isHighlighted ? .semibold : .regular))
                .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(6)
        .background(
            isHighlighted ? Theme.primaryContainer : Color.clear,
            in: RoundedRectangle(cornerRadius: 6, style: .continuous)
        )
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(isHighlighted ? .isSelected : [])
    }
}
