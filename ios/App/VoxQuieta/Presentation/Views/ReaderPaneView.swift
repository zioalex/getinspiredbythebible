import SwiftUI

/// The verse reader pane of the wide layout (BITB-428): the chapter of the tapped reference beside
/// the conversation, with previous and next chapter and the translation picker. Empty until a
/// reference is tapped. Narrower windows use the sheet (`VerseSheet`) instead.
@MainActor
struct ReaderPaneView: View {
    let shell: ChatShellModel
    let environment: AppEnvironment

    /// What the pane's load task depends on. The model's identity is part of it, so tapping the same
    /// reference again (a fresh model) still loads, while a layout change (same model, same key)
    /// does not.
    private struct LoadID: Equatable {
        let model: ObjectIdentifier
        let key: VerseSheetViewModel.ReaderLoadKey
    }

    private func loadID(for model: VerseSheetViewModel) -> LoadID {
        return LoadID(
            model: ObjectIdentifier(model),
            key: VerseSheetViewModel.ReaderLoadKey(
                targetId: model.target.id,
                translation: environment.preferences.preferredTranslation,
                language: environment.preferences.languageCode
            )
        )
    }

    private var title: String {
        guard let model = shell.readerModel else { return L10n.readerPane }
        if case .loaded(let chapter) = model.state {
            return chapter.header
        }
        return model.target.title
    }

    var body: some View {
        NavigationStack {
            content
                .navigationTitle(title)
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button { shell.showTranslations = true } label: {
                            Image(systemName: "book")
                                .frame(minWidth: 44, minHeight: 44)
                        }
                        .accessibilityLabel(L10n.translationSection)
                    }
                    ToolbarItemGroup(placement: .bottomBar) {
                        Button { goToNeighbour(.previous) } label: {
                            Image(systemName: "chevron.backward")
                        }
                        .disabled(!(shell.readerModel?.canShowPreviousChapter ?? false))
                        .accessibilityLabel(L10n.readerPreviousChapter)
                        Spacer()
                        Button { goToNeighbour(.next) } label: {
                            Image(systemName: "chevron.forward")
                        }
                        .disabled(shell.readerModel == nil)
                        .accessibilityLabel(L10n.readerNextChapter)
                    }
                }
                .vqNavigationBar()
        }
        .vqScreen()
    }

    @ViewBuilder
    private var content: some View {
        if let model = shell.readerModel {
            ChapterReaderContent(model: model)
                .task(id: loadID(for: model)) { await model.loadIfNeeded() }
        } else {
            ContentUnavailableView(
                L10n.readerEmptyTitle,
                systemImage: "book",
                description: Text(L10n.readerEmptyBody)
            )
        }
    }

    /// Points the reader at the neighbouring chapter; the load task above fetches it.
    private func goToNeighbour(_ direction: VerseSheetViewModel.ChapterStep) {
        shell.readerModel?.selectNeighbourChapter(direction)
    }
}
