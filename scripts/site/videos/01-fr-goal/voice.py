"""Speak script.json with Kokoro: one WAV per line in assets/voice/, durations in voice.json.

    python voice.py            # needs kokoro-onnx and soundfile, and the model files that
                               # `npx hyperframes tts` downloads on its first run

A line's `say` replaces its `text` for the voice only (a name the model reads wrongly); the
captions always use `text`.
"""

import json
from pathlib import Path

import soundfile as sf
from kokoro_onnx import Kokoro

HERE = Path(__file__).resolve().parent
CACHE = Path.home() / ".cache" / "hyperframes" / "tts"


def one(pattern: str) -> str:
    found = sorted(CACHE.rglob(pattern))
    if not found:
        raise SystemExit(f"no {pattern} below {CACHE}: run `npx hyperframes tts hello` once")
    return str(found[0])


def main() -> None:
    script = json.loads((HERE / "script.json").read_text())
    kokoro = Kokoro(one("*.onnx"), one("voices*.bin"))
    out = HERE / "assets" / "voice"
    out.mkdir(parents=True, exist_ok=True)
    durations = {}
    for line in script["lines"]:
        samples, rate = kokoro.create(
            line.get("say", line["text"]),
            voice=script["voice"],
            speed=script["speed"],
            lang=script["lang"],
        )
        sf.write(out / f"{line['id']}.wav", samples, rate)
        durations[line["id"]] = round(len(samples) / rate, 3)
    (HERE / "voice.json").write_text(json.dumps(durations, indent=2) + "\n")
    print(json.dumps(durations, indent=2), "total", round(sum(durations.values()), 2))


if __name__ == "__main__":
    main()
