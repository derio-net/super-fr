"""The site's media: the manifest, the fetch and `publish` (spec explainer-video-pilot, R2-R5).

No test reaches the network: downloads come from an `http.server` in a thread, and `publish`
talks to a stand-in for `gh` that records its argument lists.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("site_media", REPO / "scripts" / "site_media.py")
assert _spec is not None and _spec.loader is not None
sm = importlib.util.module_from_spec(_spec)
sys.modules.setdefault("site_media", sm)
_spec.loader.exec_module(sm)

NOWHERE = "http://127.0.0.1:1/o/r"  # nothing listens there


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def media(name: str, data: bytes):
    return sm.Media(sha(data), name)


def manifest(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "media.sha256"
    path.write_text(text, encoding="utf-8")
    return path


# -- the manifest ----------------------------------------------------------------------


def test_manifest_lines_parse_and_blank_lines_are_skipped(tmp_path: Path) -> None:
    text = f"{'a' * 64}  film.mp4\n\n{'b' * 64}  film_2-x.jpg\n"
    assert sm.read_manifest(manifest(tmp_path, text)) == [
        sm.Media("a" * 64, "film.mp4"),
        sm.Media("b" * 64, "film_2-x.jpg"),
    ]


def test_an_empty_manifest_is_no_media(tmp_path: Path) -> None:
    assert sm.read_manifest(manifest(tmp_path, "")) == []


def test_an_absent_manifest_is_refused(tmp_path: Path) -> None:
    with pytest.raises(sm.MediaError, match="media.sha256"):
        sm.read_manifest(tmp_path / "media.sha256")


@pytest.mark.parametrize(
    "line",
    [
        f"{'g' * 64}  film.mp4",
        f"{'a' * 63}  film.mp4",
        f"{'a' * 64} film.mp4",
        f"{'a' * 64}  dir/film.mp4",
        f"{'a' * 64}  dir\\film.mp4",
        f"{'a' * 64}  .film.mp4",
        f"{'a' * 64}  ..",
        f"{'a' * 64}  my film.mp4",
        f"{'a' * 64}  film#1.mp4",
        f"{'a' * 64}  film.mp4 ",
        f"{'a' * 64}  ok.mp4",  # listed on line 1 already
        f"{'a' * 64}  OK.mp4",  # one file with ok.mp4 on a case-insensitive disk
    ],
)
def test_a_bad_manifest_line_is_refused_naming_the_line(tmp_path: Path, line: str) -> None:
    with pytest.raises(sm.MediaError, match=r"media\.sha256:2: "):
        sm.read_manifest(manifest(tmp_path, f"{'c' * 64}  ok.mp4\n{line}\n"))


def test_an_asset_name_carries_twelve_digits_of_the_hash() -> None:
    assert sm.asset_name("0123456789abcdef" * 4, "film.mp4") == "0123456789ab-film.mp4"


# -- fetch from a directory --------------------------------------------------------------


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "source"
    source.mkdir()
    return source, tmp_path / "site" / "media"


def test_files_are_copied_from_a_directory(dirs: tuple[Path, Path]) -> None:
    source, dest = dirs
    (source / "a.mp4").write_bytes(b"film")
    (source / "a.jpg").write_bytes(b"poster")
    sm.fetch(
        [media("a.mp4", b"film"), media("a.jpg", b"poster")], dest, base_url=NOWHERE, source=source
    )
    assert {p.name: p.read_bytes() for p in dest.iterdir()} == {
        "a.mp4": b"film",
        "a.jpg": b"poster",
    }


def test_no_media_makes_no_directory(dirs: tuple[Path, Path]) -> None:
    sm.fetch([], dirs[1], base_url=NOWHERE)
    assert not dirs[1].exists()


@pytest.mark.parametrize("held", [None, b"wrong"])
@pytest.mark.parametrize("stale", [None, b"an older cut"])
def test_a_missing_or_wrong_file_is_refused_and_not_left_behind(
    dirs: tuple[Path, Path], held: bytes | None, stale: bytes | None
) -> None:
    source, dest = dirs
    if held is not None:
        (source / "a.mp4").write_bytes(held)
    if stale is not None:
        dest.mkdir(parents=True)
        (dest / "a.mp4").write_bytes(stale)
    with pytest.raises(sm.MediaError, match=r"a\.mp4"):
        sm.fetch([media("a.mp4", b"film")], dest, base_url=NOWHERE, source=source)
    assert not dest.exists() or list(dest.iterdir()) == []


def test_a_file_already_there_is_kept_without_reading_its_source(dirs: tuple[Path, Path]) -> None:
    source, dest = dirs
    dest.mkdir(parents=True)
    (dest / "a.mp4").write_bytes(b"film")
    sm.fetch([media("a.mp4", b"film")], dest, base_url=NOWHERE, source=source)
    sm.fetch([media("a.mp4", b"film")], dest, base_url=NOWHERE)
    assert (dest / "a.mp4").read_bytes() == b"film"


def test_a_wrong_file_already_there_is_replaced(dirs: tuple[Path, Path]) -> None:
    source, dest = dirs
    dest.mkdir(parents=True)
    (dest / "a.mp4").write_bytes(b"an older cut")
    (source / "a.mp4").write_bytes(b"film")
    sm.fetch([media("a.mp4", b"film")], dest, base_url=NOWHERE, source=source)
    assert (dest / "a.mp4").read_bytes() == b"film"


def test_a_total_over_the_budget_is_refused_before_anything_is_copied(
    dirs: tuple[Path, Path],
) -> None:
    source, dest = dirs
    dest.mkdir(parents=True)
    (dest / "a.mp4").write_bytes(b"x" * 1_500_000)  # a kept file counts as well
    (source / "b.mp4").write_bytes(b"y" * 1_000_000)
    entries = [media("a.mp4", b"x" * 1_500_000), media("b.mp4", b"y" * 1_000_000)]
    with pytest.raises(sm.MediaError, match=r"2\.5 MB.*2\.4 MB.*1 GB"):
        sm.fetch(entries, dest, base_url=NOWHERE, source=source, budget=2_400_000)
    assert [p.name for p in dest.iterdir()] == ["a.mp4"]
    sm.fetch(entries, dest, base_url=NOWHERE, source=source, budget=2_500_000)
    assert (dest / "b.mp4").exists()


def test_a_python_without_file_digest_can_hash(
    dirs: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The documented `uv run --no-project` may pick 3.10, which lacks it."""
    monkeypatch.delattr(hashlib, "file_digest")
    source, dest = dirs
    (source / "a.mp4").write_bytes(b"film")
    entry = media("a.mp4", b"film")
    sm.fetch([entry], dest, base_url=NOWHERE, source=source)
    (source / "a.mp4").unlink()
    sm.fetch([entry], dest, base_url=NOWHERE, source=source)  # kept: its hash is read again
    assert (dest / "a.mp4").read_bytes() == b"film"


def test_taking_the_files_from_where_they_go_is_refused_and_keeps_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "media").mkdir()
    cut = tmp_path / "media" / "a.mp4"
    cut.write_bytes(b"the only copy of a new cut")
    source = tmp_path / "same"  # one directory under two names, as MEDIA is on a Mac's disk
    source.symlink_to(tmp_path / "media")
    monkeypatch.setattr(Path, "resolve", lambda self, strict=False: self)
    with pytest.raises(sm.MediaError, match="the build writes them there"):
        sm.fetch([media("a.mp4", b"film")], tmp_path / "media", base_url=NOWHERE, source=source)
    assert cut.read_bytes() == b"the only copy of a new cut"


def test_the_default_budget_is_700_mb() -> None:
    assert sm.MAX_TOTAL_BYTES == 700_000_000


# -- fetch from the release ----------------------------------------------------------------


@pytest.fixture(autouse=True)
def _no_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")


class Release:
    """A local server that stands in for the release's downloads."""

    def __init__(self) -> None:
        self.bodies: dict[str, bytes] = {}
        self.lengths: dict[str, int | None] = {}  # a Content-Length other than the body's
        self.requests: list[tuple[str, str]] = []
        self.stall = threading.Event()
        self.stalled = ""  # the method that gets no answer
        self.moved: dict[str, str] = {}  # GitHub answers an asset with a redirect
        release = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self) -> None:
                release.requests.append((self.command, self.path))
                if release.stalled == self.command:
                    release.stall.wait(10)
                    return
                if to := release.moved.get(self.path):
                    self.send_response(302)
                    self.send_header("Location", to)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                body = release.bodies.get(self.path)
                if body is None:
                    self.send_error(404)
                    return
                length = release.lengths.get(self.path, len(body))
                self.send_response(200)
                if length is not None:
                    self.send_header("Content-Length", str(length))
                self.end_headers()
                if self.command == "GET":
                    self.wfile.write(body)

            do_GET = do_HEAD = _answer  # noqa: N815

            def log_message(self, format: str, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/o/r"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def hold(self, entry, body: bytes, length: int | None = -1) -> None:
        path = f"/o/r/releases/download/site-media/{sm.asset_name(entry.sha256, entry.name)}"
        self.bodies[path] = body
        if length != -1:
            self.lengths[path] = length


@pytest.fixture
def release() -> Iterator[Release]:
    r = Release()
    yield r
    r.stall.set()
    r.server.shutdown()
    r.server.server_close()


def test_a_file_is_downloaded_from_its_release_asset(tmp_path: Path, release: Release) -> None:
    entry = media("a.mp4", b"film")
    release.hold(entry, b"film")
    sm.fetch([entry], tmp_path / "media", base_url=release.url)
    assert [p.name for p in (tmp_path / "media").iterdir()] == ["a.mp4"]
    assert (tmp_path / "media" / "a.mp4").read_bytes() == b"film"


def test_a_release_asset_is_reached_through_its_redirect(tmp_path: Path, release: Release) -> None:
    entry = media("a.mp4", b"film")
    release.hold(entry, b"film")
    (asset,) = release.bodies
    release.bodies["/elsewhere/1"] = release.bodies.pop(asset)
    release.moved[asset] = "/elsewhere/1"
    sm.fetch([entry], tmp_path / "media", base_url=release.url)
    assert (tmp_path / "media" / "a.mp4").read_bytes() == b"film"


def test_a_file_the_directory_lacks_comes_from_the_release(
    tmp_path: Path, release: Release
) -> None:
    """A preview of a second film: the first is published, and only the new one is at hand."""
    old, new = media("old.mp4", b"film"), media("new.mp4", b"second film")
    release.hold(old, b"film")
    (tmp_path / "cuts").mkdir()
    (tmp_path / "cuts" / "new.mp4").write_bytes(b"second film")
    dest = tmp_path / "media"
    sm.fetch([old, new], dest, base_url=release.url, source=tmp_path / "cuts")
    assert {p.name: p.read_bytes() for p in dest.iterdir()} == {
        "old.mp4": b"film",
        "new.mp4": b"second film",
    }
    assert not any("new.mp4" in path for _, path in release.requests)


def test_a_file_that_is_in_neither_place_is_refused_naming_both(
    tmp_path: Path, release: Release
) -> None:
    (tmp_path / "cuts").mkdir()
    (tmp_path / "cuts" / "a-v2.mp4").write_bytes(b"film")
    entry = media("a.mp4", b"film")
    with pytest.raises(
        sm.MediaError, match=rf"a\.mp4: it is not in .*cuts, and {release.url}.*-a\.mp4: .*404"
    ):
        sm.fetch([entry], tmp_path / "media", base_url=release.url, source=tmp_path / "cuts")


def test_a_directory_that_is_not_there_is_refused(tmp_path: Path, release: Release) -> None:
    entry = media("a.mp4", b"film")
    release.hold(entry, b"film")
    with pytest.raises(sm.MediaError, match="typo.*not a directory"):
        sm.fetch([entry], tmp_path / "media", base_url=release.url, source=tmp_path / "typo")


@pytest.mark.parametrize(
    ("body", "length", "reason"),
    [
        (None, -1, "404"),
        (b"fil", 4, "3 of 4 bytes"),
        (b"film", None, "Content-Length"),
        (b"flim", -1, "sha256"),
    ],
)
def test_a_bad_download_is_refused_naming_the_file(
    tmp_path: Path, release: Release, body: bytes | None, length: int | None, reason: str
) -> None:
    entry = media("a.mp4", b"film")
    if body is not None:
        release.hold(entry, body, length)
    with pytest.raises(sm.MediaError, match=rf"a\.mp4.*{reason}"):
        sm.fetch([entry], tmp_path / "media", base_url=release.url)
    assert not list(tmp_path.rglob("*.*"))


def test_a_refused_connection_is_refused_naming_the_file(tmp_path: Path) -> None:
    with pytest.raises(sm.MediaError, match=r"a\.mp4"):
        sm.fetch([media("a.mp4", b"film")], tmp_path / "media", base_url=NOWHERE)


def test_the_sizes_are_summed_before_the_first_body_is_asked_for(
    tmp_path: Path, release: Release
) -> None:
    entries = [media("a.mp4", b"film"), media("b.mp4", b"film two")]
    release.hold(entries[0], b"film")
    release.hold(entries[1], b"film two")
    with pytest.raises(sm.MediaError, match="1 GB"):
        sm.fetch(entries, tmp_path / "media", base_url=release.url, budget=11)
    assert {method for method, _ in release.requests} == {"HEAD"}
    assert len(release.requests) == 2


@pytest.mark.parametrize("method", ["HEAD", "GET"])
def test_a_download_that_stalls_times_out(
    tmp_path: Path, release: Release, monkeypatch: pytest.MonkeyPatch, method: str
) -> None:
    entry = media("a.mp4", b"film")
    release.hold(entry, b"film")
    release.stalled = method
    monkeypatch.setattr(sm, "TIMEOUT", 0.5)
    with pytest.raises(sm.MediaError, match=r"a\.mp4.*timed out"):
        sm.fetch([entry], tmp_path / "media", base_url=release.url)
    assert release.requests[-1][0] == method


# -- publish -----------------------------------------------------------------------------------


class Gh:
    """A stand-in for `gh`: a release with some assets, or none, and every call it got."""

    def __init__(self, assets: list[dict] | None, view: tuple[int, str, str] | None = None) -> None:
        self.assets = assets
        self.view = view
        self.calls: list[list[str]] = []
        self.uploaded: dict[str, bytes] = {}
        self.fail = ""

    def __call__(self, args: list[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(args)
        rc, out, err = 0, "", ""
        if args[:2] == ["release", "view"]:
            if self.view is not None:
                rc, out, err = self.view
            elif self.assets is None:
                rc, err = 1, "release not found\n"
            else:
                out = json.dumps(
                    {
                        "tagName": "site-media",
                        "isDraft": False,
                        "isPrerelease": True,
                        "assets": self.assets,
                    }
                )
        elif args[1] == self.fail:
            rc, err = 1, "HTTP 500"
        elif args[:2] == ["release", "upload"]:
            path = Path(args[3])
            self.uploaded[path.name] = path.read_bytes()
        return subprocess.CompletedProcess(args, rc, out, err)

    def verbs(self) -> list[str]:
        return [c[1] for c in self.calls]


@pytest.fixture
def film(tmp_path: Path) -> Path:
    path = tmp_path / "film.mp4"
    path.write_bytes(b"film")
    return path


ASSET = f"{sha(b'film')[:12]}-film.mp4"
LINE = f"{sha(b'film')}  film.mp4"


def test_an_absent_release_is_created_as_a_prerelease_that_is_never_latest(
    film: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gh = Gh(None)
    sm.publish([film], gh)
    assert gh.verbs() == ["view", "create", "upload"]
    create = gh.calls[1]
    assert create[2] == "site-media"
    assert "--prerelease" in create and "--latest=false" in create
    assert create[create.index("--title") + 1] and create[create.index("--notes") + 1]
    assert gh.uploaded == {ASSET: b"film"}
    assert capsys.readouterr().out.splitlines() == [LINE]


def test_a_file_named_by_a_relative_path_is_uploaded(
    film: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(film.parent)
    gh = Gh([])
    sm.publish([Path("film.mp4")], gh)
    assert gh.uploaded == {ASSET: b"film"}


def test_an_asset_already_there_is_skipped_and_nothing_is_ever_replaced(
    tmp_path: Path, film: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    poster = tmp_path / "film.jpg"
    poster.write_bytes(b"poster")
    gh = Gh([{"name": ASSET, "state": "uploaded"}, {"name": "film.jpg", "state": "uploaded"}])
    sm.publish([film, poster], gh)
    assert gh.verbs() == ["view", "upload"]
    assert list(gh.uploaded) == [f"{sha(b'poster')[:12]}-film.jpg"]
    assert not {"--clobber", "delete", "delete-asset", "edit"} & {a for c in gh.calls for a in c}
    # the lines name every file, the skipped one included
    assert capsys.readouterr().out.splitlines() == [LINE, f"{sha(b'poster')}  film.jpg"]


def test_an_asset_whose_upload_never_finished_is_refused(film: Path) -> None:
    with pytest.raises(sm.MediaError, match=ASSET):
        sm.publish([film], Gh([{"name": ASSET, "state": "starter"}]))


@pytest.mark.parametrize(
    "view",
    [
        (1, "", "HTTP 503: release not found in cache"),
        (4, "", "To get started with GitHub CLI, please run: gh auth login"),
        (0, "", ""),
        (0, "not json", ""),
        (0, "[]", ""),
        (0, '{"tagName": "v1.0.0", "assets": []}', ""),
        (0, '{"tagName": "site-media", "isDraft": false, "isPrerelease": true}', ""),
        # a release GitHub could serve as the latest one, and one nobody can download from
        (
            0,
            '{"tagName": "site-media", "isDraft": false, "isPrerelease": false, "assets": []}',
            "",
        ),
        (0, '{"tagName": "site-media", "isDraft": true, "isPrerelease": true, "assets": []}', ""),
    ],
)
def test_an_answer_that_is_not_the_release_is_never_read_as_absent(
    film: Path, view: tuple[int, str, str]
) -> None:
    gh = Gh(None, view=view)
    with pytest.raises(sm.MediaError):
        sm.publish([film], gh)
    assert gh.verbs() == ["view"]


@pytest.mark.parametrize("verb", ["create", "upload"])
def test_a_failed_call_is_refused_and_prints_no_line(
    film: Path, verb: str, capsys: pytest.CaptureFixture[str]
) -> None:
    gh = Gh(None)
    gh.fail = verb
    with pytest.raises(sm.MediaError, match="HTTP 500"):
        sm.publish([film], gh)
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("name", ["my film.mp4", ".film.mp4", "absent.mp4"])
def test_a_file_the_manifest_would_refuse_or_that_is_absent_makes_no_call(
    tmp_path: Path, name: str
) -> None:
    if not name.startswith("absent"):
        (tmp_path / name).write_bytes(b"film")
    gh = Gh(None)
    with pytest.raises(sm.MediaError, match=name):
        sm.publish([tmp_path / name], gh)
    assert gh.calls == []


def test_two_files_of_one_name_make_no_call(tmp_path: Path, film: Path) -> None:
    other = tmp_path / "other" / "film.mp4"
    other.parent.mkdir()
    other.write_bytes(b"other film")
    gh = Gh(None)
    with pytest.raises(sm.MediaError, match=r"film\.mp4"):
        sm.publish([film, other], gh)
    assert gh.calls == []


def test_the_command_line_exits_1_with_the_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert sm.main(["publish", str(tmp_path / "absent.mp4")]) == 1
    assert capsys.readouterr().err.startswith("site-media: ")


def test_the_command_line_publishes_and_exits_0(
    film: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    gh = Gh([])
    monkeypatch.setattr(sm, "_gh", gh)
    assert sm.main(["publish", str(film)]) == 0
    assert gh.verbs() == ["view", "upload"]
    assert capsys.readouterr().out.splitlines() == [LINE]
