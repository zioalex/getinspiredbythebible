import Foundation
import Observation

/// Everything the chat screen keeps while the window changes shape (BITB-428): the open chat, the
/// speech engine, the sheets, the tour and the verse reader. It is created once per language
/// subtree, so a switch between the compact, medium and wide layouts (Split View, rotation,
/// Slide Over) never loses the open chat, typed text, scroll position or an open sheet.
@MainActor
@Observable
final class ChatShellModel {
    let chat: ChatViewModel
    let speech: SpeechController
    let conversations: ConversationsViewModel
    let tourTargets = TourTargets()
    /// The running spotlight tour (nil while it is not shown).
    var tour: TourFlow?

    private(set) var mode: LayoutMode = .compact
    var sidebarVisible = true

    // Sheets. History is the compact layout's menu; Settings is opened from the sidebar layouts.
    var showHistory = false
    var showSettings = false
    var showLanguages = false
    var showTranslations = false
    var showChurchFinder = false
    var showVerses = false
    var showCopied = false

    private(set) var churchHandoff = ChurchFinderHandoff()
    /// The verse shown in a sheet (compact and medium layouts).
    var verseSheetTarget: VerseTarget?
    /// The reader pane's chapter model (wide layout). Kept when the layout narrows, so widening
    /// again shows the same chapter without a reload.
    private(set) var readerModel: VerseSheetViewModel?
    /// The id of the message at the top of the list, restored after a layout change.
    var scrollAnchorId: String?
    /// The part of the conversation the list holds; kept here so a layout change does not lose it.
    private(set) var messageWindow = MessageWindow()
    @ObservationIgnored let listController = ChatListController()

    @ObservationIgnored private let makeReaderModel: (VerseTarget) -> VerseSheetViewModel

    init(
        chat: ChatViewModel,
        speech: SpeechController,
        conversations: ConversationsViewModel,
        makeReaderModel: @escaping (VerseTarget) -> VerseSheetViewModel
    ) {
        self.chat = chat
        self.speech = speech
        self.conversations = conversations
        self.makeReaderModel = makeReaderModel
        listController.onLoadEarlier = { [weak self] in self?.loadEarlierMessages() ?? false }
        listController.onUserScroll = { [weak self] id in self?.scrollAnchorId = id }
    }

    /// Holds the list's oldest message where it is while newer ones are appended.
    func pinMessageWindow() {
        var window = messageWindow
        window.pin(chat.messages.map { $0.id })
        if window != messageWindow { messageWindow = window }
    }

    /// Adds a page of older messages to the list; false when all are in it.
    func loadEarlierMessages() -> Bool {
        var window = messageWindow
        guard window.loadEarlier(chat.messages.map { $0.id }) else { return false }
        messageWindow = window
        return true
    }

    /// The window changed shape. Entering the wide layout with a verse sheet open moves its chapter
    /// into the reader pane; leaving it hides the pane but keeps its model.
    func apply(mode newMode: LayoutMode) {
        mode = newMode
        if newMode != .compact {
            showHistory = false
        }
        let reflow = ReaderPlacement.reflow(to: newMode, sheetTarget: verseSheetTarget)
        if reflow.movesSheetToPane, let target = verseSheetTarget {
            readerModel = makeReaderModel(target)
        }
        verseSheetTarget = reflow.sheetTarget
    }

    /// A verse link, a Verses panel row or a "read the chapter" action.
    func openVerse(_ target: VerseTarget) {
        switch VerseRouting.destination(for: mode) {
        case .pane:
            readerModel = makeReaderModel(target)
        case .sheet:
            verseSheetTarget = target
        }
    }

    func openConversation(id: String) {
        chat.loadConversation(id: id)
        showHistory = false
        scrollAnchorId = nil
    }

    /// A new chat; the reader pane keeps its chapter.
    func startNewChat() {
        chat.startNewChat()
        scrollAnchorId = nil
    }

    func toggleSidebar() {
        sidebarVisible.toggle()
    }

    // MARK: Church finder hand-over

    /// "Find a Church" on the banner or the inline card: the prompt turns into the inline card and
    /// the finder opens. Never set the flag while a menu sheet is still up (SwiftUI would ignore
    /// the presentation and the flag would stay true with no sheet): wait for its dismissal.
    func requestChurchFinder() {
        chat.openChurchFinder()
        if ChurchFinderHandoff.canPresentNow(menuIsShowing: showHistory || showSettings) {
            showChurchFinder = true
        } else {
            churchHandoff.request()
        }
    }

    /// The history or Settings sheet finished dismissing.
    func menuDidDismiss() {
        if churchHandoff.menuDidDismiss() {
            requestChurchFinder()
        }
    }

    /// The Settings row asked for the finder: close the menus; their dismissal opens the finder.
    func settingsFindChurch() {
        churchHandoff.request()
        showHistory = false
        showSettings = false
    }

    /// The Settings row asked to replay the tour: close the menus, then request the replay.
    func settingsShowTour(replay: () -> Void) {
        showHistory = false
        showSettings = false
        replay()
    }
}
