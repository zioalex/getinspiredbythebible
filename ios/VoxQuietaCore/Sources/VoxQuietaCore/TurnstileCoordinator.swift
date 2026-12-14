import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

/// Source of Cloudflare Turnstile tokens. The WKWebView host lives in the app target and
/// feeds a `TurnstileTokenStore` (or any other conforming type).
public protocol TurnstileTokenProvider: Sendable {
    /// Returns a token, waiting up to `timeoutSeconds` for one to arrive. nil on timeout.
    func requestToken(timeoutSeconds: TimeInterval) async -> String?
    /// Discards the current token and asks the widget to render a fresh single-use one.
    func reset() async
    /// True when the widget reported an unrecoverable error (the first attempt then fails
    /// open at once instead of waiting). Defaults to false.
    func hasError() async -> Bool
}

public extension TurnstileTokenProvider {
    func hasError() async -> Bool {
        return false
    }
}

/// Mirrors Android `TurnstileInterceptor.kt`:
/// - header `X-Turnstile-Token` on POST requests only; GET and others are untouched;
/// - tokens are single-use: the provider is reset after every request that carried one,
///   whatever the HTTP status;
/// - on HTTP 403 for a POST: reset, wait longer (8s versus 5s), retry exactly once;
/// - on timeout fail open: send without a token so the server's 403 surfaces.
public struct TurnstileCoordinator: Sendable {
    public static let headerName = "X-Turnstile-Token"
    public static let defaultWaitSeconds: TimeInterval = 5
    public static let defaultRetryWaitSeconds: TimeInterval = 8
    /// Fire-and-forget endpoints that never carry or consume a token (BITB-247, BITB-320).
    public static let ungatedPathSuffixes = ["api/v1/client-events", "api/v1/chat/finalize"]

    private let provider: TurnstileTokenProvider
    private let waitSeconds: TimeInterval
    private let retryWaitSeconds: TimeInterval

    public init(
        provider: TurnstileTokenProvider,
        waitSeconds: TimeInterval = TurnstileCoordinator.defaultWaitSeconds,
        retryWaitSeconds: TimeInterval = TurnstileCoordinator.defaultRetryWaitSeconds
    ) {
        self.provider = provider
        self.waitSeconds = waitSeconds
        self.retryWaitSeconds = retryWaitSeconds
    }

    /// Sends `request` through `send`, applying the Turnstile rules.
    /// - Parameters:
    ///   - send: performs one HTTP attempt (for streaming, return the bytes plus response).
    ///   - statusCode: extracts the HTTP status from whatever `send` returns.
    public func perform<Response>(
        _ request: URLRequest,
        send: (URLRequest) async throws -> Response,
        statusCode: (Response) -> Int
    ) async throws -> Response {
        if isUngated(request) {
            return try await send(request)
        }

        let needsToken = (request.httpMethod ?? "GET").uppercased() == "POST"

        var token: String?
        if needsToken {
            let errored = await provider.hasError()
            if !errored {
                token = await provider.requestToken(timeoutSeconds: waitSeconds)
            }
        }

        let response: Response
        if let token = token {
            do {
                response = try await send(withToken(request, token))
            } catch {
                // The token may have reached the server: never reuse it.
                await provider.reset()
                throw error
            }
            // Single-use: consume on every attached-token request regardless of status.
            await provider.reset()
        } else {
            response = try await send(request)
        }

        if needsToken && statusCode(response) == 403 {
            // A second reset right after the consume above: kept for Android parity (requestReset).
            await provider.reset()
            guard let fresh = await provider.requestToken(timeoutSeconds: retryWaitSeconds) else {
                // Fail open: let the server's 403 surface.
                return try await send(request)
            }
            let retried: Response
            do {
                retried = try await send(withToken(request, fresh))
            } catch {
                await provider.reset()
                throw error
            }
            await provider.reset()
            return retried
        }
        return response
    }

    private func withToken(_ request: URLRequest, _ token: String) -> URLRequest {
        var copy = request
        copy.setValue(token, forHTTPHeaderField: TurnstileCoordinator.headerName)
        return copy
    }

    private func isUngated(_ request: URLRequest) -> Bool {
        guard var path = request.url?.path else { return false }
        while path.hasSuffix("/") {
            path.removeLast()
        }
        for suffix in TurnstileCoordinator.ungatedPathSuffixes where path.hasSuffix(suffix) {
            return true
        }
        return false
    }
}
