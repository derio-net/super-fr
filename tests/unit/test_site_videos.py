"""The films' sources in scripts/site/videos/, held together without a render or the network
(spec explainer-video-pilot, R8)."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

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


# One cue setting: a line counted from the top or the bottom, a place in per cent, or an alignment.
SETTING = re.compile(r"line:-?\d{1,2}|(position|size):(100|[1-9]?\d)%|align:(start|center|end)")


def cues(film: Path) -> list[tuple[float, float, str, list[str]]]:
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
        start, rest = times.split(" --> ")
        end, _, place = rest.partition(" ")
        found.append((seconds(start), seconds(end), place, lines))
    return found


class Span(NamedTuple):
    start: float
    end: float


def shot_at(index, time: float) -> Span:
    """The one shot on screen at that time."""
    (span,) = [
        Span(shot.start, shot.start + shot.duration)
        for shot in index.shots
        if shot.start <= time < shot.start + shot.duration
    ]
    return span


def spans(index) -> list[Span]:
    """Where each line's cues belong: from its clip to its shot's end or the next line."""
    starts = [clip.start for clip in index.voice]
    return [
        Span(start, min(shot_at(index, start).end, later))
        for start, later in zip(starts, [*starts[1:], index.duration], strict=True)
    ]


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
    assert [clip.line for clip in index.voice] == lines == list(timings)
    for clip in index.voice:
        length = timings[clip.line]["duration"]
        assert clip.duration == pytest.approx(length)
        assert clip.start + length <= shot_at(index, clip.start).end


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
    for start, end, _, lines in shown:
        assert clock <= start < end
        clock = end
        assert 1 <= len(lines) <= 2
        assert all(len(line) <= 42 for line in lines), lines
    for line, span in zip(script["lines"], spans(index), strict=True):
        inside = [
            " ".join(text)
            for start, end, _, text in shown
            if span.start <= start and end <= span.end
        ]
        assert " ".join(inside) == line["text"]


@each_film
def test_a_line_s_caption_place_is_well_formed_and_reaches_each_of_its_cues(film: Path) -> None:
    index = mk.read_index(film)
    lines = json.loads((film / "script.json").read_text())["lines"]
    shown = cues(film)
    for line, span in zip(lines, spans(index), strict=True):
        place = line.get("caption", "")
        settings = place.split()
        assert all(SETTING.fullmatch(setting) for setting in settings), place
        names = [setting.partition(":")[0] for setting in settings]
        assert len(names) == len(set(names)), place
        assert {at for start, _, at, _ in shown if span.start <= start < span.end} == {place}


def _one_line_film(tmp_path: Path, line: dict[str, str]) -> Path:
    film = tmp_path / "f"
    film.mkdir()
    (film / "index.html").write_text(
        '<div data-composition-id="main" data-duration="4">'
        '<div data-composition-id="a" data-composition-src="compositions/a.html"'
        ' data-start="0" data-duration="4"></div>'
        '<audio src="assets/voice/a.wav" data-start="1" data-duration="2"></audio></div>'
    )
    (film / "script.json").write_text(json.dumps({"lines": [{"id": "a", **line}]}))
    (film / "voice.json").write_text(json.dumps({"a": {"duration": 2.0, "pauses": [[0.9, 1.25]]}}))
    return film


@pytest.mark.parametrize(
    "place", ["line:top", "line:3%", "size:120%", "line:0 line:9", "top:3", "size:0.5"]
)
def test_a_malformed_caption_place_is_refused(tmp_path: Path, place: str) -> None:
    film = _one_line_film(tmp_path, {"text": "One. Two.", "caption": place})
    with pytest.raises(SystemExit, match="caption"):
        mk.captions(film)


def test_a_line_that_is_read_differently_is_captioned_as_written(tmp_path: Path) -> None:
    line = {"text": "Run fr-goal. Go.", "say": "Run F R goal. Go.", "caption": "line:0 size:50%"}
    film = _one_line_film(tmp_path, line)
    assert mk.captions(film) == (
        "WEBVTT\n\n00:00:01.000 --> 00:00:02.250 line:0 size:50%\nRun fr-goal.\n\n"
        "00:00:02.250 --> 00:00:03.400 line:0 size:50%\nGo.\n"
    )


def _add_clip(film: Path, line: str, start: float) -> None:
    index = film / "index.html"
    clip = f'<audio src="assets/voice/{line}.wav" data-start="{start}" data-duration="0.5"></audio>'
    index.write_text(index.read_text() + clip)


def test_a_shot_may_have_two_lines_and_their_cues_do_not_overlap(tmp_path: Path) -> None:
    film = _one_line_film(tmp_path, {"text": "One. Two."})
    _add_clip(film, "b", 3.25)
    lines = [{"id": "a", "text": "One. Two."}, {"id": "b", "text": "Three."}]
    (film / "script.json").write_text(json.dumps({"lines": lines}))
    timings = json.loads((film / "voice.json").read_text())
    (film / "voice.json").write_text(json.dumps({**timings, "b": {"duration": 0.5, "pauses": []}}))
    assert mk.captions(film).endswith(
        "00:00:02.250 --> 00:00:03.250\nTwo.\n\n00:00:03.250 --> 00:00:04.000\nThree.\n"
    )


@pytest.mark.parametrize(("line", "start"), [("b", 3.0), ("a", 9.0)])
def test_a_clip_with_no_line_or_no_shot_is_named(tmp_path: Path, line: str, start: float) -> None:
    film = _one_line_film(tmp_path, {"text": "One. Two."})
    _add_clip(film, line, start)
    with pytest.raises(SystemExit, match=f"^{line}: "):
        mk.captions(film)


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
