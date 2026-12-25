"""
Tests for the request-ID SQL comment tagging in scripture.database.

Verifies that:
- Queries issued during a request get a `/* request_id=... */` comment prefix
- No comment is added when there is no active request ID
- An ID outside the allowlist never becomes part of a statement (BITB-480)
"""

import pytest

from middleware.context import REQUEST_ID_CTX_VAR
from scripture.database import _prepend_request_id_comment


class TestPrependRequestIdComment:
    """Test suite for _prepend_request_id_comment."""

    def test_adds_comment_when_request_id_set(self):
        """A statement is prefixed with the active request ID."""
        token = REQUEST_ID_CTX_VAR.set("test-request-123")
        try:
            result = _prepend_request_id_comment("SELECT 1")
            assert result == "/* request_id=test-request-123 */ SELECT 1"
        finally:
            REQUEST_ID_CTX_VAR.reset(token)

    def test_no_comment_when_request_id_unset(self):
        """The statement is returned unchanged when no request ID is active."""
        result = _prepend_request_id_comment("SELECT 1")
        assert result == "SELECT 1"

    def test_no_comment_when_request_id_empty(self):
        """An explicitly empty request ID is treated as absent."""
        token = REQUEST_ID_CTX_VAR.set("")
        try:
            result = _prepend_request_id_comment("SELECT 1")
            assert result == "SELECT 1"
        finally:
            REQUEST_ID_CTX_VAR.reset(token)

    @pytest.mark.parametrize("char", ["*", "/", ";", "'", '"', " ", "\n", "\r", "\x00", "$", "é"])
    @pytest.mark.parametrize("template", ["{c}abc", "a{c}bc", "abc{c}", "a{c}{c}bc"])
    def test_id_outside_the_allowlist_is_left_out(self, char, template):
        """The ID is dropped, not repaired, so the statement is exactly what the app wrote."""
        token = REQUEST_ID_CTX_VAR.set(template.format(c=char))
        try:
            assert _prepend_request_id_comment("SELECT 1") == "SELECT 1"
        finally:
            REQUEST_ID_CTX_VAR.reset(token)
