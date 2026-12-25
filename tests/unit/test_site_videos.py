"""The films' sources in scripts/site/videos/, held together without a render or the network
(spec explainer-video-pilot, R8)."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
VIDEOS = REPO / "scripts" / "site" / "videos"
_spec = importlib.util.spec_from_file_location("site_videos_make", VIDEOS / "make.py")
assert _spec is not None and _spec.loader is not None
mk = importlib.util.module_from_spec(_spec)
sys.modules.setdefault("site_videos_make", mk)
_spec.loader.exec_module(mk)

FILMS = sorted(path.parent for path in VIDEOS.glob("*/index.html"))
each_film = pytest.mark.parametrize("film", FILMS, ids=lambda film: film.name)


def cues(film: Path) -> list[tuple[float, float, list[str]]]:
    """The committed captions, read on their own terms and not by make.py."""
    text = (REPO / "scripts" / "site" / "captions" / f"{film.name}.vtt").read_text()
    header, *blocks = text.strip().split("\n\n")
    assert header == "WEBVTT"

    def seconds(stamp: str) -> float:
        hours, minutes, rest = stamp.split(":")
        return int(hours) * 3600 + int(minutes) * 60 + float(rest)

    found = []
    for block in blocks:
        times, *lines = block.splitlines()
        start, end = times.split(" --> ")
        found.append((seconds(start), seconds(end), lines))
    return found


def test_there_is_a_film() -> None:
    assert [film.name for film in FILMS][:1] == ["01-fr-goal"]


@each_film
def test_every_asset_a_scene_names_is_one_the_assets_and_voice_steps_provide(film: Path) -> None:
    pages = [film / "index.html", *sorted((film / "compositions").glob("*.html"))]
    named = {
        path
        for page in pages
        for path in re.findall(r"assets/[A-Za-z0-9_./@-]+", page.read_text(encoding="utf-8"))
    }
    lines = {line["id"] for line in json.loads((film / "script.json").read_text())["lines"]}
    assert named
    for path in named:
        _, kind, name = path.split("/")
        stem, _, suffix = name.rpartition(".")
        if kind == "art":
            assert (REPO / "scripts/site/illustrations" / f"{stem}@2x.webp").is_file(), path
        elif kind == "sfx":
            assert suffix == "mp3" and stem in mk.SOUNDS, path
        elif kind == "fonts":
            assert name in mk.FONTS, path
        else:
            assert kind == "voice" and suffix == "wav" and stem in lines, path
    # and the assets step copies all of them
    assert {path for path, _ in mk.wanted(film)} == {p for p in named if "/voice/" not in p}


@each_film
def test_the_shots_mount_their_own_scenes_and_tile_the_film(film: Path) -> None:
    index = mk.read_index(film)
    clock = 0.0
    for shot in index.shots:
        assert shot.src == f"compositions/{shot.id}.html"
        scene = (film / shot.src).read_text(encoding="utf-8")
        assert f'data-composition-id="{shot.id}"' in scene
        assert f'window.__timelines["{shot.id}"]' in scene
        assert shot.start == pytest.approx(clock)
        clock = shot.start + shot.duration
    assert clock == pytest.approx(index.duration)


@each_film
def test_every_line_is_spoken_once_inside_its_own_shot(film: Path) -> None:
    index = mk.read_index(film)
    lines = [line["id"] for line in json.loads((film / "script.json").read_text())["lines"]]
    timings = json.loads((film / "voice.json").read_text())
    shots = {shot.id: shot for shot in index.shots}
    assert [clip.line for clip in index.voice] == lines == list(timings)
    for clip in index.voice:
        length, shot = timings[clip.line]["duration"], shots[clip.line]
        assert clip.duration == pytest.approx(length)
        assert shot.start <= clip.start
        assert clip.start + length <= shot.start + shot.duration


@each_film
def test_the_committed_captions_are_what_the_step_makes(film: Path) -> None:
    committed = REPO / "scripts" / "site" / "captions" / f"{film.name}.vtt"
    assert committed.read_text(encoding="utf-8") == mk.captions(film)


@each_film
def test_captions_say_the_script_inside_its_shots_and_fit(film: Path) -> None:
    index = mk.read_index(film)
    script = json.loads((film / "script.json").read_text())
    shown = cues(film)
    clock = 0.0
    for start, end, lines in shown:
        assert clock <= start < end
        clock = end
        assert 1 <= len(lines) <= 2
        assert all(len(line) <= 42 for line in lines), lines
    for line, shot in zip(script["lines"], index.shots, strict=True):
        inside = [
            " ".join(text)
            for start, end, text in shown
            if shot.start <= start and end <= shot.start + shot.duration
        ]
        assert " ".join(inside) == line["text"]


def test_a_line_that_is_read_differently_is_captioned_as_written(tmp_path: Path) -> None:
    film = tmp_path / "f"
    film.mkdir()
    (film / "index.html").write_text(
        '<div data-composition-id="main" data-duration="4">'
        '<div data-composition-id="a" data-composition-src="compositions/a.html"'
        ' data-start="0" data-duration="4"></div>'
        '<audio src="assets/voice/a.wav" data-start="1" data-duration="2"></audio></div>'
    )
    line = {"id": "a", "text": "Run fr-goal. Go.", "say": "Run F R goal. Go."}
    (film / "script.json").write_text(json.dumps({"lines": [line]}))
    (film / "voice.json").write_text(json.dumps({"a": {"duration": 2.0, "pauses": [[0.9, 1.25]]}}))
    assert mk.captions(film) == (
        "WEBVTT\n\n00:00:01.000 --> 00:00:02.250\nRun fr-goal.\n\n"
        "00:00:02.250 --> 00:00:03.400\nGo.\n"
    )


def test_an_effect_with_the_wrong_hash_is_refused(tmp_path: Path) -> None:
    recording = tmp_path / "s.mp3"
    recording.write_bytes(b"not the recording")
    target = tmp_path / "out" / "s.mp3"
    sound = mk.Sound(recording.as_uri(), "0" * 64)
    with pytest.raises(SystemExit, match="s.mp3"):
        mk.fetch_sound(sound, target)
    assert not target.exists()


def test_the_readme_names_every_effect_by_source_and_hash() -> None:
    readme = (VIDEOS / "README.md").read_text(encoding="utf-8")
    for name, sound in mk.SOUNDS.items():
        assert sound.url in readme, name
        assert sound.sha256 in readme, name


def test_no_film_file_in_git_is_a_binary() -> None:
    tracked = subprocess.run(
        ["git", "ls-files", "scripts/site/videos", "scripts/site/captions"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert not [
        p
        for p in tracked
        if Path(p).suffix not in {".html", ".js", ".json", ".md", ".py", ".vtt", ""}
    ]
