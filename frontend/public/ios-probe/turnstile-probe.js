/* Turnstile probe page glue (BITB-424). Uses ProbeCore. Tokens live only in
 * memory and are never logged in full or stored.
 * This probe attaches a token only on POST and stops the first wait early on
 * a widget error; Android attaches a cached token to any non-ungated request
 * (GETs included) and checks the error flag once before waiting. */
(function () {
  "use strict";
  var Core = window.ProbeCore;
  var $ = function (id) {
    return document.getElementById(id);
  };

  var FETCH_TIMEOUT_MS = 15000;
  var TEST_BOUND_MS = 45000;

  var state = {
    token: null,
    widgetId: null,
    widgetState: "not started",
    hasError: false,
    suppress: false,
    scriptLoaded: false,
    lastAttached: null,
    recoveryAttempts: 0,
    recoveryTimer: null,
    busy: false,
    results: {},
    ctrl: null,
    runId: 0,
    overrideNote: "",
  };
  var logLines = [];

  function stamp() {
    return new Date().toISOString().slice(11, 23);
  }
  function log(msg) {
    logLines.push(stamp() + "  " + msg);
    var el = $("log");
    el.textContent = logLines.join("\n");
    el.scrollTop = el.scrollHeight;
  }
  function setWidgetState(s) {
    state.widgetState = s;
    $("widget-state").textContent = "Widget: " + s;
    renderEnv();
  }

  // ---- Environment panel
  function envRows() {
    var e = Core.detectEnvironment(navigator);
    var storage = "unavailable";
    try {
      localStorage.setItem("__probe", "1");
      localStorage.removeItem("__probe");
      storage = "available";
    } catch (err) {
      storage = "blocked";
    }
    var standalone =
      (window.matchMedia &&
        window.matchMedia("(display-mode: standalone)").matches) ||
      navigator.standalone === true;
    var bridge = !!(window.webkit && window.webkit.messageHandlers);
    return [
      ["User agent", navigator.userAgent],
      ["Origin", location.origin],
      ["isSecureContext", String(window.isSecureContext)],
      ["localStorage", storage],
      ["Cookies enabled", String(navigator.cookieEnabled)],
      ["Standalone display mode", String(!!standalone)],
      ["window.webkit.messageHandlers present", String(bridge)],
      ["iOS", String(e.isIOS)],
      ["Safari/ token in UA", String(e.hasSafariToken)],
      ["Likely embedded WebView (heuristic)", String(e.likelyEmbeddedWebView)],
      ["Turnstile script loaded", String(state.scriptLoaded)],
      ["Widget state", state.widgetState],
    ];
  }
  function fillTable(tbody, rows) {
    while (tbody.firstChild) tbody.removeChild(tbody.firstChild);
    rows.forEach(function (r) {
      var tr = document.createElement("tr");
      var th = document.createElement("th");
      th.scope = "row";
      th.textContent = r[0];
      var td = document.createElement("td");
      td.textContent = r[1];
      if (r[2]) td.className = r[2];
      tr.appendChild(th);
      tr.appendChild(td);
      tbody.appendChild(tr);
    });
  }
  function renderEnv() {
    fillTable($("env").tBodies[0], envRows());
  }

  // ---- Settings
  // A real, human-solved token must only ever go to the page's own domain.
  function checkedBase() {
    var chk = Core.isAllowedApiBase(
      $("api").value.trim(),
      location.hostname,
      location.protocol,
      location.port,
    );
    if (!chk.ok) {
      $("api-error").textContent =
        "API base rejected: " + chk.reason + ". No token will be sent.";
      return null;
    }
    $("api-error").textContent = state.overrideNote;
    return chk.origin;
  }
  function endpoint() {
    var b = Core.buildEndpoint(
      $("api").value.trim(),
      $("path").value,
      location.hostname,
      location.protocol,
      location.port,
    );
    if (!b.ok) {
      $("api-error").textContent =
        "Endpoint rejected: " + b.reason + ". No token will be sent.";
      return null;
    }
    $("api-error").textContent = state.overrideNote;
    return b.url;
  }

  async function fetchSiteKey() {
    var base = checkedBase();
    if (!base) {
      log("config: skipped, API base rejected");
      return;
    }
    log("config: fetching site key");
    try {
      var res = await safeFetch(base + "/config", {}, null);
      var data = await res.json();
      var key = data && data.security && data.security.turnstile_site_key;
      if (key) {
        $("sitekey").value = key;
        log("config: site key fetched (len " + key.length + ")");
      } else {
        log("config: no site key in response (Turnstile disabled?)");
      }
    } catch (err) {
      log("config: fetch failed: " + (err && err.message));
    }
  }

  // ---- Widget (mirrors android turnstile.html + reload-with-backoff)
  function clearRecoveryTimer() {
    if (state.recoveryTimer) {
      clearTimeout(state.recoveryTimer);
      state.recoveryTimer = null;
    }
  }
  function renderWidget() {
    clearRecoveryTimer();
    var key = $("sitekey").value.trim();
    if (!window.turnstile || !key) {
      setWidgetState(
        window.turnstile ? "waiting for site key" : "script not loaded",
      );
      return;
    }
    if (state.widgetId !== null) {
      try {
        window.turnstile.remove(state.widgetId);
      } catch (e) {
        /* ignore */
      }
      state.widgetId = null;
    }
    state.token = null;
    state.hasError = false;
    setWidgetState("rendering");
    state.widgetId = window.turnstile.render("#cf-turnstile", {
      sitekey: key,
      theme: "light",
      callback: function (t) {
        state.recoveryAttempts = 0;
        state.hasError = false;
        if (state.suppress) {
          log("widget: token issued but SUPPRESSED by test hook");
          setWidgetState("token issued (suppressed)");
          return;
        }
        state.token = t;
        log("widget: token issued " + Core.truncateToken(t));
        setWidgetState("token ready");
      },
      "expired-callback": function () {
        state.token = null;
        log("widget: token expired, resetting");
        setWidgetState("expired");
        resetWidget();
      },
      "error-callback": function (code) {
        state.token = null;
        state.hasError = true;
        log("widget: error " + String(code));
        setWidgetState("error " + String(code));
        scheduleRecovery();
      },
    });
  }
  function scheduleRecovery() {
    if (state.recoveryTimer) return;
    if (state.recoveryAttempts >= 5) {
      log(
        "widget: recovery gave up after 5 attempts, tap Re-render widget to try again",
      );
      setWidgetState("error, recovery gave up (tap Re-render widget)");
      return;
    }
    var delay = Math.min(1000 * Math.pow(2, state.recoveryAttempts), 8000);
    state.recoveryAttempts += 1;
    log(
      "widget: recovery attempt " +
        state.recoveryAttempts +
        " in " +
        delay +
        "ms",
    );
    state.recoveryTimer = setTimeout(function () {
      state.recoveryTimer = null;
      renderWidget();
    }, delay);
  }
  function manualRerender() {
    clearRecoveryTimer();
    state.recoveryAttempts = 0;
    renderWidget();
  }
  function resetWidget() {
    state.token = null;
    if (window.turnstile && state.widgetId !== null) {
      try {
        window.turnstile.reset(state.widgetId);
      } catch (e) {
        log("widget: reset failed");
      }
    }
  }
  window.onTurnstileLoad = function () {
    state.scriptLoaded = true;
    log("script: Turnstile loaded");
    renderEnv();
    renderWidget();
  };
  function scriptFailed() {
    if (state.scriptLoaded || window.turnstile) return;
    setWidgetState("script failed to load");
    log("script: failed to load or blocked");
  }
  var scriptEl = document.getElementById("turnstile-api");
  if (scriptEl) scriptEl.addEventListener("error", scriptFailed);
  setTimeout(scriptFailed, 10000);

  // Every fetch: redirects are refused (a cross-origin redirect would keep the
  // token header), 15s timeout, and readable failure messages.
  function safeFetch(u, i, parentSignal) {
    var one = new AbortController();
    var t = setTimeout(function () {
      one.abort(
        new Error("request timed out after " + FETCH_TIMEOUT_MS / 1000 + "s"),
      );
    }, FETCH_TIMEOUT_MS);
    var onAbort = function () {
      one.abort(parentSignal.reason || new Error("run aborted"));
    };
    if (parentSignal) parentSignal.addEventListener("abort", onAbort);
    var init = {};
    for (var k in i) init[k] = i[k];
    init.redirect = "error";
    init.signal = one.signal;
    return fetch(u, init)
      .catch(function (err) {
        if (one.signal.aborted && one.signal.reason instanceof Error) {
          throw one.signal.reason;
        }
        throw new Error(
          "request failed: network error, CORS block or redirect refused (the browser does not say which; redirects are never followed because they would carry the token)",
        );
      })
      .finally(function () {
        clearTimeout(t);
        if (parentSignal) parentSignal.removeEventListener("abort", onAbort);
      });
  }

  // ---- Interceptor wiring (real clock, real fetch), one per run so a
  // timed-out run is aborted and can never overlap the next one.
  function makeInterceptor(ctrl) {
    function guard() {
      if (ctrl.signal.aborted) throw new Error("run aborted");
    }
    return Core.createInterceptor({
      fetch: function (u, i) {
        guard();
        return safeFetch(u, i, ctrl.signal);
      },
      sleep: function (ms) {
        guard();
        return new Promise(function (r) {
          setTimeout(r, ms);
        }).then(guard);
      },
      now: function () {
        return Date.now();
      },
      getToken: function () {
        return state.suppress ? null : state.token;
      },
      hasError: function () {
        return state.hasError;
      },
      consumeToken: function () {
        state.token = null;
      },
      resetWidget: resetWidget,
      log: log,
    });
  }

  // ---- Tests
  function record(name, outcome, detail, extra) {
    var r = { outcome: outcome, detail: detail };
    for (var k in extra) r[k] = extra[k];
    state.results[name] = r;
    log("=== " + name + ": " + r.outcome + " " + detail);
    renderResults();
    return r;
  }
  function renderResults() {
    var rows = [];
    ["a", "b", "c", "d"].forEach(function (n) {
      var r = state.results[n];
      if (r)
        rows.push([
          "(" + n + ")",
          r.outcome + " - " + r.detail,
          r.outcome === "PASS" ? "pass" : r.outcome === "FAIL" ? "fail" : "",
        ]);
    });
    fillTable($("results").tBodies[0], rows);
  }
  function verdict(pass) {
    return pass ? "PASS" : "FAIL";
  }
  function rejected(name) {
    return record(name, "FAIL", "API base or endpoint rejected, nothing sent", {
      status: null,
    });
  }

  function makeTests(api, runId) {
    function post(opts) {
      var url = endpoint();
      if (!url) return null;
      return api.send("POST", url, "{}", opts);
    }
    return {
      a: async function () {
        log("=== (a) obtain token and POST ===");
        var r = await post();
        if (!r) return rejected("a");
        state.lastAttached = r.lastAttachedToken;
        var pass = r.status === 422 && !r.sentWithoutToken && r.retries === 0;
        return record(
          "a",
          verdict(pass),
          "status " +
            r.status +
            ", retries " +
            r.retries +
            ", token attached " +
            !r.sentWithoutToken +
            " (expect 422, 0 retries)",
          {
            status: r.status,
            retries: r.retries,
            firstWaitNote: r.firstWaitNote,
          },
        );
      },
      b: async function () {
        log("=== (b) single-use: re-send last attached token ===");
        var aPassed = !!(state.results.a && state.results.a.outcome === "PASS");
        if (!state.lastAttached || !aPassed) {
          var inc = Core.evaluateSingleUse(false, null);
          return record("b", inc.outcome, inc.detail, { status: null });
        }
        var r = await post({
          forceToken: state.lastAttached,
          consume: false,
          retry: false,
        });
        if (!r) return rejected("b");
        var v = Core.evaluateSingleUse(true, r.status);
        var dup = /duplicate|timeout/i.test(r.body)
          ? " (timeout-or-duplicate)"
          : "";
        return record("b", v.outcome, v.detail + dup, { status: r.status });
      },
      c: async function () {
        log("=== (c) forced 403 with stale token, reset, one retry ===");
        var r = await post({ forceToken: "STALE-TOKEN-FORCED-403-PROBE" });
        if (!r) return rejected("c");
        var pass =
          r.firstStatus === 403 &&
          r.retries === 1 &&
          r.status === 422 &&
          !r.sentWithoutToken;
        return record(
          "c",
          verdict(pass),
          "first " +
            r.firstStatus +
            ", retries " +
            r.retries +
            ", retry status " +
            r.status +
            " (expect 403, 1, 422)",
          { status: r.status, firstStatus: r.firstStatus, retries: r.retries },
        );
      },
      d: async function () {
        log("=== (d) timeout: token delivery suppressed ===");
        state.suppress = true;
        resetWidget();
        var t0 = Date.now();
        var r;
        try {
          r = await post();
        } finally {
          state.suppress = false;
          // An aborted run must not reset the widget under a newer run.
          if (runId === state.runId) resetWidget();
        }
        if (!r) return rejected("d");
        var secs = (Date.now() - t0) / 1000;
        var v = Core.evaluateTimeout(r, secs);
        return record("d", v.outcome, v.detail, {
          status: r.status,
          retries: r.retries,
          elapsedSeconds: Number(secs.toFixed(1)),
          firstWaitNote: r.firstWaitNote,
        });
      },
    };
  }

  async function run(names) {
    if (state.busy) {
      log("busy: a run is in flight");
      return;
    }
    state.busy = true;
    setButtons(true);
    var ctrl = new AbortController();
    state.ctrl = ctrl;
    var runId = ++state.runId;
    var tests = makeTests(makeInterceptor(ctrl), runId);
    try {
      for (var i = 0; i < names.length; i++) {
        var name = names[i];
        var timer;
        try {
          await Promise.race([
            tests[name](),
            new Promise(function (_, rej) {
              timer = setTimeout(function () {
                rej(
                  new Error(
                    "test exceeded " + TEST_BOUND_MS / 1000 + "s bound",
                  ),
                );
              }, TEST_BOUND_MS);
            }),
          ]);
        } catch (err) {
          // Abort the stale run so nothing keeps going or overlaps the next.
          ctrl.abort(new Error("run aborted"));
          state.suppress = false;
          record(name, "FAIL", "error: " + (err && err.message), {
            status: null,
          });
          break;
        } finally {
          clearTimeout(timer);
        }
      }
    } finally {
      state.suppress = false;
      state.busy = false;
      setButtons(false);
    }
  }
  function setButtons(disabled) {
    ["t-a", "t-b", "t-c", "t-d", "t-all"].forEach(function (id) {
      $(id).disabled = disabled;
    });
  }

  // ---- Copy
  async function copy(text, label) {
    var ok = false;
    try {
      await navigator.clipboard.writeText(text);
      ok = true;
    } catch (e) {
      try {
        var ta = document.createElement("textarea");
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        ok = document.execCommand("copy");
        document.body.removeChild(ta);
      } catch (e2) {
        ok = false;
      }
    }
    $("copy-status").textContent = ok
      ? label + " copied"
      : "Copy failed, select the text manually";
  }
  function resultJson() {
    var e = Core.detectEnvironment(navigator);
    return JSON.stringify(
      {
        date: new Date().toISOString(),
        userAgent: navigator.userAgent,
        origin: location.origin,
        isSecureContext: window.isSecureContext,
        likelyEmbeddedWebView: e.likelyEmbeddedWebView,
        scriptLoaded: state.scriptLoaded,
        widgetState: state.widgetState,
        tests: state.results,
      },
      null,
      2,
    );
  }

  // ---- Init
  var derived = Core.deriveApiBase(
    location.hostname,
    location.port,
    location.protocol,
  );
  $("api").value = derived;
  var override = new URLSearchParams(location.search).get("api");
  if (override) {
    var chk = Core.isAllowedApiBase(
      override,
      location.hostname,
      location.protocol,
      location.port,
    );
    if (chk.ok) {
      $("api").value = chk.origin;
      log("api override accepted");
    } else {
      log("override rejected: " + chk.reason);
      state.overrideNote =
        "?api= override rejected: " +
        chk.reason +
        ". Using the derived address.";
      $("api-error").textContent = state.overrideNote;
    }
  }
  $("api").addEventListener("input", function () {
    state.overrideNote = "";
  });
  renderEnv();
  renderResults();
  $("t-a").addEventListener("click", function () {
    run(["a"]);
  });
  $("t-b").addEventListener("click", function () {
    run(["b"]);
  });
  $("t-c").addEventListener("click", function () {
    run(["c"]);
  });
  $("t-d").addEventListener("click", function () {
    run(["d"]);
  });
  $("t-all").addEventListener("click", function () {
    run(["a", "b", "c", "d"]);
  });
  $("copy-log").addEventListener("click", function () {
    copy(logLines.join("\n"), "Log");
  });
  $("copy-json").addEventListener("click", function () {
    copy(resultJson(), "Result JSON");
  });
  $("reload-key").addEventListener("click", async function () {
    await fetchSiteKey();
    manualRerender();
  });
  $("rerender").addEventListener("click", manualRerender);
  log("probe ready");
  fetchSiteKey().then(function () {
    if (window.turnstile) renderWidget();
  });
})();
