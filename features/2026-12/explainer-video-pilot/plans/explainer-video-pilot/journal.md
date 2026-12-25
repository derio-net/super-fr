<!-- fr:journal-schema=6 -->
# Journal: 2026-12-explainer-video-pilot--explainer-video-pilot

<!-- fr:journal kind=decision scope=plan id=media-names-rendered created=2026-12-25T20:48:41+00:00 phase=1 -->
### media-names-rendered · decision · The build checks media names in the rendered HTML, not in the Markdown source (phase 1)

`check_media_names` parses each rendered page with `html.parser` and reads `src`, `href` and
`poster`. One rule then covers Markdown links, `<source>`, `<track>`, unquoted and multi-line tags
and the front page's front matter. Code samples are escaped text there, so they are no references.
It runs before anything is fetched or written.

<!-- fr:journal kind=decision scope=plan id=media-sizes-by-head created=2026-12-25T20:48:41+00:00 phase=1 -->
### media-sizes-by-head · decision · The budget is summed from HEAD requests, and each download is held to its size (phase 1)

`fetch` asks for every size with HEAD before the first GET, so no body is read when the total is
over the budget. A HEAD on a real GitHub release asset (cli/cli) follows the redirect and gives a
Content-Length.

<!-- fr:journal kind=decision scope=plan id=publish-refuses-odd-release created=2026-12-25T20:48:41+00:00 phase=1 -->
### publish-refuses-odd-release · decision · publish also refuses a draft or non-prerelease `site-media`, and an unfinished asset (phase 1)

`publish` may not edit a release or delete an asset. So when the release could become the latest
one, cannot be downloaded from, or holds an asset whose state is not `uploaded`, it stops and says so.

<!-- fr:journal kind=decision scope=plan id=video-print created=2026-12-25T20:48:41+00:00 phase=1 -->
### video-print · decision · On paper a video figure shows its poster only (phase 1)

The step's "nothing for print but the poster" is read as: caption and controls are hidden in print.
Checked in headless Chrome with a stand-in poster, as a PDF.

<!-- fr:journal kind=discovery scope=plan id=build-tests-no-media created=2026-12-25T20:48:41+00:00 phase=1 -->
### build-tests-no-media · discovery · test_build_site.py never builds with the repo's own manifest (phase 1)

An autouse fixture (`site_media`) points the build at an empty manifest, so the unit tests stay off
the network once phase 2 fills `scripts/site/media.sha256`.

<!-- fr:journal kind=discovery scope=plan id=phase-reverified created=2026-12-25T20:48:41+00:00 phase=1 -->
### phase-reverified · discovery · A second executor checked the committed phase and changed one test (phase 1)

The site at the merge base and at HEAD both build 39 pages. With a stand-in film in 01-fr-goal, the
real renderer keeps the player and `--media-from` fills `media/`. Without that option the build exits 1
on the release's 404 and writes nothing. `gh` answers "release not found" for the absent release,
which is the text `publish` expects. Of 13 mutations of the two scripts, the tests missed one:
removing the timeout from the download itself. The timeout test now covers HEAD and GET (9e41663a53).

<!-- fr:journal kind=discovery scope=plan id=host-ffmpeg-broken created=2026-12-25T20:48:41+00:00 phase=1 -->
### host-ffmpeg-broken · discovery · The host's Homebrew ffmpeg does not start (libx265.215.dylib is missing) (phase 1)

`/opt/homebrew/bin/ffmpeg` 8.1 fails in dyld: `libx265.215.dylib` is not there. Phase 2 needs a
working ffmpeg for the render or the poster. Nothing was changed on the host.

<!-- fr:journal kind=finding scope=plan id=opencode-tui-red-on-host created=2026-12-25T20:48:41+00:00 phase=1 state=open review_scope=out -->
### opencode-tui-red-on-host · finding [open] (reviewer: out of scope) · test_opencode_tui_renders_the_delivered_status_line fails on this host, on main too (phase 1)

The fast tier's one failure. The OpenCode TUI stays at "Starting background server...". The earlier
executor of this phase saw the same failure in an export of the merge base (1f15870fc4). The phase
touches no OpenCode plugin code.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-25T20:48:41+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

one parser for the manifest and one writer for both sources; the later read (P1.T5.S2) found nothing to merge

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-25T20:48:41+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

publish reuses parse_manifest for its name checks, so there is one definition of a valid name

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-25T20:48:41+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the name check is one function over the rendered page; nothing is duplicated in build-site.py
