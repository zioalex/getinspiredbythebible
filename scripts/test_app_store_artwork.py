"""Pin the committed App Store artwork to Apple's upload rules (BITB-534)."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "ios" / "app_store_assets"
SCRIPT = ROOT / "scripts" / "render_app_store_artwork.js"
HEADER = "header_3840x1646.png"
SEARCH = "search_results_3072x2048.png"


def _png_info(path: Path) -> tuple[int, int, int, bytes]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[12:16] == b"IHDR"
    width, height, _depth, color_type = struct.unpack(">IIBB", data[16:26])
    return width, height, color_type, data


@pytest.mark.parametrize("name", [HEADER, SEARCH])
def test_opaque_rgb_png_named_after_its_size(name):
    width, height, color_type, _data = _png_info(ASSETS / name)
    assert name.endswith(f"_{width}x{height}.png")
    assert color_type == 2  # RGB, no alpha channel


def test_header_has_the_only_size_apple_accepts():
    assert _png_info(ASSETS / HEADER)[:2] == (3840, 1646)


def test_search_results_is_3_by_2_within_apples_range():
    width, height = _png_info(ASSETS / SEARCH)[:2]
    assert width * 2 == height * 3
    assert 1920 <= width <= 3840


def test_script_and_committed_files_match():
    source = SCRIPT.read_text(encoding="utf-8")
    assert sorted(p.name for p in ASSETS.glob("*.png")) == sorted([HEADER, SEARCH])
    for name in (HEADER, SEARCH):
        assert f'file: "{name}"' in source


def test_text_avoids_what_apple_would_question():
    source = SCRIPT.read_text(encoding="utf-8")
    text = (
        source.split("const FEATURES = [", 1)[1].split("// Feature graphic colours", 1)[0].lower()
    )
    assert "11 languages" in text
    # Privacy claims contradict the App Privacy answers; other platforms are not allowed.
    for word in ("privacy", "private", "android", "google", "web"):
        assert word not in text
