#!/usr/bin/env python3
"""The iOS App Store listing text fits App Store Connect's limits (BITB-088).

`ios/fastlane/metadata/` is English-only for v1, like Android's. A field over Apple's limit is
rejected at upload, so the limits are pinned here. The listing must also not make claims the
privacy answers contradict (no "no personal data stored"), and the review notes must keep the
points App Review looks for. Standard library only.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
META = ROOT / "ios/fastlane/metadata"
LISTING = META / "en-US"
NOTES = META / "review_information/notes.txt"

# App Store Connect limits, in characters.
LIMITS = {
    "name": 30,
    "subtitle": 30,
    "keywords": 100,
    "promotional_text": 170,
    "description": 4000,
    "release_notes": 4000,
}


def read(name: str) -> str:
    return (LISTING / f"{name}.txt").read_text(encoding="utf-8").rstrip("\n")


def test_fields_exist_and_fit_the_limits():
    for field, limit in LIMITS.items():
        text = read(field)
        assert text, f"{field} is empty"
        assert len(text) <= limit, f"{field} is {len(text)} characters, the limit is {limit}"


def test_keywords_are_comma_separated_without_spaces_or_repeats():
    words = read("keywords").split(",")
    assert all(w and w == w.strip() for w in words)
    lowered = [w.lower() for w in words]
    assert len(lowered) == len(set(lowered))
    # Words already in the name or subtitle are wasted keyword space.
    title = (read("name") + " " + read("subtitle")).lower()
    assert not [w for w in lowered if w in title.split()]


def test_urls_point_at_voxquieta_with_a_locale():
    for field in ("support_url", "privacy_url", "marketing_url"):
        assert read(field).startswith("https://voxquieta.org/en/"), field


def test_listing_does_not_mention_other_platforms_or_overclaim_privacy():
    text = " ".join(read(f) for f in ("description", "promotional_text", "release_notes")).lower()
    for banned in ("android", "google play", "play store"):
        assert banned not in text
    # The privacy policy says normal use stores nothing, but contact messages and bug reports are
    # kept 90 days and rated answers 30 days (BITB-532): a privacy claim must carry that exception.
    assert "no personal data stored" not in text
    assert "90 days" in text and "30 days" in text


def test_review_notes_cover_what_review_checks():
    notes = NOTES.read_text(encoding="utf-8").lower()
    for needle in (
        "no account",
        "in-app purchases",
        "no tracking",
        "llama guard",
        "5.1.2",
        "4.2",
        "allow and send",
        "no donation",
    ):
        assert needle in notes, needle
    assert len(notes) <= 4000
