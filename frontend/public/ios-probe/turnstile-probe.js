/* Turnstile probe page glue (BITB-424). Uses ProbeCore. Tokens live only in
 * memory and are never logged in full or stored. */
(function () {
  "use strict";
  var Core = window.ProbeCore;
  var $ = function (id) {
    return document.getElementById(id);
  };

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
  };
  var logLines = [];

  function stamp() {
    return new Date().toISOString().slice(11, 23);
  }
  function log(msg) {
    var line = stamp() + "  " + msg;
    logLines.push(line);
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
  function apiBase() {
    return $("api").value.replace(/\/+$/, "");
  }
  function endpoint() {
    return apiBase() + $("path").value;
  }

  async function fetchSiteKey() {
    var url = apiBase() + "/config";
    log("config: fetching site key");
    try {
      var res = await fetch(url);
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
  function renderWidget() {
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
    if (state.recoveryTimer || state.recoveryAttempts >= 5) {
      if (state.recoveryAttempts >= 5)
        log("widget: recovery gave up after 5 attempts");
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
  window.onTurnstileScriptError = function () {
    setWidgetState("script failed to load");
    log("script: failed to load");
  };

  // ---- Interceptor wiring (real clock, real fetch)
  var interceptor = Core.createInterceptor({
    fetch: function (u, i) {
      return fetch(u, i);
    },
    sleep: function (ms) {
      return new Promise(function (r) {
        setTimeout(r, ms);
      });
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

  // ---- Tests
  function record(name, pass, detail, extra) {
    var r = { outcome: pass ? "PASS" : "FAIL", detail: detail };
    for (var k in extra) r[k] = extra[k];
    state.results[name] = r;
    log("=== " + name + ": " + r.outcome + " " + detail);
    renderResults();
    return r;
  }
  function renderResults() {
    var names = ["a", "b", "c", "d"];
    var rows = [];
    names.forEach(function (n) {
      var r = state.results[n];
      if (r)
        rows.push([
          "(" + n + ")",
          r.outcome + " - " + r.detail,
          r.outcome === "PASS" ? "pass" : "fail",
        ]);
    });
    fillTable($("results").tBodies[0], rows);
  }
  function post(opts) {
    return interceptor.send("POST", endpoint(), "{}", opts);
  }

  var tests = {
    a: async function () {
      log("=== (a) obtain token and POST ===");
      var r = await post();
      state.lastAttached = r.lastAttachedToken;
      var pass = r.status === 422 && !r.sentWithoutToken && r.retries === 0;
      return record(
        "a",
        pass,
        "status " +
          r.status +
          ", retries " +
          r.retries +
          ", token attached " +
          !r.sentWithoutToken +
          " (expect 422, 0 retries)",
        { status: r.status, retries: r.retries },
      );
    },
    b: async function () {
      log("=== (b) single-use: re-send last attached token ===");
      if (!state.lastAttached) {
        return record("b", false, "no earlier attached token, run (a) first", {
          status: null,
        });
      }
      var r = await post({
        forceToken: state.lastAttached,
        consume: false,
        retry: false,
      });
      var dup = /duplicate|timeout/i.test(r.body);
      return record(
        "b",
        r.status === 403,
        "status " +
          r.status +
          (dup ? " (timeout-or-duplicate)" : "") +
          " (expect 403)",
        { status: r.status },
      );
    },
    c: async function () {
      log("=== (c) forced 403 with stale token, reset, one retry ===");
      var r = await post({ forceToken: "STALE-TOKEN-FORCED-403-PROBE" });
      var pass =
        r.firstStatus === 403 &&
        r.retries === 1 &&
        r.status === 422 &&
        !r.sentWithoutToken;
      return record(
        "c",
        pass,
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
        resetWidget();
      }
      var secs = (Date.now() - t0) / 1000;
      var pass =
        r.sentWithoutToken &&
        r.status === 403 &&
        r.retries === 1 &&
        secs >= 12.5 &&
        secs < 25;
      return record(
        "d",
        pass,
        "status " +
          r.status +
          ", sent without token " +
          r.sentWithoutToken +
          ", retries " +
          r.retries +
          ", elapsed " +
          secs.toFixed(1) +
          "s (expect 403, no token, 1 retry, about 13s, no hang)",
        {
          status: r.status,
          retries: r.retries,
          elapsedSeconds: Number(secs.toFixed(1)),
        },
      );
    },
  };

  async function run(names) {
    if (state.busy) {
      log("busy: a run is in flight");
      return;
    }
    state.busy = true;
    setButtons(true);
    try {
      for (var i = 0; i < names.length; i++) {
        try {
          await Promise.race([
            tests[names[i]](),
            new Promise(function (_, rej) {
              setTimeout(function () {
                rej(new Error("test exceeded 45s bound"));
              }, 45000);
            }),
          ]);
        } catch (err) {
          record(names[i], false, "error: " + (err && err.message), {
            status: null,
          });
        }
      }
    } finally {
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
  var override = new URLSearchParams(location.search).get("api");
  $("api").value =
    override ||
    Core.deriveApiBase(location.hostname, location.port, location.protocol);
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
    renderWidget();
  });
  log("probe ready");
  fetchSiteKey().then(function () {
    if (window.turnstile) renderWidget();
  });
})();
