#!/usr/bin/env python3
"""Helper for the App Store screenshot workflow (BITB-536, .github/workflows/ios-screenshots.yml).

Subcommands:

* ``serve [--port N]``: mock API on 127.0.0.1 that answers the app with the sample conversations
  below. Verses are read from data/bible/kjv.json, never typed in here.
* ``pick-device iphone|ipad``: UDID of an installed simulator whose screen has a size App Store
  Connect accepts.
* ``check DIR``: every DIR/iphone and DIR/ipad PNG has an accepted size and no alpha channel.

Stdlib only. Tests: python -m pytest scripts/test_ios_screenshots.py
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import subprocess  # nosec B404
import sys
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
KJV = ROOT / "data" / "bible" / "kjv.json"
DEFAULT_PORT = 8787

# Portrait sizes of the two required App Store Connect slots; landscape is the same, swapped.
ACCEPTED_SIZES = {
    "iphone": {(1206, 2622), (1179, 2556)},
    "ipad": {(2064, 2752), (2048, 2732)},
}
MAX_SCREENSHOTS = 10
# Simulators with one of those screens, best first.
DEVICE_NAMES = {
    "iphone": [
        "iPhone 17 Pro",
        "iPhone 17",
        "iPhone 16 Pro",
        "iPhone 16",
        "iPhone 15 Pro",
        "iPhone 15",
    ],
    "ipad": [
        "iPad Pro 13-inch (M5)",
        "iPad Pro 13-inch (M4)",
        "iPad Air 13-inch (M3)",
        "iPad Air 13-inch (M2)",
    ],
}

# Sample answers. ``{Book C:V}`` becomes the verse text, ``[Book C:V]`` a verse link. The questions
# and first follow-ups must match ios/Screenshots/StoreScreenshots.swift.
CONVERSATIONS: list[dict[str, Any]] = [
    {
        "question": "How can I forgive someone who hurt me?",
        "answer": (
            "Forgiving someone who hurt you takes courage, and it often takes time.\n\n"
            '"{Ephesians 4:32}" ([Ephesians 4:32])\n\n'
            "Forgiveness starts with what God has already given you. You can begin today with one "
            "honest prayer."
        ),
        "follow_ups": ["What if I still feel angry?", "Does forgiving mean forgetting?"],
    },
    {
        "question": "Help me find peace before a hard day",
        "answer": (
            "It is natural to feel uneasy before a hard day. Jesus left his friends this promise:\n\n"
            '"{John 14:27}" ([John 14:27])\n\n'
            "Take a slow breath, and let his peace go with you into the day."
        ),
        "follow_ups": ["How can I pray when I am anxious?", "Share a verse about courage"],
    },
    {
        "question": "I feel alone and lost. Where can I find comfort?",
        "answer": (
            "I'm sorry you are carrying this. You are not as alone as it feels.\n\n"
            '"{Psalms 34:18}" ([Psalms 34:18])\n\n'
            "God comes close when your heart is hurting. Jesus offers the same welcome:\n\n"
            '"{Matthew 11:28}" ([Matthew 11:28])\n\n'
            "You can come to him just as you are today."
        ),
        "follow_ups": ["How can I pray when I have no words?", "Show me more verses about hope"],
    },
]

_REFERENCE = r"([1-3]? ?[A-Za-z ]+) (\d+):(\d+)"


@lru_cache(maxsize=1)
def _bible() -> dict[str, list[list[str]]]:
    return {book["name"]: book["chapters"] for book in json.loads(KJV.read_text(encoding="utf-8"))}


def clean_verse(raw: str) -> str:
    """Verse text without the file's markup: ``{note: ...}`` margin notes, ``{added}`` words' braces,
    and a psalm's ``[title]`` in front of verse 1."""
    text = re.sub(r"\s*\{[^{}]*:[^{}]*\}", "", raw)
    text = text.replace("{", "").replace("}", "")
    return re.sub(r"^\[[^\]]*\]\s*", "", text).strip()


def verse_text(book: str, chapter: int, verse: int) -> str:
    return clean_verse(_bible()[book][chapter - 1][verse - 1])


def _verse(book: str, chapter: int, verse: int) -> dict[str, Any]:
    return {
        "book": book,
        "chapter": chapter,
        "verse": verse,
        "text": verse_text(book, chapter, verse),
        "translation": "kjv",
        "relevance_score": 0.9,
    }


def build_reply(template: str) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    """The answer text, its citation spans and the verses behind them."""
    filled = re.sub(
        r"\{" + _REFERENCE + r"\}", lambda m: verse_text(m[1], int(m[2]), int(m[3])), template
    )
    text = ""
    spans: list[dict[str, Any]] = []
    verses: list[dict[str, Any]] = []
    position = 0
    for match in re.finditer(r"\[" + _REFERENCE + r"\]", filled):
        text += filled[position : match.start()]
        book, chapter, verse = match[1], int(match[2]), int(match[3])
        reference = match[0][1:-1]
        start = len(text.encode("utf-16-le")) // 2
        spans.append(
            {
                "text": reference,
                "start": start,
                "end": start + len(reference),
                "occurrence": 0,
                "book": book,
                "chapter": chapter,
                "verse": verse,
            }
        )
        verses.append(_verse(book, chapter, verse))
        text += reference
        position = match.end()
    return text + filled[position:], spans, verses


def stream_events(message: str) -> list[dict[str, Any]]:
    """The events of POST /api/v1/chat/stream for one of the sample questions."""
    for index, conversation in enumerate(CONVERSATIONS):
        if conversation["question"] == message.strip():
            break
    else:
        raise KeyError(message)
    text, spans, verses = build_reply(conversation["answer"])
    return [
        {
            "type": "metadata",
            "message_id": f"sample-{index}",
            "scripture_context": {"verses": verses},
        },
        {"type": "content", "content": text},
        {
            "type": "completion",
            "verses_cited": [span["text"] for span in spans],
            "resolved_verses": verses,
            "follow_ups": conversation["follow_ups"],
            "citations": spans,
        },
    ]


def chapter_response(book: str, chapter: int) -> dict[str, Any]:
    verses = _bible()[book][chapter - 1]
    return {
        "book": book,
        "chapter": chapter,
        "translation": "kjv",
        "translation_name": "King James Version",
        "verses": [{"verse": n, "text": clean_verse(raw)} for n, raw in enumerate(verses, 1)],
    }


class MockAPI(BaseHTTPRequestHandler):
    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, value: Any) -> None:
        self._send(status, "application/json", json.dumps(value).encode())

    def do_GET(self) -> None:
        path = unquote(urlsplit(self.path).path)
        chapter = re.fullmatch(r"/api/v1/scripture/chapter/([^/]+)/(\d+)", path)
        if path == "/config":
            self._json(200, {"chat": {"session_max_requests": 50}})
        elif chapter:
            try:
                self._json(200, chapter_response(chapter[1], int(chapter[2])))
            except (KeyError, IndexError):
                self._json(404, {"detail": "not found"})
        else:
            self._json(404, {"detail": "not found"})

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if urlsplit(self.path).path != "/api/v1/chat/stream":
            self._json(404, {"detail": "not found"})
            return
        message = json.loads(body).get("message", "")
        try:
            events = stream_events(message)
        except KeyError:
            print(f"no sample answer for: {message!r}", file=sys.stderr, flush=True)
            self._json(400, {"detail": "no sample answer"})
            return
        lines = [f"data: {json.dumps(event)}\n\n" for event in events] + ["data: [DONE]\n\n"]
        self._send(200, "text/event-stream", "".join(lines).encode())


def _numbers(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", text))


def pick_device(family: str, sdk: str, listing: dict[str, Any]) -> tuple[str, str]:
    """(UDID, name) of the best simulator on the newest iOS runtime the SDK can use."""
    best: tuple[tuple[int, ...], int, str, str] | None = None
    for runtime, devices in listing["devices"].items():
        version = _numbers(runtime.rsplit("iOS-", 1)[1]) if "iOS-" in runtime else ()
        if not (17, 0) <= version[:2] <= _numbers(sdk)[:2]:
            continue
        for device in devices:
            if not device.get("isAvailable", True) or device["name"] not in DEVICE_NAMES[family]:
                continue
            rank = -DEVICE_NAMES[family].index(device["name"])
            candidate = (version, rank, device["udid"], device["name"])
            if best is None or candidate[:2] > best[:2]:
                best = candidate
    if best is None:
        raise SystemExit(f"no {family} simulator with an App Store screen size is installed")
    return best[2], best[3]


def check_folder(folder: Path) -> list[str]:
    """Problems App Store Connect would reject; empty when the folder is ready to upload."""
    problems = []
    for family, sizes in ACCEPTED_SIZES.items():
        files = sorted((folder / family).glob("*.png"))
        if not 1 <= len(files) <= MAX_SCREENSHOTS:
            problems.append(f"{family}: {len(files)} screenshots, need 1 to {MAX_SCREENSHOTS}")
        for file in files:
            header = file.read_bytes()[:26]
            if header[:8] != b"\x89PNG\r\n\x1a\n":
                problems.append(f"{family}/{file.name}: not a PNG")
                continue
            width, height, _depth, color_type = struct.unpack(">IIBB", header[16:26])
            if (min(width, height), max(width, height)) not in sizes:
                problems.append(f"{family}/{file.name}: {width} x {height} is not accepted")
            if color_type != 2:
                problems.append(f"{family}/{file.name}: not plain RGB (color type {color_type})")
    return problems


def _run(*command: str) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout  # nosec B603


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="App Store screenshot helper (BITB-536)")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=DEFAULT_PORT)
    commands.add_parser("pick-device").add_argument("family", choices=sorted(DEVICE_NAMES))
    commands.add_parser("check").add_argument("folder", type=Path)
    args = parser.parse_args(argv)

    if args.command == "serve":
        ThreadingHTTPServer(("127.0.0.1", args.port), MockAPI).serve_forever()
    elif args.command == "pick-device":
        sdk = _run("xcrun", "--sdk", "iphonesimulator", "--show-sdk-version").strip()
        listing = json.loads(_run("xcrun", "simctl", "list", "devices", "available", "--json"))
        udid, name = pick_device(args.family, sdk, listing)
        print(f"{args.family}: {name}", file=sys.stderr)
        print(udid)
    else:
        problems = check_folder(args.folder)
        for problem in problems:
            print(f"ERROR: {problem}", file=sys.stderr)
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
