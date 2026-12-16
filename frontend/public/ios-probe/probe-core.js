/* Turnstile probe core (BITB-424). Plain browser JS, no dependencies.
 * Mirrors the Android TurnstileInterceptor: POST-only attach, single-use
 * consume on every attached request, 403 -> reset -> wait -> exactly one
 * retry, bounded waits, fail-open. Everything with side effects is injected
 * so the state machine can be tested with fakes and a fake clock.
 * Never logs a full token. */
(function (root, factory) {
  var api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  root.ProbeCore = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var TOKEN_WAIT_MS = 5000;
  var RETRY_TOKEN_WAIT_MS = 8000;
  var POLL_MS = 100;
  var API_LABEL = "api";

  /** API host = API subdomain label + host minus a leading "www.". */
  function deriveApiBase(hostname, port, protocol) {
    var host = String(hostname || "").replace(/^www\./i, "");
    if (!host) return "";
    var proto = protocol || "https:";
    var p = port ? ":" + port : "";
    if (
      host === "localhost" ||
      /^\d+(\.\d+){3}$/.test(host) ||
      host.indexOf(":") >= 0
    ) {
      return proto + "//" + host + p;
    }
    return proto + "//" + API_LABEL + "." + host + p;
  }

  /** First 8 chars + length. Never the full token. */
  function truncateToken(token) {
    if (token === null || token === undefined || token === "") return "(none)";
    var s = String(token);
    return s.slice(0, 8) + "... (len " + s.length + ")";
  }

  /** Heuristics only: a verdict, not proof. */
  function detectEnvironment(nav) {
    nav = nav || {};
    var ua = String(nav.userAgent || "");
    var platform = String(nav.platform || "");
    var touch = Number(nav.maxTouchPoints || 0);
    var isIPadOS = platform === "MacIntel" && touch > 1;
    var isIOS = /iPhone|iPad|iPod/.test(ua) || isIPadOS;
    var hasSafariToken = /\bSafari\//.test(ua);
    var hasVersionToken = /\bVersion\//.test(ua);
    var thirdPartyBrowser = /CriOS|FxiOS|EdgiOS|OPiOS|DuckDuckGo|GSA\//.test(
      ua,
    );
    var inAppApp =
      /FBAN|FBAV|Instagram|Line\/|MicroMessenger|Twitter|LinkedInApp|Snapchat|; wv\)/.test(
        ua,
      );
    // A WKWebView in a native app omits the "Safari/" token; many in-app
    // browsers (SFSafariViewController excluded) also omit "Version/".
    var likelyEmbeddedWebView =
      isIOS &&
      !thirdPartyBrowser &&
      (!hasSafariToken || inAppApp || !hasVersionToken);
    return {
      isIOS: isIOS,
      hasSafariToken: hasSafariToken,
      hasVersionToken: hasVersionToken,
      thirdPartyBrowser: thirdPartyBrowser,
      inAppApp: inAppApp,
      likelyEmbeddedWebView: likelyEmbeddedWebView,
    };
  }

  /**
   * deps: { fetch(url, init), sleep(ms), now(), getToken(), hasError(),
   *         consumeToken(), resetWidget(), log(msg) }
   * getToken() returns the cached token or null; consumeToken() clears it.
   */
  function createInterceptor(deps, opts) {
    opts = opts || {};
    var tokenWaitMs = opts.tokenWaitMs || TOKEN_WAIT_MS;
    var retryWaitMs = opts.retryTokenWaitMs || RETRY_TOKEN_WAIT_MS;
    var pollMs = opts.pollMs || POLL_MS;
    var log = deps.log || function () {};

    async function wait(timeoutMs, stopOnError) {
      var start = deps.now();
      while (deps.now() - start < timeoutMs) {
        var t = deps.getToken();
        if (t) return t;
        if (stopOnError && deps.hasError()) {
          log("wait: widget errored during wait, failing open");
          return null;
        }
        await deps.sleep(pollMs);
      }
      return deps.getToken() || null;
    }

    // First attempt: skip the wait entirely if the widget is in error.
    async function awaitTokenOrNull() {
      if (deps.hasError()) {
        log("wait: widget in error state, failing open (no wait)");
        return null;
      }
      log("wait: up to " + tokenWaitMs / 1000 + "s for a token");
      var t = await wait(tokenWaitMs, true);
      if (!t)
        log(
          "wait: " +
            tokenWaitMs / 1000 +
            "s elapsed with no token, failing open",
        );
      return t;
    }

    // Retry path: does NOT short-circuit on hasError, waits longer.
    async function awaitFreshTokenOrNull() {
      log("retry-wait: up to " + retryWaitMs / 1000 + "s for a fresh token");
      var t = await wait(retryWaitMs, false);
      if (!t)
        log(
          "retry-wait: " + retryWaitMs / 1000 + "s elapsed with no fresh token",
        );
      return t;
    }

    async function doFetch(method, url, token, body) {
      var headers = { "Content-Type": "application/json" };
      if (token) headers["X-Turnstile-Token"] = token;
      var init = { method: method, headers: headers };
      if (method === "POST") init.body = body === undefined ? "{}" : body;
      var res = await deps.fetch(url, init);
      var text = "";
      try {
        text = await res.text();
      } catch (e) {
        text = "";
      }
      return { status: res.status, body: String(text).slice(0, 300) };
    }

    /**
     * Returns { status, body, retries, attachedTokens: [truncated...],
     *           attachedRaw: [last attached full token, kept in memory only
     *           for the single-use test], sentWithoutToken, elapsedMs }.
     * opts: { forceToken } bypasses the manager (single-use / stale tests);
     *       { consume:false } skips the consume (re-sending a spent token);
     *       { retry:false } surfaces a 403 without the reset-and-retry path.
     */
    async function send(method, url, body, o) {
      o = o || {};
      method = String(method || "GET").toUpperCase();
      var needsToken = method === "POST";
      var started = deps.now();
      var result = {
        status: 0,
        body: "",
        retries: 0,
        attachedTokens: [],
        lastAttachedToken: null,
        sentWithoutToken: false,
        elapsedMs: 0,
      };

      var token = null;
      if (needsToken) {
        token = o.forceToken || deps.getToken() || (await awaitTokenOrNull());
      }
      var first = await doFetch(method, url, token, body);
      if (token) {
        result.attachedTokens.push(truncateToken(token));
        result.lastAttachedToken = token;
        log(
          "attached token " +
            truncateToken(token) +
            " -> status " +
            first.status,
        );
        // Single-use: consume on EVERY attached request, whatever the status.
        if (o.consume !== false) {
          deps.consumeToken();
          deps.resetWidget();
          log("single-use: token consumed, widget reset");
        }
      } else {
        result.sentWithoutToken = true;
        log(method + ": no token, sent WITHOUT header, status " + first.status);
      }

      var final = first;
      if (first.status === 403 && needsToken && o.retry !== false) {
        log("403: requestReset then wait for a fresh token, exactly one retry");
        deps.consumeToken();
        deps.resetWidget();
        var fresh = await awaitFreshTokenOrNull();
        result.retries = 1;
        if (fresh) {
          final = await doFetch(method, url, fresh, body);
          result.attachedTokens.push(truncateToken(fresh));
          result.lastAttachedToken = fresh;
          log(
            "retry with " + truncateToken(fresh) + " -> status " + final.status,
          );
          deps.consumeToken();
          deps.resetWidget();
        } else {
          // Last resort (Android: chain.proceed(original)): no token, no hang.
          final = await doFetch(method, url, null, body);
          result.sentWithoutToken = true;
          log("last resort: retried WITHOUT token -> status " + final.status);
        }
      }
      result.status = final.status;
      result.body = final.body;
      result.firstStatus = first.status;
      result.elapsedMs = deps.now() - started;
      return result;
    }

    return {
      send: send,
      awaitTokenOrNull: awaitTokenOrNull,
      awaitFreshTokenOrNull: awaitFreshTokenOrNull,
    };
  }

  return {
    TOKEN_WAIT_MS: TOKEN_WAIT_MS,
    RETRY_TOKEN_WAIT_MS: RETRY_TOKEN_WAIT_MS,
    deriveApiBase: deriveApiBase,
    truncateToken: truncateToken,
    detectEnvironment: detectEnvironment,
    createInterceptor: createInterceptor,
  };
});
