import SwiftUI
import WebKit
import VoxQuietaCore

/// Owns the hidden `WKWebView` that runs the Turnstile widget and feeds `TurnstileTokenStore`.
/// Mirrors Android `TurnstileWebView` + `TurnstileManager`: the store's `onReset` hook calls
/// `reset()` so a fresh single-use token is minted after each consumed one, and a widget error
/// reloads the page with backoff until a token arrives.
@MainActor
final class TurnstileWebController {
    static let messageHandlerName = "turnstile"
    static let maxRecoveryAttempts = 5

    let webView: WKWebView
    private var tokenStore: TurnstileTokenStore?
    private var siteKey = ""
    private var baseURL: URL?
    private var recoveryAttempts = 0
    private var recoveryTask: Task<Void, Never>?

    init() {
        let userContent = WKUserContentController()
        let configuration = WKWebViewConfiguration()
        configuration.userContentController = userContent
        webView = WKWebView(frame: CGRect(x: 0, y: 0, width: 1, height: 1), configuration: configuration)
        userContent.add(TurnstileMessageProxy(owner: self), name: TurnstileWebController.messageHandlerName)
    }

    /// Starts the widget. `baseURL` is the origin the page is loaded under.
    func attach(tokenStore: TurnstileTokenStore, siteKey: String, baseURL: URL?) {
        self.tokenStore = tokenStore
        self.siteKey = siteKey
        self.baseURL = baseURL
        loadPage()
    }

    func loadPage() {
        webView.loadHTMLString(TurnstileHTML.page(siteKey: siteKey), baseURL: baseURL)
    }

    /// Asks the widget for a fresh token (called after the previous one was consumed).
    func reset() {
        webView.evaluateJavaScript("if (window.resetWidget) { window.resetWidget(); }", completionHandler: nil)
    }

    fileprivate func handle(event: String, value: String) {
        guard let store = tokenStore else { return }
        switch event {
        case "token":
            recoveryAttempts = 0
            recoveryTask?.cancel()
            Task { await store.receive(token: value) }
        case "expired":
            Task { await store.expire() }
        case "error":
            Task { await store.fail() }
            scheduleRecovery()
        default:
            break
        }
    }

    private func scheduleRecovery() {
        guard recoveryAttempts < TurnstileWebController.maxRecoveryAttempts else { return }
        let delay = min(8.0, pow(2.0, Double(recoveryAttempts)))
        recoveryAttempts += 1
        recoveryTask?.cancel()
        recoveryTask = Task { [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(delay * 1_000_000_000))
            if Task.isCancelled { return }
            self?.loadPage()
        }
    }
}

/// Receives the page's messages without creating a retain cycle through the content controller.
@MainActor
private final class TurnstileMessageProxy: NSObject, WKScriptMessageHandler {
    private weak var owner: TurnstileWebController?

    init(owner: TurnstileWebController) {
        self.owner = owner
        super.init()
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any],
              let event = body["event"] as? String
        else {
            return
        }
        owner?.handle(event: event, value: body["value"] as? String ?? "")
    }
}

/// Puts the controller's web view in the view hierarchy (a detached WKWebView may not run
/// scripts reliably). Size it to 1x1 and hide it from accessibility at the call site.
@MainActor
struct TurnstileHostView: UIViewRepresentable {
    let controller: TurnstileWebController

    func makeUIView(context: Context) -> WKWebView {
        return controller.webView
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}
}
