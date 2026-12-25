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
| R3 | The binaries are assets of one GitHub release whose tag does not start with `v` and which is never marked latest, so it is not mistaken for a product release. An asset's name carries its hash, so a new cut is a new asset and an older commit still builds with the film it names. |
| R4 | The site build copies the manifest's files into the site's `media/` directory and checks each hash. A missing asset, a wrong hash, or a page that names a media file the manifest and captions do not hold fails the build before anything is deployed. |
| R5 | The build refuses a manifest whose files total more than 700 MB, naming the total and the 1 GB Pages limit. |
| R6 | A page names media by a relative site route (`./media/<name>`), so a local or preview build plays its own copy and never the published one. |
| R7 | The film is about 90 seconds, 1920x1080, narrated in English, and tells "While you were away": the reader hands over one goal, answers one question round, leaves, and returns to a draft pull request that is theirs to merge. Every claim in it is one the page makes. |
| R8 | The film can be made again from the repository with free, local tools: a documented command sequence turns the sources into the MP4, the poster and the captions. |

## Design

**Where things live.** The film's project is `scripts/site/videos/01-fr-goal/` (HyperFrames
HTML, script, storyboard, captions). Its pictures are the site's own paintings in
`scripts/site/illustrations/`, copied in by the make step and not committed twice. The
manifest is `scripts/site/media.sha256`, in `sha256sum` format: one `<sha256>  <name>` line
per file. Captions are text, so they are committed, as `scripts/site/captions/<name>.vtt`.

**Release.** Tag `site-media`, created with `--latest=false`. The `protect release tags`
ruleset covers `refs/tags/v*` only and the release tooling reads `v` tags, so neither sees
it. An asset is named `<first 12 hex of its sha256>-<name>`.

**Fetching.** `scripts/site_media.py fetch <dir>` (standard library only) reads the manifest,
refuses it over the size budget, downloads each asset over HTTPS, checks the hash and writes
`<dir>/<name>`. `--from <local dir>` takes the files from disk instead, for work before an
upload. `scripts/site_media.py publish <file>...` prints the manifest lines and uploads the
assets with `gh`; a person runs it, never CI.

**Building.** `scripts/build-site.py` treats `./media/` as a site route, as it does
`./acceptance/`, and fails a page whose media name is in neither the manifest nor the
captions. It copies the captions. `pages.yml` runs the fetch into `_site/media` after the
build and before the upload. The `site-build` CI job runs it too, so a pull request that
names an asset nobody uploaded is red before it merges.

**The page.** One `<figure class="explainer-video">` holding
`<video controls preload="none" playsinline poster=... >` with one source and one captions
track, above the first illustration marker. A small rule in `scripts/site/article.css` gives
it a 16:9 box, so the page does not jump when the poster loads.

**The film.** The site's own factory at night: the car body is the change, and the painted
stations are the steps. Voice is Kokoro on the author's machine; there is no music. The
reader approves the storyboard before anything is animated.

## Design shape

```text
.github/workflows/
  pages.yml, ci.yml               ~ fetch media into the built site, before upload
scripts/
  site_media.py                   + fetch (hash and size checked), publish (by a person)
  build-site.py                   ~ ./media/ is a site route; unknown media names fail; copies captions
  site/media.sha256               + the manifest: <sha256>  <name>
  site/captions/01-fr-goal.vtt    + captions, as text
  site/article.css                ~ a 16:9 box for the player
  site/videos/01-fr-goal/         + script, storyboard, scenes, make notes
docs/explainers/01-fr-goal.md     ~ the player, above the first section
release `site-media`              + <hash>-01-fr-goal.mp4, <hash>-01-fr-goal.jpg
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
- site-media-fail-closed: none — unit tests in CI cover a missing asset, a wrong hash, an unknown name and a manifest over the budget
- explainer-video-live: live — the site deploys only from main, so only the published page can show the released file playing there

## Test Plan

- Pre-merge (`explainer-video-plays`): build the site with the asset fetched from the release, serve it over HTTP, and in a real browser play the video, seek past the middle and switch the captions on.
- Pre-merge (`site-media-fail-closed`): run the unit tests of the fetch and of the build's media check.

- [tester] (rows: explainer-video-live) After the merge and the Pages deploy, open the published 01-fr-goal page, play the video with sound, seek past the middle and switch the captions on.

## Out of scope

- Videos for the other explainer pages.
- Moving the site off GitHub Pages, or hosting video on a third-party service.
- Music.
