import Foundation

/// When the church-finder prompt shows in the chat. Mirrors Android `ChatViewModel`'s
/// `showChurchFinderBanner` / `showChurchFinderInlineCard` exactly, including that the flags are
/// per session in memory only (a restart or a new chat clears them; dismissing is not stored):
///
/// - the banner above the input appears at exactly the third finished exchange (`== 3`, not
///   `>= 3`, so a dismissed banner does not come back) and goes away at the next one;
/// - the inline card in the message list appears from the fifth exchange when the banner is not
///   showing, and stays until dismissed or until a new chat;
/// - "Find a Church" hides the banner and shows the inline card;
/// - dismissing hides both.
struct ChurchPrompt: Equatable {
    static let bannerAtInteraction = 3
    static let inlineCardFromInteraction = 5

    private(set) var showsBanner = false
    private(set) var showsInlineCard = false

    /// Called after a reply finished, with the session's new interaction count. Both flags are
    /// worked out from the previous state, like Android's single state update.
    mutating func recordInteraction(count: Int) {
        let banner = !showsBanner && !showsInlineCard && count == ChurchPrompt.bannerAtInteraction
        let inline = showsInlineCard || (count >= ChurchPrompt.inlineCardFromInteraction && !showsBanner)
        showsBanner = banner
        showsInlineCard = inline
    }

    /// The close button on the banner or the card.
    mutating func dismiss() {
        showsBanner = false
        showsInlineCard = false
    }

    /// "Find a Church" was tapped: the banner, the inline card or the Settings entry (Android's drawer
    /// item calls the same `openChurchFinder`). The banner turns into the inline card.
    mutating func open() {
        showsBanner = false
        showsInlineCard = true
    }

    /// A new chat starts a new session.
    mutating func reset() {
        showsBanner = false
        showsInlineCard = false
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
