#!/usr/bin/env python3
"""Check the Android library checksum list against the original publishers (BITB-493).

Gradle writes android/gradle/verification-metadata.xml from whatever it downloaded, and CI downloads
through a mirror. So every newly listed file is compared with what its original repository publishes,
never with the mirror. Standard library only.

    check         compare an old and a new list; verify every added file (or one shard of them)
    summary       compare an old and a new list and write which libraries were added
    add-platforms list the aapt2 jars of all three operating systems
    collect       copy the files of the added entries, so that `check` can run on another machine

Exit codes: 0 fine, 1 something is wrong (do not accept the list), 3 could not be checked (re-run).
"""

from __future__ import annotations

import argparse
import email.utils
import hashlib
import http.client
import json
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

NAMESPACE = "{https://schema.gradle.org/dependency-verification}"
FILES_DIR = Path("caches", "modules-2", "files-2.1")

# The repositories the libraries come from. The Maven Central mirror must never appear here.
REPOSITORIES: dict[str, str] = {
    "google": "https://dl.google.com/dl/android/maven2/",
    "central": "https://repo1.maven.org/maven2/",
    "portal": "https://plugins.gradle.org/m2/",
    "jitpack": "https://jitpack.io/",
}

SAFE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._+-]*")
SHA256 = re.compile(r"[0-9a-f]{64}")
XML_DECLARATION = re.compile(r'\A<\?xml version="1\.0" encoding="UTF-8"\?>')
CONFIGURATION_TAG = re.compile(r"<\s*/?\s*(?:[\w.-]+:)?configuration\b")
SHA1 = re.compile(r"[0-9a-f]{40}")

# The start of the list, exactly as Gradle writes it. Gradle reads `<verify-metadata> true <` as false,
# ignores namespaces and accepts a second <configuration>, so the settings are compared as text.
HEADER = """\
<?xml version="1.0" encoding="UTF-8"?>
<verification-metadata xmlns="https://schema.gradle.org/dependency-verification" \
xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" \
xsi:schemaLocation="https://schema.gradle.org/dependency-verification \
https://schema.gradle.org/dependency-verification/dependency-verification-1.3.xsd">
   <configuration>
      <verify-metadata>true</verify-metadata>
      <verify-signatures>false</verify-signatures>
      <trusted-artifacts>
         <trust file=".*-(sources|javadoc)[.]jar" regex="true"/>
      </trusted-artifacts>
   </configuration>
   <components"""

THREADS = 4
TIME_BUDGET_SECONDS = 1800
REQUEST_TIMEOUT_SECONDS = 60
MAX_DELAY_SECONDS = 120
MAX_DOWNLOAD_BYTES = 400 * 1024 * 1024
SUMMARY_MAX_LINES = 300

EXIT_OK, EXIT_WRONG, EXIT_UNCHECKED = 0, 1, 3


class ListError(Exception):
    """The list or a file is not what it should be."""


class UncheckedError(Exception):
    """A repository did not give an answer."""


class Artifact(NamedTuple):
    group: str
    name: str
    version: str
    file: str

    @property
    def coordinates(self) -> str:
        return f"{self.group}:{self.name}:{self.version}"

    @property
    def directory(self) -> str:
        """Path of the version folder in a Maven repository."""
        return f"{self.group.replace('.', '/')}/{self.name}/{self.version}/"

    def __str__(self) -> str:
        return f"{self.coordinates} {self.file}"


class Metadata(NamedTuple):
    configuration: str
    artifacts: dict[Artifact, ET.Element]


# --- Reading the list ---------------------------------------------------------------------------


def _canonical(element: ET.Element) -> str:
    """The element without layout, so that only real changes differ."""
    children = "".join(_canonical(child) for child in element)
    text = (element.text or "").strip()
    return f"<{element.tag} {sorted(element.attrib.items())} {text!r}>{children}</>"


def _safe(value: str | None) -> str:
    if value is None or ".." in value or not SAFE_NAME.fullmatch(value):
        raise ListError(f"unsafe name in the list: {value!r}")
    return value


def _parse_xml(path: Path) -> ET.Element:
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as error:
        raise ListError(f"{path.name} is not UTF-8") from error
    # Gradle never writes comments, CDATA, a DTD or processing instructions. Its parser reads
    # `tr<!-- x -->ue` differently from Python's, which could switch verification off unseen.
    body = XML_DECLARATION.sub("", text, count=1)
    if "<!" in body or "<?" in body:
        raise ListError(f"{path.name} has a comment, CDATA, DTD or processing instruction")
    if not text.startswith(HEADER) or len(CONFIGURATION_TAG.findall(text)) != 2:
        raise ListError(
            f"{path.name}: the <configuration> block changed or the start of the list did; "
            "only a person may change them, together with HEADER in this script"
        )
    try:
        return ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as error:
        raise ListError(f"{path.name} is not valid XML: {error}") from error


def _read_component(component: ET.Element, artifacts: dict[Artifact, ET.Element]) -> None:
    group, name, version = (_safe(component.get(k)) for k in ("group", "name", "version"))
    for element in component:
        if element.tag != f"{NAMESPACE}artifact":
            raise ListError(f"unexpected element in {group}:{name}:{version}")
        artifact = Artifact(group, name, version, _safe(element.get("name")))
        if artifact in artifacts:
            raise ListError(f"listed twice: {artifact}")
        artifacts[artifact] = element


def read_metadata(path: Path) -> Metadata:
    root = _parse_xml(path)
    expected = [f"{NAMESPACE}configuration", f"{NAMESPACE}components"]
    if root.tag != f"{NAMESPACE}verification-metadata" or [c.tag for c in root] != expected:
        raise ListError(f"{path.name} is not a dependency verification list")
    configuration, components = root
    artifacts: dict[Artifact, ET.Element] = {}
    for component in components:
        if component.tag != f"{NAMESPACE}component":
            raise ListError(f"unexpected element among the components of {path.name}")
        _read_component(component, artifacts)
    return Metadata(_canonical(configuration), artifacts)


def listed_sha256(artifact: Artifact, element: ET.Element) -> str:
    """The one checksum of a new entry. Anything else, such as `also-trust`, is refused."""
    checksums = list(element)
    if len(checksums) != 1 or checksums[0].tag != f"{NAMESPACE}sha256" or len(checksums[0]):
        raise ListError(f"not exactly one sha256 (also-trust?): {artifact}")
    value = checksums[0].get("value", "")
    if not SHA256.fullmatch(value):
        raise ListError(f"malformed sha256: {artifact}")
    return value


def compare(old: Metadata, new: Metadata) -> tuple[list[str], list[Artifact]]:
    """Problems with what was already recorded, and the entries that were added."""
    problems = []
    if old.configuration != new.configuration:
        problems.append("the <configuration> block changed")
    for artifact, element in old.artifacts.items():
        if artifact not in new.artifacts:
            problems.append(f"recorded entry was removed: {artifact}")
        elif _canonical(element) != _canonical(new.artifacts[artifact]):
            problems.append(f"recorded checksum changed: {artifact}")
    added = sorted(set(new.artifacts) - set(old.artifacts))
    return problems, added


# --- Downloaded files ---------------------------------------------------------------------------


def _digest(path: Path, algorithm: str) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, algorithm).hexdigest()


def find_file(gradle_home: Path, artifact: Artifact, sha256: str) -> Path:
    """The downloaded file with the listed checksum (the cache may use another file name)."""
    folder = gradle_home / FILES_DIR / artifact.group / artifact.name / artifact.version
    for path in sorted(folder.glob("*/*"), key=lambda p: p.name != artifact.file):
        if path.is_file() and not path.is_symlink() and _digest(path, "sha256") == sha256:
            return path
    raise ListError(f"no downloaded file has the listed sha256: {artifact}")


# --- Asking the original repositories -----------------------------------------------------------


class Response(NamedTuple):
    status: int  # 0: no answer at all
    headers: Mapping[str, str]
    body: bytes


def urllib_transport(url: str, timeout: float) -> Response:
    request = urllib.request.Request(url, headers={"User-Agent": "android-verification"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            body = answer.read(MAX_DOWNLOAD_BYTES + 1)
            length = answer.headers.get("Content-Length")
            known = length is not None and length.strip().isdecimal()
            if "Transfer-Encoding" in answer.headers:
                known = False
            if known and len(body) < min(int(length or 0), MAX_DOWNLOAD_BYTES + 1):
                return Response(0, {}, b"")  # cut off: ask again, this is not a different file
            return Response(answer.status, dict(answer.headers), body)
    except urllib.error.HTTPError as error:
        return Response(error.code, dict(error.headers or {}), b"")
    except (urllib.error.URLError, http.client.HTTPException, OSError):
        return Response(0, {}, b"")


def _retry_after(headers: Mapping[str, str]) -> float | None:
    value = next((v for k, v in headers.items() if k.lower() == "retry-after"), "").strip()
    if value.isdigit():
        return float(value)
    try:
        return email.utils.parsedate_to_datetime(value).timestamp() - time.time()
    except (TypeError, ValueError):
        return None


class Fetcher:
    """GET with backoff on 429/5xx/no answer, all requests together within one time budget."""

    def __init__(
        self,
        transport: Callable[[str, float], Response] = urllib_transport,
        budget: float = TIME_BUDGET_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._transport = transport
        self._clock = clock
        self._sleep = sleep
        self._deadline = clock() + budget
        self._paused: dict[str, float] = {}  # host -> not before; shared by all threads
        self._lock = threading.Lock()

    def get(self, url: str) -> bytes | None:
        """The body, or None for a real 404. Raises UncheckedError for anything else."""
        host = urllib.parse.urlsplit(url).netloc
        attempt = 0
        while True:
            self._wait(host, url)
            timeout = min(REQUEST_TIMEOUT_SECONDS, max(1.0, self._deadline - self._clock()))
            answer = self._transport(url, timeout)
            if answer.status == 404:
                return None
            if answer.status == 200:
                if len(answer.body) > MAX_DOWNLOAD_BYTES:
                    raise UncheckedError(f"too large: {url}")
                return answer.body
            if answer.status not in (0, 408, 429) and answer.status < 500:
                raise UncheckedError(f"HTTP {answer.status}: {url}")
            attempt += 1
            self._pause(host, answer, attempt)

    def _pause(self, host: str, answer: Response, attempt: int) -> None:
        asked = _retry_after(answer.headers)
        # Never less than the backoff: `Retry-After: 0` or a date in the past must not spin.
        delay = max(asked or 0.0, min(2.0**attempt, MAX_DELAY_SECONDS))
        with self._lock:
            self._paused[host] = max(self._paused.get(host, 0.0), self._clock() + delay)

    def _wait(self, host: str, url: str) -> None:
        with self._lock:
            resume = self._paused.get(host, 0.0)
        now = self._clock()
        if max(now, resume) >= self._deadline:
            raise UncheckedError(f"time ran out: {url}")
        if resume > now:
            self._sleep(resume - now)


# The groups android/settings.gradle.kts gives Google (pluginManagement content filter).
GOOGLE_ONLY = re.compile(r"(androidx|com\.android)(\..*)?")
GOOGLE_FIRST = re.compile(r"com\.google(\..*)?")


def repository_order(group: str, repositories: Mapping[str, str]) -> list[str]:
    """Base addresses to ask, in the order Gradle does (android/settings.gradle.kts)."""
    if GOOGLE_ONLY.fullmatch(group):
        keys = ["google"]
    elif GOOGLE_FIRST.fullmatch(group):
        keys = ["google", "central", "portal"]
    else:
        jitpack = ["jitpack"] if group.startswith("com.github.") else []
        # Google last: only reached when nobody else has the file, so it costs nothing otherwise.
        keys = ["central", *jitpack, "portal", "google"]
    return [repositories[key] for key in keys]


def _published(url: str, sha256: str, sha1: str, fetcher: Fetcher) -> tuple[bool, str] | None:
    """(is it our file, note) for the file at `url`; None when the repository does not have it."""
    checksum = fetcher.get(url + ".sha1")
    words = (checksum or b"").decode("ascii", "replace").split()
    listed = words[0].lower() if words and SHA1.fullmatch(words[0].lower()) else None
    if listed == sha1:
        return True, ""
    # No .sha1, an unreadable one, or one that differs: the file itself decides.
    content = fetcher.get(url)
    if content is None:
        return None if listed is None else (False, "")
    same = hashlib.sha256(content).hexdigest() == sha256
    note = f"the published .sha1 is wrong, the file itself matches: {url}" if listed else ""
    return same, note


def _module_url(base: str, artifact: Artifact, fetcher: Fetcher) -> str | None:
    """The address Gradle module metadata gives for a file that is published under another name."""
    module = f"{base}{artifact.directory}{artifact.name}-{artifact.version}.module"
    content = fetcher.get(module)
    if content is None:
        return None
    try:
        for variant in json.loads(content).get("variants", []):
            for entry in variant.get("files", []):
                if entry["name"] == artifact.file:
                    url = urllib.parse.urljoin(module, entry["url"])
                    return url if url.startswith(base) else None
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ListError(f"unreadable module file: {module}") from error
    return None


def verify_published(
    artifact: Artifact,
    sha256: str,
    sha1: str,
    fetcher: Fetcher,
    repositories: Mapping[str, str],
) -> str:
    """Compare with the first original repository that has the file. Returns a note or ""."""
    for base in repository_order(artifact.group, repositories):
        url = base + artifact.directory + artifact.file
        result = _published(url, sha256, sha1, fetcher)
        if result is None:
            mapped = _module_url(base, artifact, fetcher)
            result = None if mapped is None else _published(mapped, sha256, sha1, fetcher)
        if result is None:
            continue
        same, note = result
        if not same:
            host = urllib.parse.urlsplit(base).netloc
            raise ListError(f"differs from the file at {host}: {artifact}")
        return note
    raise ListError(f"not found in any original repository: {artifact}")


# --- Commands -----------------------------------------------------------------------------------


class Shard(NamedTuple):
    """Part `number` (from 0) of `total` equal parts."""

    number: int = 0
    total: int = 1

    def of(self, artifacts: Sequence[Artifact]) -> Sequence[Artifact]:
        return artifacts[self.number :: self.total]


def _shard(value: str) -> Shard:
    match = re.fullmatch(r"(\d+)/(\d+)", value)
    if not match or not int(match[1]) < int(match[2]):
        raise argparse.ArgumentTypeError(f"not I/N with 0 <= I < N: {value}")
    return Shard(int(match[1]), int(match[2]))


class Findings(NamedTuple):
    problems: list[str]
    unchecked: list[str]
    notes: list[str]


def verify_added(
    new: Metadata,
    added: Sequence[Artifact],
    gradle_home: Path,
    fetcher: Fetcher,
    repositories: Mapping[str, str],
) -> Findings:
    def one(artifact: Artifact) -> Findings:
        try:
            sha256 = listed_sha256(artifact, new.artifacts[artifact])
            sha1 = _digest(find_file(gradle_home, artifact, sha256), "sha1")
            note = verify_published(artifact, sha256, sha1, fetcher, repositories)
        except ListError as error:
            return Findings([str(error)], [], [])
        except UncheckedError as error:
            return Findings([], [f"{artifact} ({error})"], [])
        return Findings([], [], [note] if note else [])

    with ThreadPoolExecutor(THREADS) as pool:
        results = list(pool.map(one, added))
    return Findings(*(sum((r[i] for r in results), []) for i in range(3)))


def _bullets(lines: Sequence[str]) -> list[str]:
    # Messages quote names taken from the list or a repository: keep them inside the code span.
    shown = [f"- `{line.replace('`', chr(39))}`" for line in lines[:SUMMARY_MAX_LINES]]
    if len(lines) > SUMMARY_MAX_LINES:
        shown.append(f"- and {len(lines) - SUMMARY_MAX_LINES} more")
    return shown


def summary(
    added: Sequence[Artifact], findings: Findings = Findings([], [], []), build_failed: bool = False
) -> str:
    if findings.problems:
        title, lines = "The Android checksum list was NOT accepted", findings.problems
    elif findings.unchecked:
        title, lines = "The Android checksum list could not be checked, re-run", findings.unchecked
    else:
        title = "Libraries added to the Android checksum list"
        lines = sorted({artifact.coordinates for artifact in added})
    text = [f"### {title}", ""]
    if build_failed:
        text += ["**The Gradle build failed, so this list may be incomplete.** See `generate`.", ""]
    text += _bullets(lines)
    if findings.notes:
        text += ["", "Notes:", "", *_bullets(findings.notes)]
    return "\n".join(text) + "\n"


def _report(text: str, summary_path: Path | None) -> None:
    print(text)
    if summary_path:
        summary_path.write_text(text, encoding="utf-8")


def _compare_files(old_path: Path, new_path: Path) -> tuple[Metadata, list[str], list[Artifact]]:
    new = read_metadata(new_path)
    problems, added = compare(read_metadata(old_path), new)
    return new, problems, added


def check(
    old_path: Path,
    new_path: Path,
    gradle_home: Path,
    summary_path: Path | None,
    fetcher: Fetcher,
    repositories: Mapping[str, str],
    shard: Shard = Shard(),
) -> int:
    """The comparison of the two lists covers everything; `shard` only splits the downloads."""
    part: Sequence[Artifact] = []
    try:
        new, problems, added = _compare_files(old_path, new_path)
        # Nothing is asked for while the recorded entries are already wrong.
        if problems:
            findings = Findings(problems, [], [])
        else:
            part = shard.of(added)
            findings = verify_added(new, part, gradle_home, fetcher, repositories)
    except ListError as error:
        findings = Findings([str(error)], [], [])
    _report(summary(part, findings), summary_path)
    if findings.problems:
        return EXIT_WRONG
    if findings.unchecked:
        print(f"{len(findings.unchecked)} files could not be checked, re-run", file=sys.stderr)
        return EXIT_UNCHECKED
    print(f"{len(part)} added files match their original repositories")
    return EXIT_OK


def write_summary(old_path: Path, new_path: Path, out: Path, build_failed: bool) -> int:
    _, problems, added = _compare_files(old_path, new_path)
    findings = Findings(problems, [], [])
    _report(summary(added, findings, build_failed), out)
    return EXIT_WRONG if problems else EXIT_OK


def collect(old_path: Path, new_path: Path, gradle_home: Path, out: Path) -> int:
    new = read_metadata(new_path)
    _, added = compare(read_metadata(old_path), new)
    missing = 0
    # Never empty, or no artifact is uploaded and `check` stops before it can say what is wrong.
    out.mkdir(parents=True, exist_ok=True)
    (out / "README.txt").write_text("Files added to the Android checksum list.\n")
    for artifact in added:
        try:
            source = find_file(
                gradle_home, artifact, listed_sha256(artifact, new.artifacts[artifact])
            )
        except ListError as error:
            print(error, file=sys.stderr)  # `check` refuses the list for this entry
            missing += 1
            continue
        target = out / source.relative_to(gradle_home)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    print(f"collected {len(added) - missing} of {len(added)} files")
    return EXIT_OK


# --- aapt2 --------------------------------------------------------------------------------------

AAPT2 = re.compile(
    r'(?P<head><component group="com\.android\.tools\.build" name="aapt2" '
    r'version="(?P<version>[^"]*)">\n)(?P<body>.*?)(?P<tail>\n      </component>)',
    re.DOTALL,
)
ARTIFACT_BLOCK = re.compile(
    r'^         <artifact name="(?P<file>[^"]*)">.*?^         </artifact>', re.DOTALL | re.MULTILINE
)
PLATFORMS = ("linux", "osx", "windows")


def _entry(file: str, sha256: str) -> str:
    return (
        f'         <artifact name="{file}">\n'
        f'            <sha256 value="{sha256}" origin="Generated by Gradle"/>\n'
        "         </artifact>"
    )


def _download_platform(
    artifact: Artifact, gradle_home: Path, fetcher: Fetcher, repositories: Mapping[str, str]
) -> str:
    content = fetcher.get(repositories["google"] + artifact.directory + artifact.file)
    if content is None:
        raise ListError(f"Google does not publish {artifact}")
    sha1 = hashlib.sha1(content, usedforsecurity=False).hexdigest()
    folder = gradle_home / FILES_DIR / artifact.group / artifact.name / artifact.version / sha1
    folder.mkdir(parents=True, exist_ok=True)
    (folder / artifact.file).write_bytes(content)
    return hashlib.sha256(content).hexdigest()


def add_platforms(
    path: Path, gradle_home: Path, fetcher: Fetcher, repositories: Mapping[str, str]
) -> int:
    read_metadata(path)  # refuses unsafe names before they become addresses or paths

    def complete(match: re.Match[str]) -> str:
        blocks = {m["file"]: m[0] for m in ARTIFACT_BLOCK.finditer(match["body"])}
        for file in [f for f in blocks if f.endswith("-linux.jar")]:
            for platform in PLATFORMS[1:]:
                other = file.removesuffix("linux.jar") + f"{platform}.jar"
                if other not in blocks:
                    artifact = Artifact("com.android.tools.build", "aapt2", match["version"], other)
                    sha256 = _download_platform(artifact, gradle_home, fetcher, repositories)
                    blocks[other] = _entry(other, sha256)
                    print(f"added {artifact}")
        body = "\n".join(blocks[file] for file in sorted(blocks))
        return match["head"] + body + match["tail"]

    text = path.read_bytes().decode("utf-8")
    path.write_bytes(AAPT2.sub(complete, text).encode("utf-8"))
    return EXIT_OK


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "collect", "summary"):
        sub = commands.add_parser(command)
        sub.add_argument("--old", type=Path, required=True)
        sub.add_argument("--new", type=Path, required=True)
    for command in ("check", "collect"):
        commands.choices[command].add_argument("--gradle-home", type=Path, required=True)
    commands.choices["check"].add_argument("--summary", type=Path)
    commands.choices["check"].add_argument("--shard", type=_shard, default=Shard())
    commands.choices["summary"].add_argument("--out", type=Path, required=True)
    commands.choices["summary"].add_argument("--build-failed", action="store_true")
    commands.choices["collect"].add_argument("--out", type=Path, required=True)
    platforms = commands.add_parser("add-platforms")
    platforms.add_argument("--file", type=Path, required=True)
    platforms.add_argument("--gradle-home", type=Path, default=Path.home() / ".gradle")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    fetcher: Fetcher | None = None,
    repositories: Mapping[str, str] = REPOSITORIES,
) -> int:
    args = _arguments(argv)
    fetcher = fetcher or Fetcher()
    try:
        if args.command == "check":
            return check(
                args.old,
                args.new,
                args.gradle_home,
                args.summary,
                fetcher,
                repositories,
                args.shard,
            )
        if args.command == "summary":
            return write_summary(args.old, args.new, args.out, args.build_failed)
        if args.command == "collect":
            return collect(args.old, args.new, args.gradle_home, args.out)
        return add_platforms(args.file, args.gradle_home, fetcher, repositories)
    except ListError as error:
        print(error, file=sys.stderr)
        return EXIT_WRONG
    except UncheckedError as error:
        print(f"could not be checked, re-run: {error}", file=sys.stderr)
        return EXIT_UNCHECKED


if __name__ == "__main__":
    sys.exit(main())
