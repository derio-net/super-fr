---
fr_schema: 4
---
# Explainer videos on the site: the 01-fr-goal pilot

The explainer pages get videos. This feature proves the whole path on one page,
`docs/explainers/01-fr-goal.md`: the film is made from reviewable text, its binary files live
in a GitHub release, the Pages deploy copies them into the site, and the page plays them.
Later videos reuse the path and only add a film.

Limits that shape the design (GitHub documentation, read 2026-12-25): a published Pages site
may be no larger than 1 GB, a deployment times out after 10 minutes, bandwidth has a soft
limit of 100 GB a month, git blocks a file over 100 MiB, and Git LFS cannot be used with
Pages. Release assets have no total size or bandwidth limit, but a release download is served
as `application/octet-stream` with `content-disposition: attachment`, so a page must not point
a `<video>` at one.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | The 01-fr-goal page shows a video player above its first section, with a poster, native controls and switchable English captions. Nothing plays by itself, and the video file is not fetched before the reader presses play. |
| R2 | No video or poster binary is committed to git. Git holds the film's sources (script, scenes, captions) and a manifest that names each binary with its SHA-256. |
| R3 | The binaries are assets of one GitHub release whose tag does not start with `v` and which GitHub never serves as the latest release, so it is not mistaken for a product release. An asset's name carries its hash and assets are only ever added, never replaced or deleted, so a new cut is a new asset and an older commit still builds with the film it names. |
| R4 | The site build (`scripts/build-site.py`, the one command that CI, the deploy and a local preview all run) copies the manifest's files into the site's `media/` directory and checks each hash. A missing asset, a wrong hash, a malformed manifest line, or a page that names a media file the manifest and captions do not hold (in `src`, `poster` or a Markdown link) fails the build before anything is deployed. |
| R5 | The build refuses a manifest whose files total more than 700 MB, naming the total and the 1 GB Pages limit. |
| R6 | A page names media by a relative site route (`./media/<name>`), so a local or preview build plays its own copy and never the published one. |
| R7 | The film is about 65 seconds, 1920x1080, narrated in English, and tells "While you were away": the reader hands over one goal, answers one question round, leaves, and returns to a draft pull request that is theirs to merge. Every claim in it is one the page makes. |
| R8 | The film can be made again from the repository with free, local tools: a documented command sequence, which names every input and where it comes from, turns the sources into the MP4, the poster and the captions. |

## Design

**Where things live.** The film's project is `scripts/site/videos/01-fr-goal/` (HyperFrames
HTML, `script.json`, `voice.json`, storyboard). `index.html` is the one clock: it places every
shot and every voice clip on the film's timeline. The manifest is `scripts/site/media.sha256`, in
`sha256sum` format: one `<sha256>  <name>` line per file. Captions are text, so they are
committed, as `scripts/site/captions/<name>.vtt`.

**Release.** Tag `site-media`. `site_media.py publish <file>...` creates the release when it is
absent, as a prerelease with `--latest=false`. The flag alone would not be enough: fr's cloud
doctor and triage driver read `releases/latest` without looking for a `v` tag, and GitHub never
serves a prerelease there. The other release tooling, the installers and the `protect release tags`
ruleset look at `v*` tags only. An asset is named `<first 12 hex of its sha256>-<name>`.
`publish` uploads what is absent, skips an asset that is already there, never overwrites or
deletes one, and prints the manifest lines to commit. The film's author runs it on their own
machine, never CI: in this feature the run does it, once the film is rendered and before the
page and the manifest that name it are pushed.

**Building.** `scripts/site_media.py` (standard library only) reads the manifest, refuses it over
the size budget, and puts each file into a directory: downloaded over HTTPS from the release, or
taken from a local directory. It takes the sizes for the budget from the
responses' `Content-Length`, or from the files on disk. It checks every hash, and keeps a file that is already there with
the right hash, so a repeated preview downloads nothing. `scripts/build-site.py` calls it for
`<out>/media` before it writes any page, and copies the captions beside the files.
`--media-from <dir>` takes the files from disk, for a preview before an upload. It treats
`./media/` as a site route, as it does `./acceptance/`, and checks each media name a page gives.
So `ci.yml`'s `site-build` job and `pages.yml` keep their commands, and a pull request that names
an asset nobody uploaded is red before it merges. `scripts/site_media.py` joins the `paths:`
filter of `pages.yml`, so a fix to it deploys.

**The page.** One `<figure class="explainer-video">` holding
`<video controls preload="none" playsinline poster=... >` with one source and one captions
track, above the first illustration marker. A small rule in `scripts/site/article.css` gives
it a 16:9 box, so the page does not jump when the poster loads. The poster does load with the
page; the video file does not.

**The film.** The site's own factory at night: the car body is the change, and the painted
stations are the steps. The voice is Qwen3-TTS (Apache-2.0) on the author's machine: a presenter designed from a written description, then cloned for every line, so each line is spoken by the same voice. Sentences end firmly, and no pause is longer than the story needs. There is no music. A few quiet
effects sit on visible actions (a click, a key tick, the lamp). They are free to use in a
published film without attribution, or are left out. The operator approved the script and the
storyboard before anything was animated.

**Making it.** `scripts/site/videos/make.py <step> <film>` is the one command, and
`scripts/site/videos/README.md` gives the sequence and the inputs: `assets` (the paintings from
`scripts/site/illustrations/`, the fonts from a blog-craft checkout at `.github/blog-craft.ref`,
the effects by pinned URL and hash), `voice` (Qwen3-TTS through
`mlx-audio`, on Apple silicon, with models pinned by revision and seeds in `script.json`; caps the
pauses, lifts each sentence's last word, and writes the durations and pauses to `voice.json`), `captions` (the
VTT: the text of `script.json`, at each voice clip's start in `index.html` plus the pauses inside
the line in `voice.json`), `render` (the pinned HyperFrames version, which
loads GSAP at a pinned version) and `poster` (a frame of the film). Copied and generated files
stay out of git. Unit tests hold what a clean checkout can check without a render: every asset a
scene names is one the `assets` step provides, the committed captions are what `captions`
makes from the committed files, and every voice clip and caption lies inside its own shot.

**Documentation.** `docs/docs-currency.md`, the author guide for the site, gains the media route,
the manifest, publishing, captions and the preview option, and covers `scripts/site_media.py`.
`.claude/rules/explainers-currency.md`, the rule an agent loads when it edits an explainer, says
that `./acceptance/` is the one site route a page may name; it gains `./media/`, the refusals and
`--media-from`, and its generated OpenCode mirror follows.

## Design shape

```text
.github/workflows/
  pages.yml                       ~ scripts/site_media.py joins the deploy's path filter
scripts/
  site_media.py                   + fetch (hash and size checked), publish (add only)
  build-site.py                   ~ fills <out>/media; ./media/ is a site route; unknown names fail
  site/media.sha256               + the manifest: <sha256>  <name>
  site/captions/01-fr-goal.vtt    + captions, as text
  site/article.css                ~ a 16:9 box for the player
  site/videos/make.py, README.md  + assets, voice, captions, render, poster
  site/videos/01-fr-goal/         + script, timings, storyboard, scenes
docs/explainers/01-fr-goal.md     ~ the player, above the first section
docs/docs-currency.md             ~ how to add a video
.claude/rules/explainers-currency.md  ~ ./media/ is a site route too (and its OpenCode mirror)
release `site-media` (prerelease) + <hash>-01-fr-goal.mp4, <hash>-01-fr-goal.jpg
```

```mermaid
flowchart LR
  SRC[film sources in git] -- render on the author's machine --> MP4[MP4 and poster]
  MP4 -- publish --> REL[release site-media]
  SRC -- hash in the manifest --> B[Pages build]
  REL -- fetch, check hash --> B
  B -- one site --> P[page plays ./media/01-fr-goal.mp4]
```

## Verification

strategy: candidate
- explainer-video-plays: none — the site is not part of the installed fr; before merge the site is built with the asset fetched from the release and played and sought in a real browser
- site-media-fail-closed: none — unit tests in CI cover a missing asset, a wrong hash, a malformed manifest, an unknown name in `src`, `poster` or a link, and a manifest over the budget
- explainer-video-live: live — the site deploys only from main, so only the published page can show the released file playing there

## Test Plan

- Pre-merge (`explainer-video-plays`): build the site with the asset fetched from the release, and serve it with a server that answers range requests (206). In a real browser, see the poster at desktop and phone width, with nothing playing and no request for the MP4. Then play the video, seek past the middle and switch the captions on.
- Pre-merge (`site-media-fail-closed`): run the unit tests of `site_media.py`, of the build's media check and of the film's sources.

- [tester] (rows: explainer-video-live) After the merge and the Pages deploy, open the published 01-fr-goal page, play the video with sound, seek past the middle and switch the captions on.

## Out of scope

- Videos for the other explainer pages.
- Moving the site off GitHub Pages, or hosting video on a third-party service.
- Music.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-explainer-video-pilot--explainer-video-pilot | `derio-net/super-fr` | `2026-12-explainer-video-pilot--explainer-video-pilot` | — |
