#!/usr/bin/env python3
"""iOS theme palette vs Android ``Theme.kt`` (BITB-437).

Swift cannot run in the authoring sandbox, so this Linux test reads the colour values straight
out of the two source files and proves every colour the iOS theme shares with the Android theme
(``lightColorScheme`` / ``darkColorScheme`` entries) has the same RGB value in light and dark.
Adding a colour to ``Theme.kt`` that iOS lacks is allowed (the iOS palette lists the colours the
app uses), but the shared set must stay large enough to catch a rename that hides a drift.
Standard library only.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
THEME_KT = ROOT / "android/app/src/main/kotlin/org/voxquieta/app/presentation/theme/Theme.kt"
THEME_SWIFT = ROOT / "ios/App/VoxQuieta/Presentation/Theme/Theme.swift"

KOTLIN_BLOCKS = {"light": "lightColorScheme(", "dark": "darkColorScheme("}
SWIFT_BLOCKS = {"light": "static let light = ThemePalette(", "dark": "static let dark = ThemePalette("}

# Android values that are not a 0xAARRGGBB literal.
KOTLIN_NAMED = {"Color.White": "FFFFFF", "Color.Black": "000000"}

# The colours the app is documented to rely on; all must be shared with Android.
REQUIRED = {
    "background",
    "surface",
    "surfaceVariant",
    "primary",
    "primaryContainer",
    "onPrimaryContainer",
    "tertiary",
    "secondary",
    "outline",
    "error",
    "onBackground",
    "onSurface",
    "onSurfaceVariant",
}


def _block(text: str, opener: str) -> str:
    """The text between ``opener`` and its matching closing parenthesis, comments removed."""
    start = text.index(opener) + len(opener)
    depth = 1
    pos = start
    while depth:
        char = text[pos]
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        pos += 1
    body = text[start : pos - 1]
    return re.sub(r"//[^\n]*", "", body)


def kotlin_palette(mode: str) -> dict[str, str]:
    body = _block(THEME_KT.read_text(encoding="utf-8"), KOTLIN_BLOCKS[mode])
    colours: dict[str, str] = {}
    for name, value in re.findall(r"(\w+)\s*=\s*(Color\.\w+|Color\(0x[0-9A-Fa-f]{8}\))", body):
        if value in KOTLIN_NAMED:
            colours[name] = KOTLIN_NAMED[value]
        else:
            colours[name] = value[len("Color(0x") : -1][2:].upper()  # drop the alpha byte
    return colours


def swift_palette(mode: str) -> dict[str, str]:
    body = _block(THEME_SWIFT.read_text(encoding="utf-8"), SWIFT_BLOCKS[mode])
    return {
        name: value.upper() for name, value in re.findall(r"(\w+):\s*0x([0-9A-Fa-f]{6})", body)
    }


@pytest.fixture(scope="module", params=["light", "dark"])
def palettes(request: pytest.FixtureRequest) -> tuple[str, dict[str, str], dict[str, str]]:
    mode = request.param
    return mode, kotlin_palette(mode), swift_palette(mode)


def test_parsers_find_the_palettes(palettes):
    _mode, android, ios = palettes
    assert len(android) >= 20
    assert len(ios) >= 20


def test_every_shared_colour_matches_android(palettes):
    mode, android, ios = palettes
    shared = sorted(set(android) & set(ios))
    assert REQUIRED <= set(shared), f"{mode}: colours missing on one side: {REQUIRED - set(shared)}"
    mismatches = {name: (android[name], ios[name]) for name in shared if android[name] != ios[name]}
    assert mismatches == {}, f"{mode} palette drifted from Theme.kt (android, ios): {mismatches}"


def test_ios_palette_covers_every_android_colour(palettes):
    mode, android, ios = palettes
    assert sorted(set(android) - set(ios)) == [], f"{mode}: colours in Theme.kt missing on iOS"


def test_documented_brand_values():
    light = swift_palette("light")
    assert light["background"] == "F8F5F0"  # parchment
    assert light["primary"] == "A35F38"  # warm brown accent
    assert light["tertiary"] == "D97706"  # amber verse links
    dark = swift_palette("dark")
    assert dark["primary"] == "90CAF9"  # Android dark accent, copied exactly
    assert dark["background"] == "121212"


def test_hex_digits_are_six_per_colour():
    text = THEME_SWIFT.read_text(encoding="utf-8")
    for mode in ("light", "dark"):
        body = _block(text, SWIFT_BLOCKS[mode])
        assert not re.findall(r":\s*0x[0-9A-Fa-f]{1,5}\b(?![0-9A-Fa-f])", body)
