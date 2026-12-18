/* Turnstile probe core (BITB-424). Plain browser JS, no dependencies.
 * Mirrors the Android TurnstileInterceptor: POST-only attach, single-use
 * consume on every attached request, 403 -> reset -> wait -> exactly one
 * retry, bounded waits, fail-open. Everything with side effects is injected
 * so the state machine can be tested with fakes and a fake clock.
 * Never logs a full token.
 * Differences from Android, deliberately: this probe attaches a token only on
 * POST (Android attaches a cached token to any non-ungated request, GETs
 * included) and stops the first wait early if the widget reports an error
 * (Android checks the error flag once, before waiting). */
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
    var thirdPartyBrowser = /CriOS|FxiOS|EdgiOS|OPiOS|DuckDuckGo/.test(ua);
    var inAppApp =
      /GSA\/|FBAN|FBAV|Instagram|Line\/|MicroMessenger|Twitter|LinkedInApp|Snapchat|; wv\)/.test(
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

  function stripWww(h) {
    return String(h || "")
      .toLowerCase()
      .replace(/\.$/, "")
      .replace(/^www\./, "");
  }
  function isLocalHost(h) {
    return h === "localhost" || h === "127.0.0.1";
  }
  function isIpLiteral(h) {
    return /^\d+(\.\d+){3}$/.test(h) || h.indexOf(":") >= 0 || /^\[/.test(h);
  }

  /**
   * Is it safe to send a real, human-solved token to this API base?
   * Allowed: https on exactly the derived API host (API label + page host
   * minus www) or the page's own host, same port as the page; http only to localhost/127.0.0.1 and only when the page itself is on
   * localhost. Never userinfo, never IP literals (except that localhost case).
   * Returns { ok, reason, origin }.
   */
  function isAllowedApiBase(candidate, pageHostname, pageProtocol, pagePort) {
    var deny = function (reason) {
      return { ok: false, reason: reason, origin: null };
    };
    var u;
    try {
      u = new URL(String(candidate));
    } catch (e) {
      return deny("not a valid URL");
    }
    if (u.username || u.password) return deny("userinfo in URL is not allowed");
    var host = String(u.hostname).toLowerCase().replace(/\.$/, "");
    var page = String(pageHostname || "")
      .toLowerCase()
      .replace(/\.$/, "");
    if (!host) return deny("empty host");
    var pageIsLocal = isLocalHost(page) && pageProtocol !== "https:";
    if (isLocalHost(host)) {
      if (!pageIsLocal)
        return deny(
          "localhost is only allowed when this page runs on localhost",
        );
      if (u.protocol !== "http:" && u.protocol !== "https:")
        return deny("scheme must be http or https");
      return { ok: true, reason: "", origin: u.origin };
    }
    if (u.protocol !== "https:") return deny("scheme must be https");
    if (isIpLiteral(host)) return deny("IP literals are not allowed");
    var base = stripWww(page);
    if (isLocalHost(base) || isIpLiteral(base))
      return deny(
        "this page runs on localhost or an IP, only localhost is allowed",
      );
    if (!base) return deny("page host has no usable domain");
    var port = String(pagePort || "");
    if (u.port !== port) return deny("port differs from the page port");
    // Only the derived API host or the page's own host, nothing else.
    if (host === API_LABEL + "." + base || host === page) {
      return { ok: true, reason: "", origin: u.origin };
    }
    return deny("host is not the derived API host or this page's own host");
  }

  /** Base + path, re-validated; the final origin must equal the base origin. */
  function buildEndpoint(base, path, pageHostname, pageProtocol, pagePort) {
    var chk = isAllowedApiBase(base, pageHostname, pageProtocol, pagePort);
    if (!chk.ok) return { ok: false, reason: chk.reason, url: null };
    path = String(path || "");
    if (path.charAt(0) !== "/")
      return { ok: false, reason: "path must start with /", url: null };
    var full;
    try {
      full = new URL(chk.origin + path);
    } catch (e) {
      return { ok: false, reason: "invalid path", url: null };
    }
    if (full.origin !== chk.origin)
      return { ok: false, reason: "path changes the origin", url: null };
    return { ok: true, reason: "", url: full.href, origin: chk.origin };
  }

  /** Test (b) verdict: only meaningful if (a) passed. */
  function evaluateSingleUse(aPassed, resendStatus) {
    if (!aPassed)
      return {
        outcome: "INCONCLUSIVE",
        detail: "(a) did not pass, so a 403 here proves nothing",
      };
    if (resendStatus === 403)
      return { outcome: "PASS", detail: "re-sent token rejected (403)" };
    return {
      outcome: "FAIL",
      detail: "re-sent token returned " + resendStatus + " (expected 403)",
    };
  }

  /** Test (d) verdict, a pure function of the send() result and seconds. */
  function evaluateTimeout(r, secs) {
    var detail =
      "status " +
      r.status +
      ", sent without token " +
      r.sentWithoutToken +
      ", retries " +
      r.retries +
      ", elapsed " +
      secs.toFixed(1) +
      "s (expect 403, no token, 1 retry, about 13s, no hang)";
    if (r.firstWaitNote) {
      return {
        outcome: "INCONCLUSIVE",
        detail:
          detail + ", " + r.firstWaitNote + " so the 5s wait was not exercised",
      };
    }
    var pass =
      r.sentWithoutToken &&
      r.status === 403 &&
      r.retries === 1 &&
      secs >= 12.5 &&
      secs < 25;
    return { outcome: pass ? "PASS" : "FAIL", detail: detail };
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
          lastWaitNote =
            "widget errored during the first wait, wait stopped early";
          log("wait: widget errored during wait, failing open");
          return null;
        }
        await deps.sleep(pollMs);
      }
      return deps.getToken() || null;
    }

    // First attempt: skip the wait entirely if the widget is in error.
    var lastWaitNote = null;
    async function awaitTokenOrNull() {
      lastWaitNote = null;
      if (deps.hasError()) {
        lastWaitNote = "widget in error, first wait skipped";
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

    // managed: the token came from the widget (not a forced test token), so
    // if the fetch throws the spent token must not stay cached.
    async function doFetch(method, url, token, body, managed) {
      var headers = { "Content-Type": "application/json" };
      if (token) headers["X-Turnstile-Token"] = token;
      // redirect "error": a cross-origin redirect must never carry the token.
      var init = { method: method, headers: headers, redirect: "error" };
      if (method === "POST") init.body = body === undefined ? "{}" : body;
      var res;
      try {
        res = await deps.fetch(url, init);
      } catch (e) {
        if (token && managed) {
          deps.consumeToken();
          deps.resetWidget();
          log("fetch failed after attaching a token: consumed and reset");
        }
        throw e;
      }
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
        firstWaitNote: null,
      };

      var token = null;
      if (needsToken) {
        token = o.forceToken || deps.getToken() || (await awaitTokenOrNull());
        result.firstWaitNote = token ? null : lastWaitNote;
      }
      // A forced token (tests b, c) never touches the token manager on the
      // first send; the 403 path does the single reset, like Android.
      var touchManager = !o.forceToken && o.consume !== false;
      var first = await doFetch(method, url, token, body, touchManager);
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
        if (touchManager) {
          deps.consumeToken();
          deps.resetWidget();
          log("single-use: token consumed, widget reset");
        }
      } else {
        result.sentWithoutToken = true;
        log(method + ": no token, sent WITHOUT header, status " + first.status);
      }

      // The consume above already reset the widget for this request; do not
      // burst a second reset (can make Cloudflare fire its error callback).
      var alreadyReset = !!token && touchManager;
      var final = first;
      if (first.status === 403 && needsToken && o.retry !== false) {
        log("403: requestReset then wait for a fresh token, exactly one retry");
        if (alreadyReset) {
          log("403: widget already reset by this request, not resetting again");
        } else {
          deps.consumeToken();
          deps.resetWidget();
        }
        var fresh = await awaitFreshTokenOrNull();
        result.retries = 1;
        if (fresh) {
          final = await doFetch(method, url, fresh, body, true);
          result.attachedTokens.push(truncateToken(fresh));
          result.lastAttachedToken = fresh;
          log(
            "retry with " + truncateToken(fresh) + " -> status " + final.status,
          );
          deps.consumeToken();
          deps.resetWidget();
        } else {
          // Last resort (Android: chain.proceed(original)): no token, no hang.
          final = await doFetch(method, url, null, body, false);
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
    isAllowedApiBase: isAllowedApiBase,
    buildEndpoint: buildEndpoint,
    evaluateSingleUse: evaluateSingleUse,
    evaluateTimeout: evaluateTimeout,
    truncateToken: truncateToken,
    detectEnvironment: detectEnvironment,
    createInterceptor: createInterceptor,
  };
});
