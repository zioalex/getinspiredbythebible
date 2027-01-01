import Foundation

/// When the church-finder prompt shows in the chat. It is offered once per chat (BITB-553), in
/// memory only (a restart or a new chat clears it; nothing is stored). Android still has the older
/// rule, which brings the card back, until BITB-555.
///
/// - the banner above the input appears after the third finished exchange and goes away at the
///   next one;
/// - "Find a Church" hides the banner and shows the inline card in the message list, which stays
///   until dismissed or until a new chat;
/// - once offered, dismissed or opened, it does not come back in this chat, also not after
///   "Continue" at the message limit restarts the count;
/// - a saved chat opened from history offers nothing.
struct ChurchPrompt: Equatable {
    static let bannerAtInteraction = 3

    private(set) var showsBanner = false
    private(set) var showsInlineCard = false
    /// The offer for this chat is used up.
    private(set) var hasOffered = false

    /// Called after a reply finished, with the session's new interaction count.
    mutating func recordInteraction(count: Int) {
        showsBanner = !hasOffered && count >= ChurchPrompt.bannerAtInteraction
        if showsBanner {
            hasOffered = true
        }
    }

    /// The close button on the banner or the card.
    mutating func dismiss() {
        showsBanner = false
        showsInlineCard = false
        hasOffered = true
    }

    /// "Find a Church" was tapped: the banner, the inline card or the Settings entry (Android's drawer
    /// item calls the same `openChurchFinder`). The banner turns into the inline card.
    mutating func open() {
        showsBanner = false
        showsInlineCard = true
        hasOffered = true
    }

    /// A new chat offers it again.
    mutating func reset() {
        showsBanner = false
        showsInlineCard = false
        hasOffered = false
    }

    /// A saved chat was opened from history: nothing is offered until a new chat.
    mutating func endOffer() {
        showsBanner = false
        showsInlineCard = false
        hasOffered = true
    }
}

/// Hands the church finder over from the menu (history and Settings sheet) to the chat screen: the
/// finder only opens after the menu sheet has finished dismissing, so two sheets never swap at
/// once and the "finder is showing" flag never stays set without a sheet behind it.
struct ChurchFinderHandoff: Equatable {
    private(set) var isPending = false

    /// The Settings row was tapped: remember it, the caller closes the menu.
    mutating func request() {
        isPending = true
    }

    /// The menu sheet finished dismissing. True when the finder should open now (once).
    mutating func menuDidDismiss() -> Bool {
        let open = isPending
        isPending = false
        return open
    }

    /// Whether the finder may be shown right now: not while the menu is still up. A request made
    /// then must go through `request()` instead.
    static func canPresentNow(menuIsShowing: Bool) -> Bool {
        !menuIsShowing
    }
}

/// Where a church result's links go. Only web addresses open from a result (a `javascript:` or
/// `tel:` value in the directory never does), and a website typed without a scheme gets https.
enum ChurchLinks {
    static func websiteURL(_ raw: String?) -> URL? {
        guard let text = SupportText.nonBlank(raw) else { return nil }
        if text.unicodeScalars.contains(where: { CharacterSet.whitespacesAndNewlines.contains($0) }) {
            return nil
        }
        // Without "://" a colon must start a port after a dotted host ("example.test:8080");
        // anything else such as "javascript:alert(1)" or "tel:123" is a scheme, not a website.
        if !text.contains("://"), let colon = text.firstIndex(of: ":") {
            let beforeColon = text[text.startIndex..<colon]
            let afterColon = text[text.index(after: colon)...]
            let startsWithPort = afterColon.first.map { $0.isNumber } ?? false
            if !startsWithPort || !beforeColon.contains(".") { return nil }
        }
        let candidate = text.contains("://") ? text : "https://" + text
        guard let url = URL(string: candidate), let scheme = url.scheme?.lowercased() else { return nil }
        guard scheme == "http" || scheme == "https" else { return nil }
        guard let host = url.host, !host.isEmpty else { return nil }
        return url
    }

    static func emailURL(_ raw: String?) -> URL? {
        guard let text = SupportText.nonBlank(raw), EmailValidator.isValid(text) else { return nil }
        var components = URLComponents()
        components.scheme = "mailto"
        components.path = text
        return components.url
    }
}
