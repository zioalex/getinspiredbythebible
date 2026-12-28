"""
Tests for church finder endpoint.
"""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

# Add parent directory to path to import main
sys.path.insert(0, str(Path(__file__).parent.parent))

from main import app

client = TestClient(app)


class TestChurchSearchEndpoint:
    """Tests for POST /api/v1/church/search endpoint."""

    def test_search_churches_success(self):
        """Test successful church search returns normalized results."""
        mock_response = {
            "success": True,
            "results": [
                {
                    "id": "792",
                    "name": "Zurich Church of Christ",
                    "city": "Zurich",
                    "state": "",
                    "country": "Switzerland",
                    "contact_phone": "+41 78 123 4567",
                    "contact_email": "info@church.ch",
                    "website": "http://www.church.ch",
                }
            ],
            "count": 1,
        }

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = httpx.Response(
                200, json=mock_response, request=httpx.Request("POST", "test")
            )

            response = client.post("/api/v1/church/search", json={"location": "Switzerland"})

            assert response.status_code == 200
            data = response.json()
            assert data["total"] == 1
            assert data["location"] == "Switzerland"
            assert len(data["churches"]) == 1
            assert data["churches"][0]["name"] == "Zurich Church of Christ"
            assert data["churches"][0]["city"] == "Zurich"
            assert data["churches"][0]["country"] == "Switzerland"

    def test_search_churches_empty_results(self):
        """Test search with no results returns empty list."""
        mock_response = {"success": True, "results": [], "message": "No churches found"}

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = httpx.Response(
                200, json=mock_response, request=httpx.Request("POST", "test")
            )

            response = client.post("/api/v1/church/search", json={"location": "Nonexistent Place"})

            assert response.status_code == 200
            data = response.json()
            assert data["total"] == 0
            assert data["churches"] == []

    def test_search_churches_empty_location_rejected(self):
        """Test that empty location is rejected with 400."""
        response = client.post("/api/v1/church/search", json={"location": ""})
        assert response.status_code == 400
        assert "Location is required" in response.json()["detail"]

    def test_search_churches_whitespace_location_rejected(self):
        """Test that whitespace-only location is rejected with 400."""
        response = client.post("/api/v1/church/search", json={"location": "   "})
        assert response.status_code == 400
        assert "Location is required" in response.json()["detail"]

    def test_search_churches_missing_location_rejected(self):
        """Test that missing location field is rejected with 422."""
        response = client.post("/api/v1/church/search", json={})
        assert response.status_code == 422

    def test_search_churches_timeout_returns_504(self):
        """Test that timeout from external API returns 504."""
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.side_effect = httpx.TimeoutException("Connection timed out")

            response = client.post("/api/v1/church/search", json={"location": "Switzerland"})

            assert response.status_code == 504
            assert "timed out" in response.json()["detail"]

    def test_search_churches_http_error_returns_502(self):
        """Test that HTTP error from external API returns 502."""
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = httpx.Response(
                503,
                json={"error": "Service unavailable"},
                request=httpx.Request("POST", "test"),
            )

            response = client.post("/api/v1/church/search", json={"location": "Switzerland"})

            assert response.status_code == 502
            assert response.json()["detail"] == "Church finder service is temporarily unavailable."
            assert set(response.json()) == {"detail"}
            assert "503" not in response.text

    def test_search_churches_http_error_status_logged_at_warning(self):
        """The upstream status code stays recoverable from logs (BITB-351)."""
        with (
            patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post,
            patch("routes.church.logger") as mock_logger,
        ):
            mock_post.return_value = httpx.Response(
                503,
                json={"error": "Service unavailable"},
                request=httpx.Request("POST", "https://upstream.example/api"),
            )

            response = client.post("/api/v1/church/search", json={"location": "Switzerland"})

            assert response.status_code == 502
            assert mock_logger.warning.called
            logged = " ".join(str(a) for a in mock_logger.warning.call_args.args)
            assert "503" in logged
            assert "https://upstream.example/api" in logged

    @pytest.mark.parametrize("place", ["Zürich", "Roma", "서울", "القاهرة"])
    @pytest.mark.parametrize(
        "upstream",
        [
            "found",
            "empty",
            "error_body",
            "not_json",
            "timeout",
            "connect",
            "unexpected_shape",
            "wrong_type",
        ],
    )
    def test_the_typed_place_is_never_logged(self, place, upstream):
        """The policy says the place is not stored, so no log call may carry it (BITB-532)."""
        request = httpx.Request("POST", "https://upstream.example/api")
        outcomes = {
            "found": httpx.Response(
                200,
                json={"success": True, "results": [{"name": f"Church of {place}", "city": place}]},
                request=request,
            ),
            "empty": httpx.Response(200, json={"success": True, "results": []}, request=request),
            "error_body": httpx.Response(500, text=f"No match for {place}", request=request),
            "not_json": httpx.Response(200, text=f"<p>{place}</p>", request=request),
            "timeout": httpx.TimeoutException("timed out"),
            "connect": httpx.ConnectError("refused"),
            "unexpected_shape": httpx.Response(200, json=[place], request=request),
            "wrong_type": httpx.Response(
                200,
                json={"success": True, "results": [{"name": "Church", "city": [place]}]},
                request=request,
            ),
        }
        with (
            patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post,
            patch("routes.church.logger") as mock_logger,
        ):
            mock_post.side_effect = [outcomes[upstream]]
            response = client.post("/api/v1/church/search", json={"location": place})

        assert mock_post.await_count == 1
        if upstream == "wrong_type":
            assert response.status_code == 500
            assert response.json() == {"detail": "Internal error processing church search"}
        assert mock_logger.mock_calls  # the request is still logged, just without the place
        assert place not in "\n".join(str(call) for call in mock_logger.mock_calls)

    @pytest.mark.parametrize("upstream_status", [401, 403, 429, 500, 503])
    def test_search_churches_http_error_hides_upstream_status(self, upstream_status):
        """No upstream status code reaches the public body (BITB-351)."""
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = httpx.Response(
                upstream_status,
                json={"error": "nope"},
                request=httpx.Request("POST", "test"),
            )

            response = client.post("/api/v1/church/search", json={"location": "Switzerland"})

            assert response.status_code == 502
            assert str(upstream_status) not in response.text

    def test_search_churches_connection_error_returns_502(self):
        """Test that connection error returns 502."""
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.side_effect = httpx.ConnectError("Failed to connect")

            response = client.post("/api/v1/church/search", json={"location": "Switzerland"})

            assert response.status_code == 502
            assert "Failed to connect" in response.json()["detail"]

    def test_search_churches_normalizes_fields(self):
        """Test that church fields are properly normalized."""
        mock_response = {
            "success": True,
            "results": [
                {
                    "name": "Test Church",
                    "city": "Test City",
                    "state": "",  # Empty string should become None
                    "country": "Test Country",
                    "contact_phone": "",  # Empty should become None
                    "contact_email": "test@test.com",
                    "website": "http://test.com",
                }
            ],
        }

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = httpx.Response(
                200, json=mock_response, request=httpx.Request("POST", "test")
            )

            response = client.post("/api/v1/church/search", json={"location": "Test"})

            assert response.status_code == 200
            church = response.json()["churches"][0]
            assert church["state"] is None
            assert church["phone"] is None
            assert church["email"] == "test@test.com"

    def test_search_churches_trims_location(self):
        """Test that location is trimmed of whitespace."""
        mock_response = {"success": True, "results": []}

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = httpx.Response(
                200, json=mock_response, request=httpx.Request("POST", "test")
            )

            response = client.post("/api/v1/church/search", json={"location": "  Switzerland  "})

            assert response.status_code == 200
            assert response.json()["location"] == "Switzerland"


class TestChurchSearchIntegration:
    """Integration tests that call the real external API."""

    @pytest.mark.skipif(
        True,  # Skip by default - enable for manual integration testing
        reason="Integration test - calls real external API",
    )
    def test_real_api_search(self):
        """Test actual API call to disciplestoday.org."""
        response = client.post("/api/v1/church/search", json={"location": "Switzerland"})

        assert response.status_code == 200
        data = response.json()
        assert "churches" in data
        assert "total" in data
        assert data["location"] == "Switzerland"
