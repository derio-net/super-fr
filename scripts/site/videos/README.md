# The site's films

Each directory here is one film for a page of the site. Git holds its sources only: the script, the
scenes, the storyboard and the timings. The MP4 and the poster are assets of the `site-media` release
(see "Video" in `docs/docs-currency.md`), and the captions are in `scripts/site/captions/`.

## Make a film

`make.py <step> <film>` does each step. Run it from the root of the repository, in this order:

```bash
uv run --no-project python scripts/site/videos/make.py assets 01-fr-goal --blog-craft /path/to/blog-craft
uv run --no-project --python 3.12 --with kokoro-onnx==0.6.1 --with onnxruntime==1.32.0 \
  --with numpy==2.5.5 --with soundfile==0.14.0 \
  python scripts/site/videos/make.py voice 01-fr-goal
uv run --no-project python scripts/site/videos/make.py captions 01-fr-goal
uv run --no-project python scripts/site/videos/make.py render 01-fr-goal
uv run --no-project python scripts/site/videos/make.py poster 01-fr-goal
```

| Step | What it does | Git holds the result |
|---|---|---|
| `assets` | copies the paintings and fonts the scenes name, and downloads the effects | no, `assets/` |
| `voice` | speaks `script.json`, one WAV a line, and writes each line's length and pauses to `voice.json` | `voice.json` only |
| `captions` | writes `scripts/site/captions/<film>.vtt` from `script.json`, `voice.json` and the clip times in `index.html` | yes |
| `render` | renders 1920x1080 at 30 frames a second, H.264 and AAC, below 40 MB | no, `renders/` |
| `poster` | saves the frame at `script.json`'s `poster` second as a JPEG | no, `renders/` |

You need `uv`, Node 22 or later with `npx`, Google Chrome, and `ffmpeg` with `ffprobe` on the `PATH`.
With these versions of Python and the packages, the `voice` step makes the film's WAV files again, byte
for byte. Other versions give slightly different files and timings.

## Where the inputs come from

- **Paintings:** `scripts/site/illustrations/<name>@2x.webp`. The scenes cut planes out of them with
  paths that are in the scene files. No painting is edited.
- **Fonts:** Fraunces and Newsreader (SIL Open Font License), from a checkout of
  `derio-net/blog-craft` at the commit in `.github/blog-craft.ref`. `docs/docs-currency.md` says how
  to get one. IBM Plex Mono comes with HyperFrames.
- **Voice:** Kokoro, on your own machine. `script.json` names the voice and the speed. The model files
  are the ones that `npx hyperframes tts hello` downloads the first time, to `~/.cache/hyperframes/tts`.
- **HyperFrames and GSAP:** `package.json` pins the HyperFrames version, `index.html` the GSAP version.
- **Effects:** the recordings below. `make.py` has the same URLs and hashes, and refuses a file with
  another hash. CC0 and the Pixabay Content License both allow use in a published film without credit.

| Name | Recording | Licence |
|---|---|---|
| `car` | "car_leaving.wav" by rattatatiana, Freesound 511677 | CC0 |
| `click` | click, HyperFrames' library, from Pixabay | Pixabay Content License |
| `clunk` | "rotary_swich_relay.wav" by xdrav, Freesound 112844 | CC0 |
| `factory` | "room tone medium basement industrial" by kyles, Freesound 451064 | CC0 |
| `hum` | "electric hum less buzz.wav" by soundofsong, Freesound 641336 | CC0 |
| `key` | key press, HyperFrames' library, from Pixabay | Pixabay Content License |
| `lamp` | "Light Switch Off" by vmgraw, Freesound 235612 | CC0 |
| `page` | "Page Turn" by qubodup, Freesound 442857 | CC0 |
| `pen` | "Underlining Stroke on Paper" by zembacraftworks, Freesound 428338 | CC0 |
| `relay` | "A relay switch being activated." by bassmosphere, Freesound 384698 | CC0 |
| `room` | "Room Tone Office Industrial Ambience 01" by mzui, Freesound 203297 | CC0 |
| `stamp` | "es-stamp.wav" by eddies2000, Freesound 448474 | CC0 |
| `thud` | bass impact, HyperFrames' library, from Pixabay | Pixabay Content License |
| `typing` | typing, HyperFrames' library, from Pixabay | Pixabay Content License |
| `weld` | "Welding_Electric Sparks.wav" by weaveofkev, Freesound 396240 | CC0 |

```text
car
  b82a9fb976680bbc773348cd4dca2b471d676def7cbe08e10bdc7a8c1338c6b7
  https://cdn.freesound.org/previews/511/511677_6753194-hq.mp3
click
  075e17bdac5c13662a1c9530050e0046f81d4138e00eb3bf30427a7b4404103d
  https://raw.githubusercontent.com/heygen-com/hyperframes/892602e4f8257c95a00a553315ca3e09bec647e4/skills/media-use/audio/assets/sfx/click.mp3
clunk
  4be885e55cec40c82351fd17eb3999ad785215b5d5eb4a71f38b65bc0819799d
  https://cdn.freesound.org/previews/112/112844_1965075-hq.mp3
factory
  b2721723ff4c4292e23cf142aa84167ab939aa8c15e2ad1d2016bfa7a39bcc5c
  https://cdn.freesound.org/previews/451/451064_612689-hq.mp3
hum
  54a9e721089600b97281adc0c7250573bcba28abd3398ef82d1cb3a47abcd42b
  https://cdn.freesound.org/previews/641/641336_9782868-hq.mp3
key
  bcc892df0898bf466162f14233c3e92a8c1ea351f6affd8a3a7e56c9a760bb72
  https://raw.githubusercontent.com/heygen-com/hyperframes/892602e4f8257c95a00a553315ca3e09bec647e4/skills/media-use/audio/assets/sfx/key-press.mp3
lamp
  8a0a51eb7461493dd0af8ac049d4c1e99f55b02e036026b6e457502140a319d5
  https://cdn.freesound.org/previews/235/235612_4028838-hq.mp3
page
  dfa167cc8f4b70a04ca7bf1c7b835d28459f80a867f3516d4f6c49eeb3fa1535
  https://cdn.freesound.org/previews/442/442857_71257-hq.mp3
pen
  225199861fda3b6404fc7f5c943f48badb796e5834ff7a6492e1e2b641b27896
  https://cdn.freesound.org/previews/428/428338_8617763-hq.mp3
room
  dc6b5bdff4c49c0c0c20fa54fa8b5ede4e658a17c19c1e673b930c909c70d928
  https://cdn.freesound.org/previews/203/203297_658546-hq.mp3
relay
  b9149d8ca70d77b4a1ee23fb04adb685563491a83a34127ee0b5e5be91f2b931
  https://cdn.freesound.org/previews/384/384698_1067129-hq.mp3
stamp
  5fadc9962b8fbc81f63551baffa5734ecaefb2f97780c761daba524faae35ae2
  https://cdn.freesound.org/previews/448/448474_9090982-hq.mp3
thud
  634d5eda5eb7b501aca98393a64f3815eccf24157cd1d95df55aaec1b5000bd7
  https://raw.githubusercontent.com/heygen-com/hyperframes/892602e4f8257c95a00a553315ca3e09bec647e4/skills/media-use/audio/assets/sfx/impact-bass-1.mp3
typing
  944160652faeb7b32acc9341ede4d735a5c9a4ce3fe8509ef7eab91efb430487
  https://raw.githubusercontent.com/heygen-com/hyperframes/892602e4f8257c95a00a553315ca3e09bec647e4/skills/media-use/audio/assets/sfx/typing.mp3
weld
  ffd8e3cc4eebf2ea6676ac694755f697899f6386eb3ef74dcef2bd4dc947dd3e
  https://cdn.freesound.org/previews/396/396240_453602-hq.mp3
```

## Where a caption stands

The browser puts a caption at the bottom of the frame, where it can cover words in the picture, and
the control bar can cover the caption. So a line in `script.json` may have a `caption`: the WebVTT cue
settings for its cues, which the `captions` step writes to the VTT. A line without one has the browser's
usual place.

```json
{ "id": "s09-record", "caption": "line:0 position:29% size:54%", "text": "..." }
```

- `line:0` is the first line at the top. A negative number counts from the bottom. On a phone the
  control bar covers the lower third of the picture, so all captions of this film are at the top. Give a
  count, not a per cent: with `line:3%`, Chrome ignored `position` on the built page.
- `position` and `size` are per cents of the width, and `align` is `start`, `center` or `end`.

Look at each shot in a browser, on a wide window and at 390 px, with the captions on and the control bar
visible.

## Look at a film while you work

In the film's directory, after `assets` and `voice`:

```bash
npx --yes hyperframes@0.10.72 preview                       # play it in the browser
npx --yes hyperframes@0.10.72 snapshot --at 56.3,57.6       # stills of these moments
npx --yes hyperframes@0.10.72 check                         # lint, layout and contrast
```

## How a film is built

`index.html` is the one clock. It places each shot and each voice clip, and the effects. A shot is one
file in `compositions/`, with its own times from 0. `film.js` holds what the shots share: the camera,
a lamp that flickers on, the welds, and a sheet that moves between four corners. Everything in a frame
is a function of the time on the timeline, so each render is the same.

A painting is 1086 by 1448 pixels, and a scene places its layers in those pixels. Four methods do
most of the work:

- **Switch a light:** an SVG filter finds the green pixels of a painting and gives them another colour.
  So one painting has a lamp that is off, red, brass or green (shots 1, 3, 7, 8, 10 and 11).
- **Move an object:** a path cuts it out of the painting. A car scales about the vanishing point of its
  road or conveyor (shots 8 and 12), and a robot's arm turns at the elbow (shot 7).
- **Fill what it uncovers** with the painting itself, or with little enough light that nobody looks there.
  A road is a thin strip of its edge, copied towards the vanishing point (shot 12). Where the gate's car
  was, the beam goes off (shot 8). A short move uncovers a sliver, and the painting moved along by the
  same amount fills it (shot 5).
- **Hide the parts nobody painted.** A car that stands behind a post has no rear, so it never comes out.

Stop the rendered film at full size where a plane moves, and look at the edge and at the place it left.

An effect has to start at least 0.1 s before its hit. `data-media-start` close to the hit loses it.

## Start the next film

1. Write `script.json` first, from claims that the page makes. Read it aloud against a clock.
2. Copy `01-fr-goal/` without `assets/` and `renders/`. Change the names in `package.json` and
   `meta.json`.
3. Plan the shots in `STORYBOARD.md`, with one still for each. Get the script and the stills approved
   before you animate.
4. Run `assets` and `voice`. Each line has an `id`, which is the name of its WAV file. A shot may have
   more than one line. Put each clip inside its shot in `index.html`, then time each beat to the
   word that says it. `voice.json` gives the pauses.
5. Run `captions`, `render` and `poster`, and look at the result on a phone too. `REVIEW.md` in
   `01-fr-goal/` shows what to check.
6. Publish the two files and add the player to the page: "Video" in `docs/docs-currency.md`.

`tests/unit/test_site_videos.py` checks every film here without a render: that the assets step provides
each file a scene names, that the shots leave no gap, that each voice clip and caption is inside its
shot, and that the committed captions are the ones `captions` makes.
