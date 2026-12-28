#!/usr/bin/env python3
"""The iOS privacy manifest declares what the app collects (BITB-439).

The contact form and the bug report send an email address, free text and (bug report) the device
model, iOS version and app log to the support inbox. The server keeps rated and
blocked chat text for up to 30 days, and the church finder passes a typed place to another site
(BITB-532). Declared conservatively as linked; the App Privacy answers in App Store Connect must
match this file.
Pinned here so a change to the manifest is a deliberate one. Standard library only.
"""

from __future__ import annotations

import plistlib
from pathlib import Path

MANIFEST = Path(__file__).resolve().parent.parent / "ios/App/VoxQuieta/PrivacyInfo.xcprivacy"


def load() -> dict:
    with MANIFEST.open("rb") as handle:
        return plistlib.load(handle)


def test_manifest_is_a_valid_plist_without_tracking():
    data = load()
    assert data["NSPrivacyTracking"] is False
    assert data["NSPrivacyTrackingDomains"] == []


def test_collected_types_are_declared_as_linked_with_their_purposes():
    collected = {
        entry["NSPrivacyCollectedDataType"]: entry
        for entry in load()["NSPrivacyCollectedDataTypes"]
    }
    functionality = "NSPrivacyCollectedDataTypePurposeAppFunctionality"
    analytics = "NSPrivacyCollectedDataTypePurposeAnalytics"
    expected_purposes = {
        "NSPrivacyCollectedDataTypeEmailAddress": [functionality],
        "NSPrivacyCollectedDataTypeCustomerSupport": [functionality],
        "NSPrivacyCollectedDataTypeOtherDiagnosticData": [functionality],
        "NSPrivacyCollectedDataTypeOtherUserContent": [functionality, analytics],
        "NSPrivacyCollectedDataTypeCoarseLocation": [functionality],
    }
    assert set(collected) == set(expected_purposes)
    for name, entry in collected.items():
        assert entry["NSPrivacyCollectedDataTypeLinked"] is True, name
        assert entry["NSPrivacyCollectedDataTypeTracking"] is False, name
        assert entry["NSPrivacyCollectedDataTypePurposes"] == expected_purposes[name], name


def test_user_defaults_reason_is_still_declared():
    apis = load()["NSPrivacyAccessedAPITypes"]
    assert any(
        api["NSPrivacyAccessedAPIType"] == "NSPrivacyAccessedAPICategoryUserDefaults"
        for api in apis
    )
