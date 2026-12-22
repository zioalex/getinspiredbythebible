#!/usr/bin/env python3
"""The iOS privacy manifest declares what the app collects (BITB-439).

The contact form and the bug report send an email address, free text and (bug report) the device
model, iOS version and app log to the support inbox. Declared conservatively as linked.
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


def test_email_support_and_diagnostic_data_are_declared_as_linked_app_functionality():
    collected = {
        entry["NSPrivacyCollectedDataType"]: entry
        for entry in load()["NSPrivacyCollectedDataTypes"]
    }
    assert set(collected) == {
        "NSPrivacyCollectedDataTypeEmailAddress",
        "NSPrivacyCollectedDataTypeCustomerSupport",
        "NSPrivacyCollectedDataTypeOtherDiagnosticData",
    }
    for name, entry in collected.items():
        assert entry["NSPrivacyCollectedDataTypeLinked"] is True, name
        assert entry["NSPrivacyCollectedDataTypeTracking"] is False, name
        assert entry["NSPrivacyCollectedDataTypePurposes"] == [
            "NSPrivacyCollectedDataTypePurposeAppFunctionality"
        ], name


def test_user_defaults_reason_is_still_declared():
    apis = load()["NSPrivacyAccessedAPITypes"]
    assert any(
        api["NSPrivacyAccessedAPIType"] == "NSPrivacyAccessedAPICategoryUserDefaults"
        for api in apis
    )
