"""
Tests for the synthetic-monitor probe bypass helper.

The helper gates Turnstile + rate-limit bypass behind a shared secret that
must match what's deployed in the backend. These tests cover the critical
fail-closed paths (header without server config, mismatched value, empty
strings) since a bug here lets unauthenticated clients bypass bot
protection.

Two independent secrets are supported (BITB-064): monitor_probe_secret (the
server-to-server GitHub Actions probes) and smoke_probe_secret (the browser
smoke test). Every test explicitly sets both to a concrete value (usually
None) rather than relying on MagicMock's attribute auto-creation, since an
unset MagicMock attribute is a truthy non-string and would blow up
hmac.compare_digest — that shape can't happen with the real Settings object
(both fields default to None), but must be modeled correctly here.
"""

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

sys.path.insert(0, str(Path(__file__).parent.parent))

from utils.monitor_probe import PROBE_HEADER, is_monitor_probe


def _request_with_header(value: str | None) -> Request:
    req = MagicMock(spec=Request)
    req.headers = {PROBE_HEADER: value} if value is not None else {}
    return req


class TestIsMonitorProbe:
    @pytest.mark.parametrize("server_secret", [None, ""])
    def test_unconfigured_server_never_bypasses(self, server_secret):
        """Empty/None server secret = bypass disabled, even if header matches."""
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = server_secret
            s.smoke_probe_secret = None
            assert is_monitor_probe(_request_with_header("anything")) is False

    def test_missing_header_does_not_bypass(self):
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = "configured-secret"  # pragma: allowlist secret
            s.smoke_probe_secret = None
            assert is_monitor_probe(_request_with_header(None)) is False

    def test_empty_header_does_not_bypass(self):
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = "configured-secret"  # pragma: allowlist secret
            s.smoke_probe_secret = None
            assert is_monitor_probe(_request_with_header("")) is False

    def test_mismatched_header_does_not_bypass(self):
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = "configured-secret"  # pragma: allowlist secret
            s.smoke_probe_secret = None
            assert is_monitor_probe(_request_with_header("wrong-secret")) is False

    def test_matching_header_bypasses(self):
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = "configured-secret"  # pragma: allowlist secret
            s.smoke_probe_secret = None
            assert is_monitor_probe(_request_with_header("configured-secret")) is True

    def test_compare_is_constant_time(self):
        """Sanity: the helper uses hmac.compare_digest, so case/length
        differences should not short-circuit early. We can't test timing
        directly, but we can confirm the matching path returns True for
        equal-length strings and False otherwise."""
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = "abc-123"  # pragma: allowlist secret
            s.smoke_probe_secret = None
            assert is_monitor_probe(_request_with_header("abc-124")) is False
            assert is_monitor_probe(_request_with_header("abc-1230")) is False


class TestSmokeProbeSecret:
    """BITB-064: the browser smoke test bypasses via a second, independent secret."""

    def test_smoke_secret_bypasses_when_monitor_secret_unset(self):
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = None
            s.smoke_probe_secret = "smoke-secret"  # pragma: allowlist secret
            assert is_monitor_probe(_request_with_header("smoke-secret")) is True

    def test_smoke_secret_bypasses_when_monitor_secret_mismatches(self):
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = "configured-secret"  # pragma: allowlist secret
            s.smoke_probe_secret = "smoke-secret"  # pragma: allowlist secret
            assert is_monitor_probe(_request_with_header("smoke-secret")) is True

    def test_mismatched_header_does_not_bypass_either_secret(self):
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = "configured-secret"  # pragma: allowlist secret
            s.smoke_probe_secret = "smoke-secret"  # pragma: allowlist secret
            assert is_monitor_probe(_request_with_header("wrong-secret")) is False

    def test_unconfigured_smoke_secret_never_bypasses(self):
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = None
            s.smoke_probe_secret = ""
            assert is_monitor_probe(_request_with_header("anything")) is False


class TestNonAsciiHeader:
    """BITB-483: a non-ASCII header is just a wrong secret, never an error."""

    @pytest.mark.parametrize("value", ["\xe9", "secret\xff", "\x80\x81", "\u0100", "\ud800"])
    def test_non_ascii_header_is_not_the_probe(self, value):
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = "configured-secret"  # pragma: allowlist secret
            s.smoke_probe_secret = "smoke-secret"  # pragma: allowlist secret
            assert is_monitor_probe(_request_with_header(value)) is False

    def test_non_ascii_secret_matches_its_utf8_bytes(self):
        secret = "s\xe9cret-\u5bc6"  # pragma: allowlist secret
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = secret
            s.smoke_probe_secret = None
            # How Starlette hands over the UTF-8 bytes of the secret.
            on_the_wire = secret.encode("utf-8").decode("latin-1")
            assert is_monitor_probe(_request_with_header(on_the_wire)) is True
            assert is_monitor_probe(_request_with_header("secret")) is False

    def test_guarded_route_answers_like_a_wrong_secret(self):
        from main import app

        client = TestClient(app, raise_server_exceptions=False)
        with patch("utils.monitor_probe.settings") as s:
            s.monitor_probe_secret = "configured-secret"  # pragma: allowlist secret
            s.smoke_probe_secret = None
            wrong, non_ascii, right = (
                client.get("/api/v1/admin/config", headers={PROBE_HEADER: value})
                for value in (b"wrong", b"\xc3\xa9\xff", b"configured-secret")
            )
        assert wrong.status_code == 401
        assert (non_ascii.status_code, non_ascii.content) == (wrong.status_code, wrong.content)
        assert right.status_code == 200
