#!/usr/bin/env python3
"""iOS request bodies vs the OpenAPI contract (BITB-429 slice P2).

Swift cannot run in the authoring sandbox, so this Linux test reads the iOS sources and
``docs/parity/openapi.json`` and proves the wire names the app sends exist in the contract:

* ``FeedbackRequest`` (``POST /api/v1/feedback``): every key the iOS body can send is a property of
  the ``FeedbackRequest`` schema, the required ones are all sent, the iOS body covers the whole
  schema (the BITB-398 fields included), the rating and reason values and the length limits match.
* ``CrisisResourcesRequest`` (``POST /api/v1/crisis-resources``): same key checks.
* ``ChurchSearchRequest`` / ``Church`` / ``ChurchSearchResponse`` (``POST /api/v1/church/search``) and
  ``ContactRequest`` (``POST /api/v1/feedback/contact``), BITB-439 slice P4c: keys, required fields,
  subject values and length limits against the contract.
* ``ChatRequest`` and ``ConversationMessage`` (the chat history items) use contract field names.
* The two paths exist as POST operations.

The keys are parsed from the Swift source (``CodingKeys`` raw values, or property names when a
struct has no ``CodingKeys``), so a renamed or misspelt key fails here before the macOS job runs.
Standard library only.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
OPENAPI = ROOT / "docs/parity/openapi.json"
MODELS = ROOT / "ios/App/VoxQuieta/Data/Remote/APIModels.swift"
ENDPOINT = ROOT / "ios/App/VoxQuieta/Data/Remote/APIEndpoint.swift"
CHAT_REQUEST = ROOT / "ios/VoxQuietaCore/Sources/VoxQuietaCore/ChatRequest.swift"
FEEDBACK_SWIFT = ROOT / "ios/App/VoxQuieta/Domain/Feedback.swift"
SUPPORT_MODELS = ROOT / "ios/App/VoxQuieta/Data/Remote/SupportModels.swift"
CONTACT_SWIFT = ROOT / "ios/App/VoxQuieta/Domain/Contact.swift"


@pytest.fixture(scope="module")
def spec() -> dict:
    return json.loads(OPENAPI.read_text(encoding="utf-8"))


def schema(spec: dict, name: str) -> dict:
    return spec["components"]["schemas"][name]


def struct_body(source: str, name: str) -> str:
    """Text of ``struct <name> ... { ... }`` up to its matching closing brace."""
    match = re.search(rf"^(?:public )?struct {re.escape(name)}\b[^{{]*\{{", source, re.MULTILINE)
    assert match, f"struct {name} not found"
    depth = 1
    index = match.end()
    while depth and index < len(source):
        char = source[index]
        depth += char == "{"
        depth -= char == "}"
        index += 1
    return source[match.end() : index - 1]


def wire_keys(body: str) -> set[str]:
    """JSON keys a Swift ``Encodable`` struct sends: CodingKeys raw values, else property names."""
    coding = re.search(r"enum CodingKeys: String, CodingKey \{(.*?)\n    \}", body, re.DOTALL)
    if coding is None:
        return set(re.findall(r"^    (?:public )?var (\w+):", body, re.MULTILINE))
    keys: set[str] = set()
    for line in coding.group(1).splitlines():
        line = line.strip()
        if not line.startswith("case "):
            continue
        for part in line[len("case ") :].split(","):
            part = part.strip()
            if "=" in part:
                keys.add(part.split("=", 1)[1].strip().strip('"'))
            elif part:
                keys.add(part)
    return keys


def property_max_length(prop: dict) -> int | None:
    options = prop.get("anyOf", [prop])
    for option in options:
        if "maxLength" in option:
            return option["maxLength"]
    return None


# ------------------------------------------------------------------ feedback


def test_feedback_keys_are_in_the_openapi_schema_and_cover_it(spec):
    keys = wire_keys(struct_body(MODELS.read_text(encoding="utf-8"), "FeedbackRequest"))
    contract = schema(spec, "FeedbackRequest")
    properties = set(contract["properties"])
    assert keys <= properties, f"keys iOS sends but the contract lacks: {sorted(keys - properties)}"
    assert set(contract["required"]) <= keys, "a required field is never sent"
    # The full post-BITB-398 shape: verses_cited, model_used, response_time_ms, session_id too.
    assert properties <= keys, f"contract fields iOS never sends: {sorted(properties - keys)}"
    assert {"verses_cited", "model_used", "response_time_ms", "session_id"} <= keys


def test_feedback_rating_values_match_the_contract(spec):
    source = FEEDBACK_SWIFT.read_text(encoding="utf-8")
    body = re.search(r"enum FeedbackRating[^{]*\{(.*?)\n\}", source, re.DOTALL)
    assert body
    cases = set(re.findall(r"case (\w+)", body.group(1)))
    assert cases == set(schema(spec, "FeedbackRequest")["properties"]["rating"]["enum"])


def test_feedback_reason_values_fit_the_contract(spec):
    source = FEEDBACK_SWIFT.read_text(encoding="utf-8")
    body = re.search(r"enum FeedbackReason[^{]*\{(.*?)\n    var id", source, re.DOTALL)
    assert body
    values = set()
    for name, raw in re.findall(r"case (\w+)(?: = \"(\w+)\")?", body.group(1)):
        values.add(raw or name)
    # The same five chips as Android; the server accepts any short string.
    assert values == {"inaccurate", "unhelpful", "wrong_verse", "tone", "other"}
    limit = property_max_length(schema(spec, "FeedbackRequest")["properties"]["reason"])
    assert limit is not None and all(len(value) <= limit for value in values)


def test_feedback_length_limits_equal_the_contract(spec):
    source = struct_body(MODELS.read_text(encoding="utf-8"), "FeedbackRequest")
    limits = {
        name: int(value) for name, value in re.findall(r"static let (max\w+) = (\d+)", source)
    }
    props = schema(spec, "FeedbackRequest")["properties"]
    expected = {
        "maxMessageIdLength": property_max_length(props["message_id"]),
        "maxUserMessageLength": property_max_length(props["user_message"]),
        "maxAssistantResponseLength": property_max_length(props["assistant_response"]),
        "maxCommentLength": property_max_length(props["comment"]),
        "maxReasonLength": property_max_length(props["reason"]),
        "maxModelLength": property_max_length(props["model_used"]),
        "maxSessionIdLength": property_max_length(props["session_id"]),
    }
    verses = next(o for o in props["verses_cited"]["anyOf"] if o.get("type") == "array")
    expected["maxVersesCited"] = verses["maxItems"]
    expected["maxVerseLength"] = verses["items"]["maxLength"]
    assert limits == expected


def test_finalize_result_keys_are_in_the_openapi_schema(spec):
    keys = wire_keys(struct_body(MODELS.read_text(encoding="utf-8"), "FinalizeResult"))
    assert {"resolved_verses", "verses_cited", "corrected_message", "truncated"} <= keys
    assert keys <= set(schema(spec, "FinalizeResponse")["properties"])


# ------------------------------------------------------------------ crisis resources


def test_crisis_resources_keys_are_in_the_openapi_schema(spec):
    keys = wire_keys(struct_body(MODELS.read_text(encoding="utf-8"), "CrisisResourcesRequest"))
    contract = schema(spec, "CrisisResourcesRequest")
    assert keys <= set(contract["properties"])
    assert set(contract["required"]) <= keys
    assert keys == set(contract["properties"])


# ------------------------------------------------------------------ chat request


def test_chat_request_keys_are_in_the_openapi_schema_and_cover_it(spec):
    keys = wire_keys(struct_body(CHAT_REQUEST.read_text(encoding="utf-8"), "ChatRequest"))
    contract = schema(spec, "ChatRequest")
    assert keys <= set(contract["properties"]), sorted(keys - set(contract["properties"]))
    assert set(contract["required"]) <= keys
    # region, region_override and supports_crisis_card are what the crisis card depends on.
    assert {"region", "region_override", "supports_crisis_card"} <= keys
    assert set(contract["properties"]) <= keys


def test_conversation_message_keys_are_in_the_openapi_schema(spec):
    keys = wire_keys(struct_body(CHAT_REQUEST.read_text(encoding="utf-8"), "ConversationMessage"))
    contract = schema(spec, "ConversationMessage")
    assert keys == set(contract["properties"])
    assert set(contract["required"]) <= keys


# ------------------------------------------------------------------ paths


# ------------------------------------------------------------------ church search (BITB-439)


def test_church_search_request_keys_and_limit_match_the_contract(spec):
    source = SUPPORT_MODELS.read_text(encoding="utf-8")
    body = struct_body(source, "ChurchSearchRequest")
    keys = wire_keys(body)
    contract = schema(spec, "ChurchSearchRequest")
    assert keys == set(contract["properties"]) == {"location"}
    assert set(contract["required"]) <= keys
    limit = int(re.search(r"static let maxLocationLength = (\d+)", body).group(1))
    assert limit == property_max_length(contract["properties"]["location"]) == 200


def test_church_and_response_keys_are_in_the_contract(spec):
    source = SUPPORT_MODELS.read_text(encoding="utf-8")
    church = schema(spec, "Church")
    assert wire_keys(struct_body(source, "Church")) == set(church["properties"])
    assert church["required"] == ["name"]
    response = schema(spec, "ChurchSearchResponse")
    assert wire_keys(struct_body(source, "ChurchSearchResponse")) == set(response["properties"])
    assert set(response["required"]) == {"churches", "total", "location"}


# ------------------------------------------------------------------ contact (BITB-439)


def test_contact_request_keys_cover_the_required_fields_and_stay_inside_the_contract(spec):
    body = struct_body(SUPPORT_MODELS.read_text(encoding="utf-8"), "ContactRequest")
    keys = wire_keys(body)
    contract = schema(spec, "ContactRequest")
    assert keys <= set(contract["properties"]), sorted(keys - set(contract["properties"]))
    assert set(contract["required"]) <= keys, "a required field is never sent"
    # user_agent is ignored and never stored (BITB-329) and session_id is optional: not sent.
    assert not {"user_agent", "session_id"} & keys
    limit = int(re.search(r"static let maxMessageLength = (\d+)", body).group(1))
    assert limit == contract["properties"]["message"]["maxLength"] == 5000


def test_contact_subjects_are_the_contract_enum_in_android_order(spec):
    source = CONTACT_SWIFT.read_text(encoding="utf-8")
    body = re.search(r"enum ContactSubject[^{]*\{(.*?)\n    var id", source, re.DOTALL)
    assert body
    values = re.findall(r"^    case (\w+)$", body.group(1), re.MULTILINE)
    assert set(values) == set(schema(spec, "ContactRequest")["properties"]["subject"]["enum"])
    assert values == ["spiritual", "feedback", "bug", "feature", "other"]


def test_bug_report_message_is_cut_at_the_contract_limit_by_dropping_log_lines(spec):
    """The diagnostic report is a `bug` contact message: its builder budgets against the same limit."""
    report = (ROOT / "ios/App/VoxQuieta/Data/Diagnostics/DiagnosticReport.swift").read_text(
        encoding="utf-8"
    )
    assert "limit: Int = ContactRequest.maxMessageLength" in report
    assert "subject: .bug" in (
        ROOT / "ios/App/VoxQuieta/Presentation/ViewModels/DiagnosticReportViewModel.swift"
    ).read_text(encoding="utf-8")
    assert "bug" in schema(spec, "ContactRequest")["properties"]["subject"]["enum"]
    assert schema(spec, "ContactRequest")["properties"]["message"]["maxLength"] == 5000


@pytest.mark.parametrize(
    "literal",
    [
        "api/v1/feedback",
        "api/v1/crisis-resources",
        "api/v1/church/search",
        "api/v1/feedback/contact",
    ],
)
def test_endpoint_paths_are_post_operations_in_the_contract(spec, literal):
    assert f'return "{literal}"' in ENDPOINT.read_text(encoding="utf-8")
    operation = spec["paths"]["/" + literal]
    assert "post" in operation


def test_crisis_endpoint_has_no_query_string(spec):
    # The picked country travels in the body, never in the address.
    operation = spec["paths"]["/api/v1/crisis-resources"]["post"]
    assert not operation.get("parameters")
