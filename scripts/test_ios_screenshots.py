"""Tests for scripts/ios_screenshots.py, the App Store screenshot helper (BITB-536)."""

from __future__ import annotations

import http.client
import importlib.util
import json
import struct
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = _SCRIPTS_DIR.parent
_spec = importlib.util.spec_from_file_location(
    "ios_screenshots", _SCRIPTS_DIR / "ios_screenshots.py"
)
assert _spec is not None and _spec.loader is not None
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)

QUESTIONS = [c["question"] for c in mod.CONVERSATIONS]


@pytest.fixture()
def api():
    server = ThreadingHTTPServer(("127.0.0.1", 0), mod.MockAPI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
    yield connection
    connection.close()
    server.shutdown()
    server.server_close()


def test_clean_verse_drops_notes_braces_and_psalm_title():
    raw = "[{A Psalm} of David.] The LORD {is} nigh. {nigh: or, close} {of a...: Heb. of}"
    assert mod.clean_verse(raw) == "The LORD is nigh."


@pytest.mark.parametrize("question", QUESTIONS)
def test_every_answer_quotes_the_bible_file_and_marks_its_references(question):
    metadata, content, completion = mod.stream_events(question)
    text = content["content"]
    assert not set("{}[]") & set(text)
    assert completion["citations"]
    for span, verse in zip(completion["citations"], completion["resolved_verses"], strict=True):
        utf16 = text.encode("utf-16-le")
        assert utf16[span["start"] * 2 : span["end"] * 2].decode("utf-16-le") == span["text"]
        assert f'"{verse["text"]}" ({span["text"]})' in text
        assert verse["text"] == mod.verse_text(span["book"], span["chapter"], span["verse"])
    assert metadata["scripture_context"]["verses"] == completion["resolved_verses"]


def test_swift_walkthrough_uses_the_same_sample_content():
    swift = (ROOT / "ios/Screenshots/StoreScreenshots.swift").read_text(encoding="utf-8")
    for conversation in mod.CONVERSATIONS:
        assert f'("{conversation["question"]}", "{conversation["follow_ups"][0]}")' in swift
    assert f'citation = "{mod.stream_events(QUESTIONS[-1])[2]["citations"][0]["text"]}"' in swift


def test_mock_api_streams_an_answer_and_serves_a_chapter(api):
    api.request("POST", "/api/v1/chat/stream", json.dumps({"message": QUESTIONS[-1]}))
    response = api.getresponse()
    assert response.status == 200
    assert response.getheader("Content-Type") == "text/event-stream"
    lines = [line for line in response.read().decode().split("\n") if line]
    assert all(line.startswith("data: ") for line in lines)
    assert lines[-1] == "data: [DONE]"

    api.request("GET", "/api/v1/scripture/chapter/Psalms/34?translation=kjv&lang=en")
    chapter = json.loads(api.getresponse().read())
    assert len(chapter["verses"]) == 22
    assert chapter["verses"][17]["text"].startswith("The LORD is nigh unto them")


@pytest.mark.parametrize(
    ("method", "path", "body", "status"),
    [
        ("POST", "/api/v1/chat/stream", '{"message": "something else"}', 400),
        ("GET", "/api/v1/scripture/chapter/Psalms/999", None, 404),
        ("GET", "/api/v1/scripture/chapter/Nowhere/1", None, 404),
        ("POST", "/api/v1/feedback", "{}", 404),
    ],
)
def test_mock_api_rejects_anything_unexpected(api, method, path, body, status):
    api.request(method, path, body)
    assert api.getresponse().status == status


def _listing(*entries):
    devices: dict[str, list[dict[str, object]]] = {}
    for runtime, name, udid in entries:
        key = f"com.apple.CoreSimulator.SimRuntime.{runtime}"
        devices.setdefault(key, []).append({"name": name, "udid": udid, "isAvailable": True})
    return {"devices": devices}


def test_pick_device_takes_the_newest_usable_runtime_then_the_best_name():
    listing = _listing(
        ("iOS-18-5", "iPhone 16 Pro", "old"),
        ("iOS-26-1", "iPhone 17", "second"),
        ("iOS-26-1", "iPhone 17 Pro", "best"),
        ("iOS-26-1", "iPhone 17 Pro Max", "wrong-size"),
        ("iOS-27-0", "iPhone 17 Pro", "too-new"),
        ("watchOS-26-1", "iPhone 17 Pro", "not-ios"),
    )
    assert mod.pick_device("iphone", "26.1", listing) == ("best", "iPhone 17 Pro")
    assert mod.pick_device("iphone", "18.10", listing)[0] == "old"


def test_pick_device_fails_without_a_matching_screen():
    with pytest.raises(SystemExit, match="ipad"):
        mod.pick_device("ipad", "26.1", _listing(("iOS-26-1", "iPad mini (A17 Pro)", "x")))


def _png(path, width, height, color_type=2):
    path.parent.mkdir(parents=True, exist_ok=True)
    ihdr = struct.pack(">IIBB", width, height, 8, color_type)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + struct.pack(">I4s", 13, b"IHDR") + ihdr)


def test_check_accepts_portrait_iphone_and_landscape_ipad(tmp_path):
    _png(tmp_path / "iphone/01.png", 1206, 2622)
    _png(tmp_path / "ipad/01.png", 2752, 2064)
    assert mod.check_folder(tmp_path) == []
    assert mod.main(["check", str(tmp_path)]) == 0


def test_check_reports_size_alpha_and_missing_device(tmp_path):
    _png(tmp_path / "iphone/01.png", 750, 1334)
    _png(tmp_path / "iphone/02.png", 1206, 2622, color_type=6)
    problems = "\n".join(mod.check_folder(tmp_path))
    assert "iphone/01.png: 750 x 1334 is not accepted" in problems
    assert "iphone/02.png: not plain RGB" in problems
    assert "ipad: 0 screenshots" in problems
    assert mod.main(["check", str(tmp_path)]) == 1


def test_normal_project_does_not_contain_the_screenshot_setup():
    project = (ROOT / "ios/project.yml").read_text(encoding="utf-8")
    assert "Screenshots" not in project
    assert "NSAllowsLocalNetworking" not in project
