"""Make a film for the site: scripts/site/videos/<film>/ to an MP4, a poster and captions.

    uv run --no-project python scripts/site/videos/make.py assets 01-fr-goal --blog-craft <checkout>
    uv run --no-project --python 3.12 --with kokoro-onnx==0.6.1 --with onnxruntime==1.32.0 \\
      --with numpy==2.5.5 --with soundfile==0.14.0 \\
      python scripts/site/videos/make.py voice 01-fr-goal
    uv run --no-project python scripts/site/videos/make.py captions 01-fr-goal
    uv run --no-project python scripts/site/videos/make.py render 01-fr-goal
    uv run --no-project python scripts/site/videos/make.py poster 01-fr-goal

README.md beside this file gives the sequence, the inputs and where they come from. The standard
library is enough for every step but `voice`. Runs on Python 3.9 and later.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import textwrap
import urllib.request
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, NamedTuple

VIDEOS = Path(__file__).resolve().parent
SITE = VIDEOS.parent
MODELS = Path.home() / ".cache" / "hyperframes" / "tts"
FONT_DIR = "templates/content-type-explainers/shared/fonts/broadsheet"
FONTS = {
    "fraunces-latin-italic-e10563a8.woff2",
    "fraunces-latin-roman-6a837066.woff2",
    "newsreader-latin-italic-4ec822e4.woff2",
    "newsreader-latin-roman-0aa0ffe3.woff2",
}
MAX_BYTES = 40_000_000
CRF = "20"  # H.264 quality: a higher number gives a smaller file
LINE = 42  # characters in a caption line; a cue has at most two lines
# A WebVTT cue setting that script.json's `caption` may hold. A line is a count from the top or,
# when negative, from the bottom. It may not be a per cent: in Chrome a cue with such a line ignored
# its `position` on the built page.
CUE_SETTING = re.compile(
    r"(line):-?[0-9]{1,2}|(position|size):(?:100|[1-9]?[0-9])%|(align):(?:start|center|end)"
)


class Sound(NamedTuple):
    url: str
    sha256: str


_FREESOUND = "https://cdn.freesound.org/previews/"
_BUNDLED = (
    "https://raw.githubusercontent.com/heygen-com/hyperframes/"
    "892602e4f8257c95a00a553315ca3e09bec647e4/skills/media-use/audio/assets/sfx/"
)
# assets/sfx/<name>.mp3. README.md gives each one's title, author and licence.
SOUNDS = {
    "car": Sound(
        _FREESOUND + "511/511677_6753194-hq.mp3",
        "b82a9fb976680bbc773348cd4dca2b471d676def7cbe08e10bdc7a8c1338c6b7",
    ),
    "click": Sound(
        _BUNDLED + "click.mp3",
        "075e17bdac5c13662a1c9530050e0046f81d4138e00eb3bf30427a7b4404103d",
    ),
    "clunk": Sound(
        _FREESOUND + "112/112844_1965075-hq.mp3",
        "4be885e55cec40c82351fd17eb3999ad785215b5d5eb4a71f38b65bc0819799d",
    ),
    "factory": Sound(
        _FREESOUND + "451/451064_612689-hq.mp3",
        "b2721723ff4c4292e23cf142aa84167ab939aa8c15e2ad1d2016bfa7a39bcc5c",
    ),
    "hum": Sound(
        _FREESOUND + "641/641336_9782868-hq.mp3",
        "54a9e721089600b97281adc0c7250573bcba28abd3398ef82d1cb3a47abcd42b",
    ),
    "key": Sound(
        _BUNDLED + "key-press.mp3",
        "bcc892df0898bf466162f14233c3e92a8c1ea351f6affd8a3a7e56c9a760bb72",
    ),
    "lamp": Sound(
        _FREESOUND + "235/235612_4028838-hq.mp3",
        "8a0a51eb7461493dd0af8ac049d4c1e99f55b02e036026b6e457502140a319d5",
    ),
    "page": Sound(
        _FREESOUND + "442/442857_71257-hq.mp3",
        "dfa167cc8f4b70a04ca7bf1c7b835d28459f80a867f3516d4f6c49eeb3fa1535",
    ),
    "pen": Sound(
        _FREESOUND + "428/428338_8617763-hq.mp3",
        "225199861fda3b6404fc7f5c943f48badb796e5834ff7a6492e1e2b641b27896",
    ),
    "room": Sound(
        _FREESOUND + "203/203297_658546-hq.mp3",
        "dc6b5bdff4c49c0c0c20fa54fa8b5ede4e658a17c19c1e673b930c909c70d928",
    ),
    "relay": Sound(
        _FREESOUND + "384/384698_1067129-hq.mp3",
        "b9149d8ca70d77b4a1ee23fb04adb685563491a83a34127ee0b5e5be91f2b931",
    ),
    "stamp": Sound(
        _FREESOUND + "448/448474_9090982-hq.mp3",
        "5fadc9962b8fbc81f63551baffa5734ecaefb2f97780c761daba524faae35ae2",
    ),
    "thud": Sound(
        _BUNDLED + "impact-bass-1.mp3",
        "634d5eda5eb7b501aca98393a64f3815eccf24157cd1d95df55aaec1b5000bd7",
    ),
    "typing": Sound(
        _BUNDLED + "typing.mp3",
        "944160652faeb7b32acc9341ede4d735a5c9a4ce3fe8509ef7eab91efb430487",
    ),
    "weld": Sound(
        _FREESOUND + "396/396240_453602-hq.mp3",
        "ffd8e3cc4eebf2ea6676ac694755f697899f6386eb3ef74dcef2bd4dc947dd3e",
    ),
}


# --- the film's one clock, index.html -----------------------------------------------------------


class Shot(NamedTuple):
    id: str
    src: str
    start: float
    duration: float


class Clip(NamedTuple):
    line: str
    start: float
    duration: float


class Index(NamedTuple):
    duration: float
    shots: list[Shot]
    voice: list[Clip]


class _IndexParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.duration = 0.0
        self.shots: list[Shot] = []
        self.voice: list[Clip] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {name: value or "" for name, value in attrs}
        spoken = re.fullmatch(r"assets/voice/(.+)\.wav", a.get("src", ""))
        if a.get("data-composition-id") == "main":
            self.duration = float(a["data-duration"])
        elif "data-composition-src" in a:
            span = float(a["data-start"]), float(a["data-duration"])
            self.shots.append(Shot(a["data-composition-id"], a["data-composition-src"], *span))
        elif tag == "audio" and spoken:
            self.voice.append(Clip(spoken[1], float(a["data-start"]), float(a["data-duration"])))


def read_index(film: Path) -> Index:
    parser = _IndexParser()
    parser.feed((film / "index.html").read_text(encoding="utf-8"))
    return Index(parser.duration, parser.shots, parser.voice)


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sentences(text: str) -> list[str]:
    return re.split(r"(?<=[.?!])\s+", text.strip())


# --- assets -------------------------------------------------------------------------------------


def wanted(film: Path) -> list[tuple[str, str]]:
    """The copied files the film names, as (assets/<kind>/<name>, kind); the voice is made."""
    pages = [film / "index.html", *(film / "compositions").glob("*.html")]
    text = "".join(page.read_text(encoding="utf-8") for page in pages)
    return sorted(set(re.findall(r"(assets/(art|fonts|sfx)/[A-Za-z0-9_.-]+)", text)))


def fetch_sound(sound: Sound, target: Path) -> None:
    if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == sound.sha256:
        return
    request = urllib.request.Request(sound.url, headers={"User-Agent": "super-fr-site"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read()
    found = hashlib.sha256(data).hexdigest()
    if found != sound.sha256:
        raise SystemExit(f"{target.name}: {sound.url} has sha256 {found}, not {sound.sha256}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def assets(film: Path, blog_craft: Path | None) -> None:
    for path, kind in wanted(film):
        target = film / path
        if kind == "sfx":
            if target.stem not in SOUNDS:
                raise SystemExit(f"{path}: make.py's SOUNDS has no recording of that name")
            fetch_sound(SOUNDS[target.stem], target)
            continue
        if kind == "art":
            source = SITE / "illustrations" / f"{target.stem}@2x.webp"
        elif blog_craft is None:
            raise SystemExit("the fonts come from blog-craft: add --blog-craft <checkout>")
        else:
            source = blog_craft / FONT_DIR / target.name
        if not source.is_file():
            raise SystemExit(f"{path}: no file at {source}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


# --- voice --------------------------------------------------------------------------------------


def pauses(samples: Any, rate: int, count: int) -> list[list[float]]:
    """The `count` longest quiet gaps in a spoken line, in order: those between its sentences."""
    step = rate // 100
    levels = [float(abs(samples[i : i + step]).max()) for i in range(0, len(samples), step)]
    floor = max(levels) * 0.02
    loud = [i for i, level in enumerate(levels) if level > floor]
    gaps = [(b - a, a + 1, b) for a, b in zip(loud, loud[1:]) if b - a > 1]
    longest = sorted(sorted(gaps, reverse=True)[:count], key=lambda gap: gap[1])
    if len(longest) < count:
        raise SystemExit(f"heard {len(longest)} pauses, and the line has {count + 1} sentences")
    return [[start / 100, end / 100] for _, start, end in longest]


def voice(film: Path) -> None:
    import soundfile  # noqa: PLC0415 -- only this step needs them
    from kokoro_onnx import Kokoro  # noqa: PLC0415

    def model(pattern: str) -> str:
        found = sorted(MODELS.rglob(pattern))
        if not found:
            raise SystemExit(f"no {pattern} below {MODELS}: run `npx hyperframes tts hello` once")
        return str(found[0])

    script = _json(film / "script.json")
    kokoro = Kokoro(model("*.onnx"), model("voices*.bin"))
    out = film / "assets" / "voice"
    out.mkdir(parents=True, exist_ok=True)
    timings = {}
    for line in script["lines"]:
        samples, rate = kokoro.create(
            line.get("say", line["text"]),
            voice=script["voice"],
            speed=script["speed"],
            lang=script["lang"],
        )
        soundfile.write(out / f"{line['id']}.wav", samples, rate)
        timings[line["id"]] = {
            "duration": round(len(samples) / rate, 3),
            "pauses": pauses(samples, rate, len(sentences(line["text"])) - 1),
        }
    rows = ",\n".join(f"  {json.dumps(key)}: {json.dumps(value)}" for key, value in timings.items())
    (film / "voice.json").write_text("{\n" + rows + "\n}\n", encoding="utf-8")


# --- captions -----------------------------------------------------------------------------------


def _cue_texts(sentence: str) -> Iterator[str]:
    """The sentence in pieces of at most two lines, broken after a comma when it is too long."""
    piece = ""
    for clause in re.split(r"(?<=[,;:])\s+", sentence):
        longer = f"{piece} {clause}".strip()
        if piece and len(textwrap.wrap(longer, LINE)) > 2:
            yield piece
            piece = clause
        else:
            piece = longer
    yield piece


def _stamp(seconds: float) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


def _cue_place(line: dict[str, str]) -> str:
    """Where the line's cues stand, as the end of a cue's time line: nothing for the usual place."""
    settings = line.get("caption", "").split()
    found = [CUE_SETTING.fullmatch(setting) for setting in settings]
    names = [match[match.lastindex or 0] for match in found if match]
    if len(names) != len(settings) or len(set(names)) != len(names):
        raise SystemExit(f"script.json, {line['id']}: caption {line['caption']!r} is no cue place")
    return "".join(f" {setting}" for setting in settings)


def captions(film: Path) -> str:
    """The VTT: script.json's text, timed by the voice clips in index.html and their pauses."""
    index = read_index(film)
    script = {line["id"]: line for line in _json(film / "script.json")["lines"]}
    timings = _json(film / "voice.json")
    blocks = ["WEBVTT"]
    for number, clip in enumerate(index.voice):
        if clip.line not in script or clip.line not in timings:
            raise SystemExit(f"{clip.line}: a line needs that id in script.json and in voice.json")
        timing, line = timings[clip.line], script[clip.line]
        # The line's last cue ends with its shot, or where the shot's next line starts.
        ends = [s.start + s.duration for s in index.shots if 0 <= clip.start - s.start < s.duration]
        if not ends:
            raise SystemExit(f"{clip.line}: no shot is on screen at {clip.start} s")
        ends += [later.start for later in index.voice[number + 1 :]]
        place = _cue_place(line)
        # A cue stays up through the pause after it, and the last one a little past the voice.
        starts = [0.0, *(end for _, end in timing["pauses"])]
        last = min(timing["duration"] + 0.4, min(ends) - clip.start)
        for sentence, start, end in zip(sentences(line["text"]), starts, [*starts[1:], last]):
            pieces = list(_cue_texts(sentence))
            at, each = clip.start + start, (end - start) / sum(map(len, pieces))
            for piece in pieces:
                until = at + each * len(piece)
                lines = "\n".join(textwrap.wrap(piece, LINE))
                blocks.append(f"{_stamp(at)} --> {_stamp(until)}{place}\n{lines}")
                at = until
    return "\n\n".join(blocks) + "\n"


# --- render and poster --------------------------------------------------------------------------


def _output(film: Path, suffix: str) -> Path:
    path = film / "renders" / f"{film.name}{suffix}"
    path.parent.mkdir(exist_ok=True)
    return path


def render(film: Path) -> None:
    """The film, by the HyperFrames version package.json pins, ready to play while it loads."""
    pinned = re.search(r"hyperframes@[\d.]+", _json(film / "package.json")["scripts"]["render"])
    if pinned is None:
        raise SystemExit("package.json pins no hyperframes version")
    raw, final = _output(film, ".raw.mp4"), _output(film, ".mp4")
    command = [
        "npx",
        "--yes",
        pinned[0],
        "render",
        "--fps",
        "30",
        "--crf",
        CRF,
        "--no-best-effort",
    ]
    subprocess.run([*command, "--output", str(raw.relative_to(film))], cwd=film, check=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-c", "copy", "-map_metadata", "-1"]
        + ["-movflags", "+faststart", str(final)],
        check=True,
    )
    raw.unlink()
    if final.stat().st_size > MAX_BYTES:
        raise SystemExit(
            f"{final} has {final.stat().st_size:,} bytes, over {MAX_BYTES:,}: raise CRF in make.py"
        )
    print(final)


def poster(film: Path) -> None:
    """The frame at script.json's `poster` second."""
    at, final = _json(film / "script.json")["poster"], _output(film, ".jpg")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-ss", str(at), "-i", str(_output(film, ".mp4"))]
        + ["-frames:v", "1", "-q:v", "3", str(final)],
        check=True,
    )
    print(final)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="make.py", description="Make a film for the site.")
    parser.add_argument("step", choices=["assets", "voice", "captions", "render", "poster"])
    parser.add_argument("film", help="a directory of scripts/site/videos/, such as 01-fr-goal")
    parser.add_argument(
        "--blog-craft", type=Path, help="assets: a checkout at .github/blog-craft.ref"
    )
    args = parser.parse_args(argv)
    film = VIDEOS / args.film
    if not (film / "index.html").is_file():
        parser.error(f"no film at {film}")
    if args.step == "assets":
        assets(film, args.blog_craft)
    elif args.step == "captions":
        target = SITE / "captions" / f"{film.name}.vtt"
        target.parent.mkdir(exist_ok=True)
        target.write_text(captions(film), encoding="utf-8")
    else:
        {"voice": voice, "render": render, "poster": poster}[args.step](film)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
