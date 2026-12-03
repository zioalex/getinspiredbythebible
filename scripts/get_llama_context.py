#!/usr/bin/env python3
"""Query llama.cpp server for model context windows.

Usage:
    python scripts/get_llama_context.py [--base-url URL] [--cache-dir DIR] [--ttl-hours N]

Outputs JSON: {"model_id": context_window, ...}
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import httpx


DEFAULT_BASE_URL = "http://llama-cpp:8080/v1"
DEFAULT_CACHE_DIR = Path.home() / ".cache" / "opencode"
DEFAULT_TTL_HOURS = 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Query llama.cpp for model context windows")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("LLAMA_CPP_BASE_URL", DEFAULT_BASE_URL),
        help="Base URL of llama.cpp server (default: $LLAMA_CPP_BASE_URL or http://llama-cpp:8080/v1)",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=DEFAULT_CACHE_DIR,
        help=f"Cache directory (default: {DEFAULT_CACHE_DIR})",
    )
    parser.add_argument(
        "--ttl-hours",
        type=int,
        default=DEFAULT_TTL_HOURS,
        help=f"Cache TTL in hours (default: {DEFAULT_TTL_HOURS})",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Ignore cache and query server",
    )
    return parser.parse_args()


def get_cache_path(cache_dir: Path) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / "llama_context.json"


def load_cache(cache_path: Path, ttl_hours: int) -> dict[str, Any] | None:
    if not cache_path.exists():
        return None
    try:
        data = json.loads(cache_path.read_text())
        cached_at = data.get("_cached_at", 0)
        if time.time() - cached_at > ttl_hours * 3600:
            return None
        return data
    except (json.JSONDecodeError, OSError):
        return None


def save_cache(cache_path: Path, data: dict[str, int]) -> None:
    data["_cached_at"] = time.time()
    cache_path.write_text(json.dumps(data, indent=2))


def query_llama_cpp(base_url: str) -> dict[str, int]:
    """Query llama.cpp /v1/models endpoint for context windows."""
    url = f"{base_url.rstrip('/')}/models"
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        print(f"Warning: Failed to query llama.cpp at {url}: {e}", file=sys.stderr)
        return {}

    models = data.get("data", [])
    result = {}
    for m in models:
        model_id = m.get("id")
        if not model_id:
            continue
        # llama.cpp OpenAI-compatible API may include max_context_length
        context = m.get("max_context_length") or m.get("context_length") or 32768
        result[model_id] = int(context)
    return result


def main() -> int:
    args = parse_args()

    cache_path = get_cache_path(args.cache_dir)

    if not args.force_refresh:
        cached = load_cache(cache_path, args.ttl_hours)
        if cached is not None:
            # Remove internal fields
            cached.pop("_cached_at", None)
            json.dump(cached, sys.stdout, indent=2)
            sys.stdout.write("\n")
            return 0

    result = query_llama_cpp(args.base_url)

    if not result:
        print("Warning: No models returned from llama.cpp, using defaults", file=sys.stderr)
        result = {"gemma-4-26b": 32768}

    save_cache(cache_path, result)

    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
