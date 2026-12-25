```text
.github/workflows/pages.yml           ~ scripts/site_media.py joins the deploy's path filter
scripts/
  site_media.py                       + manifest, fetch (size, hash, fail closed), publish (add only)
  build-site.py                       ~ fills <out>/media; a player may name only media/<name>; --media-from
  site/media.sha256                   + the manifest: the film and its poster
  site/captions/01-fr-goal.vtt        + captions, as text, placed clear of the film's words
  site/article.css                    ~ a 16:9 box for the player
  site/videos/
    make.py, README.md                + assets, voice, captions, render, poster
    01-fr-goal/                       + script, timings, storyboard, review, twelve scenes, film.js
docs/explainers/01-fr-goal.md         ~ the player, above the first section
docs/docs-currency.md                 ~ how to add a video
.claude/rules/explainers-currency.md  ~ ./media/ is a site route too (and its OpenCode mirror)
tests/unit/                           + test_site_media.py, test_site_videos.py; ~ the site build's tests
release `site-media` (prerelease)     + <hash>-01-fr-goal.mp4, <hash>-01-fr-goal.jpg
```

```mermaid
flowchart LR
  SRC[film sources in git] -- make.py, on the author's machine --> MP4[MP4 and poster]
  MP4 -- publish, adds only --> REL[release site-media]
  SRC -- hashes in media.sha256 --> B[build-site.py]
  REL -- fetch, check size and hash --> B
  B -- one site, or no site --> P[page plays ./media/01-fr-goal.mp4]
```
