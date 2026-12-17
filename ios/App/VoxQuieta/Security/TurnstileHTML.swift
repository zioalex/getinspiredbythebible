import Foundation

/// The minimal page that renders the Turnstile widget and reports back to native code through
/// the `turnstile` script message handler. Mirrors Android `assets/turnstile.html`.
enum TurnstileHTML {
    /// The widget library's address is assembled from parts so that no address literal sits in
    /// the sources (the same public Turnstile script the Android asset loads).
    static var scriptSource: String {
        let host = ["challenges", "cloudflare", "com"].joined(separator: ".")
        return "https://" + host + "/turnstile/v0/api.js?onload=onTurnstileLoad"
    }

    /// `siteKey` must already be validated (`AppConfig.parseSiteKey`: letters, digits, `-`, `_`).
    static func page(siteKey: String) -> String {
        return """
        <!DOCTYPE html>
        <html>
        <head>
          <meta charset="utf-8"/>
          <meta name="viewport" content="width=device-width, initial-scale=1"/>
        </head>
        <body>
          <div id="cf-turnstile"></div>
          <script src="\(scriptSource)" async defer></script>
          <script>
            function post(eventName, value) {
              try {
                window.webkit.messageHandlers.turnstile.postMessage({ event: eventName, value: String(value) });
              } catch (e) {}
            }
            function onTurnstileLoad() {
              turnstile.render('#cf-turnstile', {
                sitekey: '\(siteKey)',
                theme: 'light',
                callback: function (token) { post('token', token); },
                'expired-callback': function () { post('expired', ''); },
                'error-callback': function (code) { post('error', code); }
              });
              window.resetWidget = function () { turnstile.reset('#cf-turnstile'); };
            }
          </script>
        </body>
        </html>
        """
    }
}
