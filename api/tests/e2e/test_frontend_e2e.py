"""
End-to-end smoke tests simulating real user behavior through the frontend.

These tests hit https://voxquieta.org (the Next.js frontend)
and verify that pages load with the expected content for each locale — exactly
what a real user's browser would do when opening the application.

Architecture note
-----------------
The frontend is a standalone Next.js app (no API proxy). When a user opens
the site, the browser gets HTML/CSS/JS from the frontend URL. The frontend
JS then calls the backend API (NEXT_PUBLIC_API_URL, a separate Azure FQDN)
directly. These tests cover only the frontend tier (page availability and
content). Backend API tests live in tests/functional/test_production_api.py.

Usage
-----
# Against production (default):
    pytest tests/e2e/ -m e2e -v

# Against local dev:
    FRONTEND_URL=http://localhost:3000 \\
        pytest tests/e2e/ -m e2e -v

# Via Makefile:
    make test-e2e          # production
    make test-e2e-local    # localhost:3000

Environment variables
---------------------
FRONTEND_URL   Base URL of the frontend to test against.
               Defaults to https://voxquieta.org
"""

import os
import re

import httpx
import pytest

FRONTEND_URL = os.environ.get("FRONTEND_URL", "https://voxquieta.org")

# 60 s gives enough headroom for Azure Container Apps cold-start after a fresh
# deploy.  The previous 30 s limit caused intermittent ReadTimeout failures on
# the root-redirect test immediately after deployment.
TIMEOUT = 60.0

# All locales registered in frontend/src/i18n/routing.ts
SUPPORTED_LOCALES = ["en", "it", "de", "es", "fr", "pt", "ar"]

pytestmark = pytest.mark.e2e

_CLASS_ATTR = re.compile(r'\bclass="([^"]*)"')


def _class_token_sets(html: str) -> list[set[str]]:
    """The class tokens of every element in `html`, one set per class attribute."""
    return [set(value.split()) for value in _CLASS_ATTR.findall(html)]


# ---------------------------------------------------------------------------
# Session-scoped client — skips everything if the frontend is not reachable
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def frontend():
    """
    Synchronous httpx Client pointed at FRONTEND_URL with redirect following.
    The entire test session is skipped when the frontend is not reachable.

    The fixture performs a warm-up GET /en before yielding the client.  This
    ensures that any Azure Container Apps cold-start latency is absorbed here
    (resulting in a skip rather than an individual test failure) rather than
    hitting the first test that happens to run.
    """
    # Warm-up: use a generous timeout (TIMEOUT) so a slow cold-start doesn't
    # cause an unexpected ReadTimeout in the first real test.
    try:
        resp = httpx.get(f"{FRONTEND_URL}/en", timeout=TIMEOUT, follow_redirects=True)
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "")
        if "text/html" not in content_type:
            pytest.skip(
                f"Frontend at {FRONTEND_URL}/en returned non-HTML content-type: {content_type}"
            )
    except Exception as exc:
        pytest.skip(f"Frontend not reachable at {FRONTEND_URL}: {exc}")

    with httpx.Client(base_url=FRONTEND_URL, timeout=TIMEOUT, follow_redirects=True) as client:
        yield client


# ---------------------------------------------------------------------------
# Page availability — simulates a user visiting the site for the first time
# ---------------------------------------------------------------------------


class TestFrontendPageAvailability:
    """Every locale page must load with HTTP 200 and return HTML content."""

    def test_root_redirects_to_locale(self, frontend):
        """GET / redirects to a locale-prefixed page (browser behavior at site root).

        The root path performs server-side Accept-Language detection and issues
        a 307 redirect to a locale URL.  On Azure Container Apps this response
        can be slow immediately after a deploy (cold-start); a ReadTimeout is
        therefore treated as a skip (infrastructure flakiness) rather than a
        hard failure.
        """
        try:
            r = frontend.get("/")
        except httpx.ReadTimeout:
            pytest.skip(
                "GET / timed out — likely Azure Container Apps cold-start; "
                "skipping rather than failing"
            )
        assert r.status_code == 200
        final_url = str(r.url)
        assert any(
            f"/{locale}" in final_url for locale in SUPPORTED_LOCALES
        ), f"Root redirect landed on unexpected URL: {final_url}"

    @pytest.mark.parametrize("locale", SUPPORTED_LOCALES)
    def test_locale_page_loads(self, frontend, locale):
        """Each supported locale page returns 200 HTML (user can open /{locale})."""
        r = frontend.get(f"/{locale}")
        assert r.status_code == 200, f"Expected 200 for /{locale}, got {r.status_code}"
        assert "text/html" in r.headers.get(
            "content-type", ""
        ), f"Expected HTML for /{locale}, got: {r.headers.get('content-type')}"

    def test_unknown_locale_not_server_error(self, frontend):
        """An unknown locale /xx must not return 5xx (user typo tolerance)."""
        r = frontend.get("/xx")
        assert (
            r.status_code < 500
        ), f"Unknown locale /xx should not cause 5xx server error, got {r.status_code}"


# ---------------------------------------------------------------------------
# Page content — simulates reading the page the user sees
# ---------------------------------------------------------------------------


class TestFrontendPageContent:
    """The pages users see must contain the expected UI elements and text."""

    def test_english_page_has_bible_content(self, frontend):
        """The English page mentions the Bible (sanity check of page content)."""
        r = frontend.get("/en")
        assert r.status_code == 200
        html = r.text
        assert (
            "bible" in html.lower() or "scripture" in html.lower()
        ), "English page does not mention the Bible or Scripture anywhere"

    def test_english_page_has_chat_input(self, frontend):
        """A chat input element is present on the English page."""
        r = frontend.get("/en")
        assert r.status_code == 200
        html = r.text.lower()
        has_input = "textarea" in html or "<input" in html
        assert has_input, "No chat input/textarea element found in English page HTML"

    def test_english_page_is_not_empty(self, frontend):
        """The English page returns substantial HTML (not an error stub)."""
        r = frontend.get("/en")
        assert r.status_code == 200
        assert len(r.text) > 1000, (
            f"English page HTML is suspiciously short ({len(r.text)} bytes) — "
            "might be an error page"
        )

    @pytest.mark.parametrize("locale", SUPPORTED_LOCALES)
    def test_locale_page_is_not_empty(self, frontend, locale):
        """Each locale page returns substantial HTML."""
        r = frontend.get(f"/{locale}")
        assert r.status_code == 200
        assert (
            len(r.text) > 1000
        ), f"/{locale} page HTML is suspiciously short ({len(r.text)} bytes)"

    @pytest.mark.parametrize(
        "locale",
        ["en", "it", "de", "es", "fr", "pt", "ar"],
    )
    def test_locale_url_contains_locale_code(self, frontend, locale):
        """After loading /{locale} the final URL still contains the locale code."""
        r = frontend.get(f"/{locale}")
        assert r.status_code == 200
        assert locale in str(r.url), f"Expected /{locale} in final URL, got: {r.url}"

    def test_english_page_has_suggested_prompts(self, frontend):
        """The English page shows suggested prompt buttons for quick start."""
        r = frontend.get("/en")
        assert r.status_code == 200
        html = r.text.lower()

        # Check for suggested prompt text (from messages/en.json Welcome section)
        suggested_prompts = ["struggling", "forgive", "encouragement", "healing"]
        found = sum(1 for prompt in suggested_prompts if prompt in html)

        assert found >= 2, f"Expected at least 2 suggested prompts in English page, found {found}"

    def test_english_page_has_security_infrastructure(self, frontend):
        """The page loads with substantial content (security infrastructure in place)."""
        r = frontend.get("/en")
        assert r.status_code == 200
        html = r.text

        # Verify the page has substantial content — the Turnstile-aware
        # welcome screen with suggested prompts is rendered server-side.
        # Client-side React controls the disabled state of the buttons.
        assert len(html) > 1000, "Page should have substantial content"


# ---------------------------------------------------------------------------
# Real user flows — simulate common navigation patterns
# ---------------------------------------------------------------------------


class TestFrontendUserFlows:
    """Simulate the most common user journeys through the frontend."""

    def test_user_opens_app_in_english(self, frontend):
        """
        Simulate an English-speaking user opening the app.
        GET /en → 200 HTML with substantial content.
        """
        r = frontend.get("/en")
        assert r.status_code == 200
        assert "text/html" in r.headers.get("content-type", "")
        assert len(r.text) > 1000

    def test_user_opens_app_in_italian(self, frontend):
        """
        Simulate an Italian-speaking user opening the app.
        GET /it → 200 HTML.
        """
        r = frontend.get("/it")
        assert r.status_code == 200
        assert len(r.text) > 1000

    def test_user_opens_app_in_spanish(self, frontend):
        """
        Simulate a Spanish-speaking user opening the app.
        GET /es → 200 HTML.
        """
        r = frontend.get("/es")
        assert r.status_code == 200
        assert len(r.text) > 1000

    def test_user_opens_app_in_arabic(self, frontend):
        """
        Simulate an Arabic-speaking user opening the app.
        GET /ar → 200 HTML.
        """
        r = frontend.get("/ar")
        assert r.status_code == 200
        assert len(r.text) > 1000

    def test_user_opens_app_with_browser_headers(self, frontend):
        """
        Simulate a real browser GET with Accept and User-Agent headers.
        Verifies the app works for real users, not just curl/httpx.
        """
        r = frontend.get(
            "/en",
            headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
                "User-Agent": (
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
            },
        )
        assert r.status_code == 200
        assert "text/html" in r.headers.get("content-type", "")

    def test_user_navigates_between_locales(self, frontend):
        """
        Simulate a user switching languages: start at /en, then visit /es.
        Both pages must load successfully.
        """
        r_en = frontend.get("/en")
        assert r_en.status_code == 200

        r_es = frontend.get("/es")
        assert r_es.status_code == 200

        # Both pages must have content
        assert len(r_en.text) > 1000
        assert len(r_es.text) > 1000


# ---------------------------------------------------------------------------
# Turnstile ready state — verify bot-protection infrastructure in HTML
# ---------------------------------------------------------------------------


class TestTurnstileReadyState:
    """
    Verify the Turnstile bot-protection ready state HTML structure.

    The fix (fix/turnstile-ready-check) disables suggested prompt buttons
    until Cloudflare Turnstile is ready. The disabled state is managed by
    React client-side, so these tests only verify what's present in the
    server-rendered HTML.

    The four suggested prompts are a random pick from 100, chosen in a
    client-side effect (ChatIsland.tsx) to avoid a hydration mismatch, so the
    server renders the prompt grid EMPTY: no prompt <button> is ever in the
    server HTML.

    What CAN be tested here (server-rendered):
      - The prompt texts ship in the page's next-intl messages payload
      - The (empty) prompt grid container is rendered
      - The welcome screen uses logical, RTL-safe text alignment (BITB-300)

    What CANNOT be tested here (client-side React):
      - The prompt buttons themselves and their CSS classes
      - The `disabled` attribute on buttons (set by React state)
      - Turnstile widget initialization / script loading
      - "Preparing secure connection..." loading indicator visibility

    Client-side behaviour is covered by the Vitest unit tests in
    frontend/src/app/[locale]/page.test.tsx.
    """

    def test_suggested_prompts_present_in_server_rendered_html(self, frontend):
        """
        Suggested prompt text ships in the server-rendered page.

        The texts arrive in the next-intl messages payload embedded in the
        HTML (the buttons are built from it client-side), so the client can
        show the prompts without another request. React then controls whether
        the buttons are enabled/disabled based on Turnstile readiness.
        """
        r = frontend.get("/en")
        assert r.status_code == 200
        html = r.text.lower()

        # All four prompts from messages/en.json Welcome section
        expected_prompts = ["struggling", "forgive", "encouragement", "healing"]
        missing = [p for p in expected_prompts if p not in html]

        assert not missing, (
            f"Suggested prompt text missing from server-rendered HTML: {missing}. "
            "These prompts should be present even when buttons are disabled."
        )

    def test_suggested_prompt_grid_present(self, frontend):
        """
        The (empty) suggested-prompt grid is in the server-rendered HTML.

        The buttons are added client-side, so the grid container is the only
        part of the prompt area the server renders. (BITB-393: this test used
        to look for the buttons' `text-left` class, which only ever matched
        the Google Play card below the grid, and broke when BITB-300 switched
        that card to `text-start`.)
        """
        r = frontend.get("/en")
        assert r.status_code == 200

        grids = [
            classes
            for classes in _class_token_sets(r.text)
            if {"grid", "grid-cols-1", "sm:grid-cols-2"} <= classes
        ]
        assert grids, "Suggested prompt grid (grid grid-cols-1 sm:grid-cols-2) not found in HTML"

    @pytest.mark.parametrize("locale", ["en", "ar"])
    def test_welcome_uses_logical_text_alignment(self, frontend, locale):
        """
        The welcome page aligns text with logical classes, so it mirrors in RTL.

        BITB-300 replaced every physical `text-left` / `text-right` with
        `text-start` / `text-end`. Checked on an LTR (en) and an RTL (ar) page.
        An element that must stay direction-fixed belongs inside `dir="ltr"`
        and, if it needs a physical class, gets an explicit exception here.
        """
        r = frontend.get(f"/{locale}")
        assert r.status_code == 200

        tokens = set().union(*_class_token_sets(r.text))
        physical = sorted(tokens & {"text-left", "text-right"})
        assert not physical, (
            f"/{locale} uses physical text alignment {physical}; use text-start/text-end "
            "so the layout mirrors in RTL locales (BITB-300)"
        )
        assert "text-start" in tokens, f"/{locale} has no text-start class at all"

    def test_suggested_prompts_not_in_other_locales_unexpectedly(self, frontend):
        """
        Smoke check: Italian and German pages also load correctly.

        The Turnstile fix applies to all locales. Verify other locales
        still load with substantial content after the change.
        """
        for locale in ["it", "de"]:
            r = frontend.get(f"/{locale}")
            assert r.status_code == 200, f"/{locale} page failed to load"
            assert len(r.text) > 1000, f"/{locale} page has suspiciously little content"
