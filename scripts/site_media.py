#!/usr/bin/env python3
"""The site's large files: kept in a GitHub release, named in git by their hash.

    uv run --no-project python scripts/site_media.py publish <file>...

`scripts/site/media.sha256` is the manifest, in `sha256sum` format: one `<sha256>  <name>`
line per file. The files are assets of the release `site-media`, each under
`<first 12 hex of its sha256>-<name>`. `scripts/build-site.py` imports `read_manifest` and
`fetch` and fills the site's `media/` with them; every hash is checked, and a total over
`MAX_TOTAL_BYTES` is refused.

`publish` is for a film's author, never CI. It creates the release when it is absent, uploads
the assets that are absent, and prints the manifest lines to commit. It never replaces or
deletes an asset, so an older commit still builds with the film it names. It needs `gh`,
logged in with write access. Exit codes: 0 done, 1 refused.

Standard library only: the site build runs without `fr`.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import IO, NamedTuple

REPO_SLUG = "derio-net/super-fr"
TAG = "site-media"
MAX_TOTAL_BYTES = 700_000_000  # a published Pages site may be no larger than 1 GB
TIMEOUT = 60.0  # seconds without an answer or a byte
_CHUNK = 1 << 20
_SHA256 = re.compile(r"[0-9a-f]{64}")
_NAME = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*")

Runner = Callable[[list[str]], subprocess.CompletedProcess[str]]


class MediaError(Exception):
    """The media cannot be read, fetched or published as asked."""


class Media(NamedTuple):
    """One file of the manifest."""

    sha256: str
    name: str


# -- the manifest ----------------------------------------------------------------------


def parse_manifest(text: str, source: str) -> list[Media]:
    """The files that *text* lists; a refusal names *source* and the line."""
    entries: list[Media] = []
    seen: set[str] = set()
    for n, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        sha, _, name = line.partition("  ")
        if not _SHA256.fullmatch(sha):
            raise MediaError(f"{source}:{n}: {line!r} is not `<64 lower-case hex>  <name>`")
        if not _NAME.fullmatch(name):
            raise MediaError(
                f"{source}:{n}: the name {name!r} may hold only letters, digits, '.', '_' and "
                "'-', and may not start with a dot"
            )
        if name.lower() in seen:  # one file on a case-insensitive disk
            raise MediaError(f"{source}:{n}: {name} is listed twice")
        seen.add(name.lower())
        entries.append(Media(sha, name))
    return entries


def read_manifest(path: Path) -> list[Media]:
    """The files the manifest at *path* lists, in its order."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise MediaError(f"cannot read the manifest {path}: {e}") from e
    return parse_manifest(text, path.name)


def asset_name(sha256: str, name: str) -> str:
    """The name of a file's release asset."""
    return f"{sha256[:12]}-{name}"


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()  # not hashlib.file_digest: uv may pick a Python older than 3.11
    with path.open("rb") as f:
        while chunk := f.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


# -- fetch -------------------------------------------------------------------------------


def _store(stream: IO[bytes], entry: Media, size: int, dest: Path) -> None:
    """Write *stream* to *dest* under the entry's name, once its size and hash are right."""
    part = dest / f".{entry.name}.part"  # no manifest name starts with a dot
    digest = hashlib.sha256()
    got = 0
    try:
        with part.open("wb") as out:
            while got <= size and (chunk := stream.read(_CHUNK)):
                got += len(chunk)
                digest.update(chunk)
                out.write(chunk)
        if got != size:
            raise MediaError(f"{entry.name}: read {got} of {size} bytes")
        if digest.hexdigest() != entry.sha256:
            raise MediaError(
                f"{entry.name}: its sha256 is {digest.hexdigest()}, the manifest says "
                f"{entry.sha256}"
            )
        part.replace(dest / entry.name)
    finally:
        part.unlink(missing_ok=True)


def _content_length(url: str, name: str) -> int:
    request = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
        length = answer.headers.get("Content-Length") or ""
    if not length.isdecimal():
        raise MediaError(f"{name}: {url} answered with no usable Content-Length")
    return int(length)


def fetch(
    entries: Sequence[Media],
    dest: Path,
    *,
    base_url: str,
    source: Path | None = None,
    budget: int = MAX_TOTAL_BYTES,
) -> None:
    """Put every file of *entries* into *dest*, its hash checked.

    A file comes from the directory *source* when it is there, so a preview needs only what is
    not published yet; else from the release of the repo at *base_url*.
    One already in *dest* with the right hash is kept; one with a wrong hash is removed first,
    so a refusal never leaves it there. The sizes are summed before the first file is written.
    """
    # A file with the wrong hash is removed from *dest*, and here it may be the only copy.
    # `samefile`, since a disk that ignores case has many names for one directory.
    if source is not None and not source.is_dir():
        raise MediaError(f"cannot take the media from {source}: it is not a directory")
    if source is not None and dest.exists() and source.samefile(dest):
        raise MediaError(f"cannot take the media from {source}: the build writes them there")

    def url(entry: Media) -> str:
        return f"{base_url}/releases/download/{TAG}/{asset_name(*entry)}"

    def local(entry: Media) -> Path | None:
        return source / entry.name if source and (source / entry.name).is_file() else None

    sizes: dict[Media, int] = {}
    wanted: list[Media] = []
    try:
        for entry in entries:
            held = dest / entry.name
            if held.is_file():
                if _file_sha256(held) == entry.sha256:
                    sizes[entry] = held.stat().st_size
                    continue
                held.unlink()
            wanted.append(entry)
    except OSError as e:
        raise MediaError(f"cannot read {dest}: {e}") from e
    for entry in wanted:
        try:
            if path := local(entry):
                sizes[entry] = path.stat().st_size
            else:
                sizes[entry] = _content_length(url(entry), entry.name)
        except (OSError, http.client.HTTPException) as e:
            missing = f"it is not in {source}, and " if source else ""
            raise MediaError(f"{entry.name}: {missing}{url(entry)}: {e}") from e
    total = sum(sizes.values())
    if total > budget:
        raise MediaError(
            f"the media files total {total / 1e6:.1f} MB, over the budget of "
            f"{budget / 1e6:.1f} MB: a published GitHub Pages site may be no larger than 1 GB"
        )
    for entry in wanted:
        try:
            dest.mkdir(parents=True, exist_ok=True)
            with (
                path.open("rb")
                if (path := local(entry))
                else urllib.request.urlopen(url(entry), timeout=TIMEOUT)
            ) as stream:
                _store(stream, entry, sizes[entry], dest)
        except (OSError, http.client.HTTPException) as e:
            raise MediaError(f"{entry.name}: {e}") from e


# -- publish -----------------------------------------------------------------------------


def _gh(args: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(["gh", *args], capture_output=True, text=True)
    except OSError as e:
        raise MediaError(f"cannot run gh: {e}") from e


def _call(runner: Runner, args: list[str]) -> None:
    done = runner(args)
    if done.returncode != 0:
        raise MediaError(f"`gh {' '.join(args[:3])}` failed: {done.stderr.strip()}")


def _release_assets(runner: Runner) -> dict[str, str] | None:
    """The release's assets, name to upload state, or None when GitHub says it is absent."""
    fields = "tagName,isDraft,isPrerelease,assets"
    done = runner(["release", "view", TAG, "-R", REPO_SLUG, "--json", fields])
    if done.returncode != 0:
        if done.stderr.strip() == "release not found":
            return None
        raise MediaError(f"cannot read the release {TAG}: {done.stderr.strip()}")
    try:
        data = json.loads(done.stdout)
        if data["tagName"] != TAG:
            raise MediaError(f"gh answered with the release {data['tagName']!r}, not {TAG}")
        if data["isDraft"] or not data["isPrerelease"]:
            raise MediaError(f"the release {TAG} must be a published prerelease; fix it by hand")
        return {a["name"]: a["state"] for a in data["assets"]}
    except (ValueError, KeyError, TypeError) as e:
        raise MediaError(f"gh's answer about {TAG} is not a release: {done.stdout[:200]!r}") from e


def publish(files: Sequence[Path], runner: Runner) -> None:
    """Upload each of *files* that the release lacks, then print the manifest lines of all."""
    try:
        lines = [f"{_file_sha256(path)}  {path.name}" for path in files]
    except OSError as e:
        raise MediaError(str(e)) from e
    entries = parse_manifest("\n".join(lines), "publish")
    assets = _release_assets(runner)
    if assets is None:
        assets = {}
        _call(
            runner,
            [
                *("release", "create", TAG, "-R", REPO_SLUG, "--prerelease", "--latest=false"),
                *("--title", "Site media"),
                "--notes",
                "Videos and posters of the published site, named by scripts/site/media.sha256. "
                "This is not a product release. Assets are only added, never replaced or deleted.",
            ],
        )
    for path, entry in zip(files, entries):  # one entry a file; `strict` needs Python 3.10
        asset = asset_name(*entry)
        state = assets.get(asset)
        if state == "uploaded":
            continue
        if state is not None:
            raise MediaError(
                f"the asset {asset} is {state!r}: its upload did not finish; delete it by hand "
                "and publish again"
            )
        with tempfile.TemporaryDirectory() as tmp:
            # gh names an asset after its file, so the file is offered under the asset's name
            link = Path(tmp) / asset
            link.symlink_to(path.resolve())
            _call(runner, ["release", "upload", TAG, str(link), "-R", REPO_SLUG])
    print("\n".join(lines))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="The published site's large files")
    commands = ap.add_subparsers(dest="command", required=True)
    add = commands.add_parser("publish", help="upload files and print their manifest lines")
    add.add_argument("files", nargs="+", type=Path, metavar="file")
    a = ap.parse_args(argv)
    try:
        publish(a.files, _gh)
    except MediaError as e:
        print(f"site-media: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
