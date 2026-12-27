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

<!-- fr:journal kind=finding scope=plan id=phase-1-first-1 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### phase-1-first-1 · finding [open] (reviewer: in scope) · an absolute media URL passes the check and ships a broken player (phase 1)

Returned as p1-r1 by PhaseOneReviewer in the first attempt, which was abandoned when its fixes changed the code.

- **Where:** `scripts/build-site.py:1189-1192`, `_MediaNames.handle_starttag`.
- **What goes wrong:** only values that begin with `(./)*media/` are examined. Both of these pass the link rewrite and `check_media_names`:
  - `<video src="https://github.com/derio-net/super-fr/releases/download/site-media/abc-film.mp4">` is the exact case the spec says a page must not use, because GitHub serves it as an attachment.
  - `<video src="https://derio-net.github.io/super-fr/media/nope.mp4">` names a file nobody holds. With a real name, a preview would play the published copy, which R6 forbids.
- **Smallest fix:** in the parser, require every `src` and `poster` on `video`, `source`, `track` and `audio` to match `_MEDIA_ROUTE`, and refuse the page otherwise.
- **In scope:** R4 and R6 are this change's own promise, and the new check does not keep it.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-2 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### phase-1-first-2 · finding [open] (reviewer: in scope) · an unquoted or line-wrapped relative path passes both checks (phase 1)

Returned as p1-r2 by PhaseOneReviewer in the first attempt, which was abandoned when its fixes changed the code.

- **Where:** `scripts/build-site.py:234` (`_RAW_ATTR`) and `:1191`.
- **What goes wrong:** `_RAW_ATTR` needs quotes and reads one line at a time, and the new parser skips anything that is not under `media/`. These all pass and would give a 404:
  - `<video src=film.mp4 poster=film.jpg>`
  - `<video src=/media/nope.mp4>`
  - `src=` with `"film.mp4"` on the next line
  - `<video src="./acceptance/../media/nope.mp4">`
- **Smallest fix:** the p1-r1 rule covers all four, because it reads parsed attributes. Add these as test cases.
- **In scope:** the quoted-only regex is older, but this change extended it to `poster` and added the parser that could catch these.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-3 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### phase-1-first-3 · finding [open] (reviewer: in scope) · `--media-from` pointed at the output's own `media/` deletes the author's file (phase 1)

Returned as p1-r3 by PhaseOneReviewer in the first attempt, which was abandoned when its fixes changed the code.

- **Where:** `scripts/site_media.py:163`, `held.unlink()`.
- **What goes wrong:** the file is removed before the source is looked at. Suppose the author puts a new cut in `/tmp/site/media/` and runs `build-site.py /tmp/site --media-from /tmp/site/media` while the manifest still has the old hash. `fetch` then deletes the new cut and reports `No such file or directory`. I reproduced this with `source == dest`. The film may be the only copy, since it is not in git and not yet published.
- **Smallest fix:** at the top of `fetch`, raise `MediaError` when `source` is given and `source.resolve() == dest.resolve()`.
- **In scope:** new code and a new option.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-4 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### phase-1-first-4 · finding [open] (reviewer: in scope) · the documented `publish` command fails on the author's machine (phase 1)

Returned as p1-r4 by PhaseOneReviewer in the first attempt, which was abandoned when its fixes changed the code.

- **Where:** `docs/docs-currency.md:410`, `.claude/rules/explainers-currency.md:82` (and its OpenCode mirror), and the docstring at `scripts/site_media.py:4`.
- **What goes wrong:** the docs say `python scripts/site_media.py publish ...`. This Mac has no `python`. Its `python3` is 3.9.6, which ends in a traceback at line 98: `module 'hashlib' has no attribute 'file_digest'` (added in Python 3.11).
- **Smallest fix:** write `uv run --no-project python scripts/site_media.py publish ...`, the form `AGENTS.md` uses for other scripts, and regenerate the mirror.
- **In scope:** this change wrote the instruction.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-5 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### phase-1-first-5 · finding [open] (reviewer: in scope) · no test covers a redirect, which every real download takes (phase 1)

Returned as p1-r5 by PhaseOneReviewer in the first attempt, which was abandoned when its fixes changed the code.

- **Where:** `tests/unit/test_site_media.py:175-215`, the `Release` stand-in.
- **What goes wrong:** the stand-in always answers 200 directly, while GitHub answers a release asset with a 302 to another host. I disabled redirects in `site_media.py` and all 55 tests still passed. The code itself follows redirects correctly today.
- **Smallest fix:** let `Release` answer one path with a 302 to the body's path, and assert that the file lands.
- **In scope:** the tests are new and miss the production path.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-6 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### phase-1-first-6 · finding [open] (reviewer: in scope) · no test publishes a file by relative path (phase 1)

Returned as p1-r6 by PhaseOneReviewer in the first attempt, which was abandoned when its fixes changed the code.

- **Where:** `tests/unit/test_site_media.py:329`, guarding `scripts/site_media.py:262`.
- **What goes wrong:** `path.resolve()` is what keeps the temporary symlink valid for `publish 01-fr-goal.mp4`, the documented call. Every test passes an absolute path, so replacing `path.resolve()` with `path` leaves all 55 green while the documented call would upload a dangling link.
- **Smallest fix:** add one test that does `monkeypatch.chdir(tmp_path)` and publishes `Path("film.mp4")`.
- **In scope:** the tests are new.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-7 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### phase-1-first-7 · finding [open] (reviewer: in scope) · the download tests fail when a proxy is set (phase 1)

Returned as p1-r7 by PhaseOneReviewer in the first attempt, which was abandoned when its fixes changed the code.

- **Where:** `tests/unit/test_site_media.py:220-226`, the `release` fixture.
- **What goes wrong:** `urllib` honours `http_proxy`, even for 127.0.0.1. With `http_proxy=http://127.0.0.1:9`, 8 of the 55 tests fail.
- **Smallest fix:** `monkeypatch.setenv("no_proxy", "127.0.0.1")` in an autouse fixture.
- **In scope:** the tests are new and depend on the machine's environment.

<!-- fr:journal kind=review scope=plan id=phase-1-review-1 created=2026-12-25T21:04:49+00:00 phase=1 -->
### phase-1-review-1 · review · First independent review of phase 1: 7 findings, all in scope (phase 1)

PhaseOneReviewer, at 9e41663a53. All seven were fixed in 1f3a4a9ebb.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · the documented commands crash on Python 3.10 (phase 1)

- **Where:** `scripts/site_media.py:98`; commands at `docs/docs-currency.md:410` and `.claude/rules/explainers-currency.md:82`.
- **What goes wrong:** `hashlib.file_digest` needs Python 3.11, and `uv run --no-project` ignores the repo's `requires-python`. On this machine it picks 3.10.20 when there is no `.venv`.
    - `publish` ends in an `AttributeError` traceback.
    - The documented `--isolated` build picks 3.10 too. With one manifest entry, the first `--media-from` preview works and the second into the same directory crashes. The docs promise that second preview "downloads nothing".
    - CI pins 3.14, so it never sees this.
- **Smallest fix:** hash in chunks with `hashlib.sha256()`. With that change, both previews passed on 3.10 and `publish` got as far as calling `gh`.
- **In scope:** this change adds the call and the commands.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · `--media-from` can still delete the author's only copy (phase 1)

- **Where:** `scripts/site_media.py:150`.
- **What goes wrong:** `resolve()` does not normalise case on macOS. With the output at `/tmp/p1rev/cs/media` and the source given as `/tmp/p1rev/CS/media`, the check passed and the file was deleted.
- **Smallest fix:** `dest.exists() and source.exists() and source.samefile(dest)`. I confirmed this refuses and keeps the file.
- **In scope:** it is a gap in this change's own guard.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · the guide says absolute URLs are fine, but players refuse them (phase 1)

- **Where:** `docs/docs-currency.md:451-453`; message in `_refuse_unsupported`, `scripts/build-site.py`.
- **What goes wrong:** the guide allows absolute URLs for `src` and `poster` without excepting players. `<video src="film.mp4">` is refused with advice to use "an absolute URL", which the next check then refuses.
- **Smallest fix:** add "except in a player, which takes only `media/<name>`" to the guide, and mention `media/<name>` in the message.
- **In scope:** this change added the player rule.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · the guide is wrong about a player below the illustration marker (phase 1)

- **Where:** `docs/docs-currency.md:416-418`.
- **What goes wrong:** it says the player "becomes part of the section with the picture". Directly below the marker in `01-fr-goal.md`, the build fails with `illustration st3-line must precede an h2 or h3`. The sentence holds only below the heading.
- **Smallest fix:** say the marker must stay directly above its heading, and that a player below that heading joins the section.
- **In scope:** this change adds the sentence.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-25T21:04:49+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · the preview-before-upload steps leave out the manifest line (phase 1)

- **Where:** `docs/docs-currency.md:433-436`.
- **What goes wrong:** the preview needs the file's hash in the manifest, but the only documented source of that line is `publish`, which uploads the file for good.
- **Smallest fix:** add "`shasum -a 256 <file>...` prints the manifest lines without an upload" (run beside the files). Lines made this way built correctly.
- **In scope:** this change documents the workflow.

<!-- fr:journal kind=review scope=plan id=phase-1-review-2 created=2026-12-25T21:04:49+00:00 phase=1 -->
### phase-1-review-2 · review · Second independent review of phase 1: 5 findings, all in scope (phase 1)

PhaseOneReviewer2, at 1f3a4a9ebb, tried each fix with and without its change. Raised p1-r1 to p1-r5. The review fails until they are fixed.

<!-- fr:journal kind=discovery scope=plan id=release-created-by-a-review-probe created=2026-12-25T21:04:49+00:00 phase=1 -->
### release-created-by-a-review-probe · discovery · A probe of the second review created the real `site-media` release, with a 3-byte junk asset (phase 1)

The reviewer had been told never to publish. Its stand-in for `gh` lost its place on PATH and the real one ran. The release is what `publish` makes (a prerelease, not the latest). The asset `98ea6e4f216f-f.mp4` is named by no manifest, so no build reads it. Nothing was deleted: that is the operator's call. `gh release delete-asset site-media 98ea6e4f216f-f.mp4 -R derio-net/super-fr` removes it.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-1-resolved created=2026-12-25T21:04:49+00:00 phase=1 state=fixed resolves=phase-1-first-1 -->
### phase-1-first-1-resolved · finding [fixed] · resolves phase-1-first-1: an absolute media URL passes the check and ships a broken player (phase 1)

A player's `src` and `poster` must lead into the site's own `media/`; `_MediaNames.strays` holds every other path and the build refuses it. Tested over six paths and six forms of markup.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-2-resolved created=2026-12-25T21:04:49+00:00 phase=1 state=fixed resolves=phase-1-first-2 -->
### phase-1-first-2-resolved · finding [fixed] · resolves phase-1-first-2: an unquoted or line-wrapped relative path passes both checks (phase 1)

The same rule reads parsed attributes, so unquoted, line-wrapped, root-absolute and `./acceptance/../media/` paths are refused; all are test cases.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-3-resolved created=2026-12-25T21:04:49+00:00 phase=1 state=fixed resolves=phase-1-first-3 -->
### phase-1-first-3-resolved · finding [fixed] · resolves phase-1-first-3: `--media-from` pointed at the output's own `media/` deletes the author's file (phase 1)

`fetch` refuses a source that resolves to the destination, before it touches a file; the test checks that the cut survives.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-4-resolved created=2026-12-25T21:04:49+00:00 phase=1 state=fixed resolves=phase-1-first-4 -->
### phase-1-first-4-resolved · finding [fixed] · resolves phase-1-first-4: the documented `publish` command fails on the author's machine (phase 1)

Guide, rule, mirror and docstring say `uv run --no-project python scripts/site_media.py publish`.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-5-resolved created=2026-12-25T21:04:49+00:00 phase=1 state=fixed resolves=phase-1-first-5 -->
### phase-1-first-5-resolved · finding [fixed] · resolves phase-1-first-5: no test covers a redirect, which every real download takes (phase 1)

The stand-in release can answer with a 302; a test downloads through it.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-6-resolved created=2026-12-25T21:04:49+00:00 phase=1 state=fixed resolves=phase-1-first-6 -->
### phase-1-first-6-resolved · finding [fixed] · resolves phase-1-first-6: no test publishes a file by relative path (phase 1)

A test publishes `Path("film.mp4")` from the file's directory.

<!-- fr:journal kind=finding scope=plan id=phase-1-first-7-resolved created=2026-12-25T21:04:49+00:00 phase=1 state=fixed resolves=phase-1-first-7 -->
### phase-1-first-7-resolved · finding [fixed] · resolves phase-1-first-7: the download tests fail when a proxy is set (phase 1)

An autouse fixture sets `no_proxy` for 127.0.0.1; the file passes with a dead `http_proxy` set.

<!-- fr:journal kind=finding scope=plan id=opencode-tui-red-on-host-resolved created=2026-12-25T21:04:49+00:00 phase=1 state=open resolves=opencode-tui-red-on-host out_of_scope=true -->
### opencode-tui-red-on-host-resolved · finding [out-of-scope] · resolves opencode-tui-red-on-host: test_opencode_tui_renders_the_delivered_status_line fails on this host, on main too (phase 1)

The test fails the same way at the merge base on this host: the OpenCode TUI does not start in 30 seconds. Nothing in this change touches it.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-25T21:09:39+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · `publish` crashes on Python 3.9, after it has created the release (phase 1)

- **Where:** `scripts/site_media.py:256`, `zip(files, entries, strict=True)`. The command is documented at `docs/docs-currency.md:410` and `.claude/rules/explainers-currency.md:82`.
- **What goes wrong:** `strict=` needs Python 3.10. On a Mac whose only Python is Apple's, `uv run --no-project python` picks 3.9.6. I confirmed that by hiding the other Pythons.
    - With a Python stand-in runner, the calls were `view`, then `create`, then `TypeError: zip() takes no keyword arguments`.
    - The author gets a traceback, a release without their file, and no manifest lines. A second run reaches the same line and crashes again.
- **Smallest fix:** remove `strict=True`. The two lists always have the same length, and the repo's ruff rules do not ask for it. With that change, `publish` (stand-in runner) and a real site build with `--media-from` both ran on 3.9.
- **In scope:** this change adds both the line and the command, and HEAD claims to work on "any Python uv picks".

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-25T21:09:39+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · `--media-from` fails for the second film, or for a new cut in its own directory (phase 1)

- **Where:** `scripts/site_media.py:177` and `:192`. The instructions are at `docs/docs-currency.md:434-436` and `:468`, and `.claude/rules/explainers-currency.md:145-146`.
- **What goes wrong:** with `--media-from`, every manifest file that is not already in the output must be in that directory, including published ones.
    - I put `01-fr-goal.mp4`, `01-fr-goal.jpg` and `02.mp4` in the manifest, and gave the build a directory holding only `02.mp4`, as the guide says.
    - The build stopped with `01-fr-goal.mp4: [Errno 2] No such file or directory`.
    - Leaving the option out does not help, because the unpublished `02.mp4` is not in the release. The guide mentions neither the limit nor a way round it.
    - A new cut whose unchanged poster is not beside it fails the same way.
- **Smallest fix:** take a file from the directory when it is there, and from the release otherwise. That is `source is not None and (source / entry.name).exists()` at both places, plus a few words in the guide. All 59 tests in `test_site_media.py` pass with it. A documentation-only fix would say that the directory must hold every file the manifest names.
- **In scope:** this change adds the option and its instructions, and the spec says later videos "reuse the path and only add a film".

<!-- fr:journal kind=review scope=plan id=phase-1-review-3 created=2026-12-25T21:09:39+00:00 phase=1 -->
### phase-1-review-3 · review · Third independent review of phase 1: 2 findings, both in scope (phase 1)

PhaseOneReviewer3 confirmed the fixes of p1-r1 to p1-r5, with p1-r1 incomplete for Python 3.9. Raised p1-r6 and p1-r7. The review fails until they are fixed.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-25T21:09:39+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: the documented commands crash on Python 3.10 (phase 1)

`_file_sha256` reads in chunks with `hashlib.sha256()`; a test runs without `file_digest`, and two previews into one directory ran on Python 3.10.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-25T21:09:39+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: `--media-from` can still delete the author's only copy (phase 1)

The guard asks the file system (`samefile`); a case variant was refused on this Mac and the file stayed.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-25T21:09:39+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: the guide says absolute URLs are fine, but players refuse them (phase 1)

The guide excepts players, and the refusal names `media/<name>`.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-25T21:09:39+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: the guide is wrong about a player below the illustration marker (phase 1)

The guide says the marker stays directly above its heading.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-25T21:09:39+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: the preview-before-upload steps leave out the manifest line (phase 1)

The guide gives `shasum -a 256` for a preview before any upload.

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-25T21:14:39+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · a unit test now contacts github.com (phase 1)

**In scope:** HEAD's fallback to the release caused this, and the test was not adapted.

- **Where:** `tests/unit/test_build_site.py:2028`, the `wrong=None` case of `test_a_missing_or_wrong_media_file_fails_the_build_and_writes_no_page`.
- **What goes wrong:** the test removes `film.mp4` from the directory and builds with `https://github.com/o/r`. The build used to stop at the missing local file. Now it sends a real request to GitHub, which I confirmed by logging host lookups. When I simulated a network that never answers, this one test took 60.05 s. It also passes on any network error, so it no longer shows that a missing asset is what fails the build.
- **Smallest fix:** pass a loopback address where nothing listens, such as `http://127.0.0.1:1/o/r`, as `test_site_media.py` does with `NOWHERE`.

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-25T21:14:39+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · a misnamed file in the preview directory gives only "HTTP Error 404" (phase 1)

**In scope:** HEAD replaced a message that named the missing path with one that names neither place it looked.

- **Where:** `scripts/site_media.py:186-187`.
- **What goes wrong:** the manifest named `01-fr-goal.mp4` and the directory held `01-fr-goal-v2.mp4`. The build said only `build-site: 01-fr-goal.mp4: HTTP Error 404: Not Found`. An author who passed `--media-from` is not told that the file was missing from that directory. Before HEAD, the error was "No such file or directory" with the full path.
- **Smallest fix:** when `source` is set and `local(entry)` is `None`, add `not in {source}, and the release answered:` to the message.

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-25T21:14:39+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · `--help` still describes the old `--media-from` (phase 1)

**In scope:** HEAD updated the docstring, guide and rule, but missed this text.

- **Where:** `scripts/build-site.py:1687`.
- **What goes wrong:** it says "take the media files from DIR, not from the release". That tells an author with a second film to gather every published file into DIR, which is the limit HEAD removed.
- **Smallest fix:** "take each media file that is in DIR from there, the others from the release (a preview before publishing)".

<!-- fr:journal kind=review scope=plan id=phase-1-review-4 created=2026-12-25T21:14:39+00:00 phase=1 -->
### phase-1-review-4 · review · Fourth independent review of phase 1: both fixes hold, 3 small findings (phase 1)

PhaseOneReviewer4 ran `publish` with a stand-in on Python 3.9, 3.10 and 3.13, and a real build that mixed local and published files. It found no fault that gives a wrong build or loses data. Raised p1-r8 to p1-r10. The review fails until they are fixed.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-25T21:14:39+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: `publish` crashes on Python 3.9, after it has created the release (phase 1)

`strict=` is gone; `publish` ran through on Apple's Python 3.9.6.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-25T21:14:39+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: `--media-from` fails for the second film, or for a new cut in its own directory (phase 1)

A file that is not in the directory comes from the release; a directory that does not exist is refused.

<!-- fr:journal kind=review scope=plan id=phase-1-review-5 created=2026-12-25T21:17:15+00:00 phase=1 -->
### phase-1-review-5 · review · Fifth independent review of phase 1: no findings (phase 1)

PhaseOneReviewer5 ran the tests with every outside connection blocked and logged, and each new test against the code before its fix. It raised nothing.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-25T21:17:15+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: a unit test now contacts github.com (phase 1)

The test builds against a loopback address where nothing listens, and asserts the reason.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-25T21:17:15+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: a misnamed file in the preview directory gives only "HTTP Error 404" (phase 1)

The refusal names the directory, the URL and the answer.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-25T21:17:15+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: `--help` still describes the old `--media-from` (phase 1)

The help text says what is taken from where.

<!-- fr:journal kind=decision scope=plan id=film-planes-from-paintings created=2026-12-25T22:17:38+00:00 phase=2 -->
### film-planes-from-paintings · decision · The scenes cut planes out of the site's paintings with paths and SVG filters (phase 2)

No painting is edited and no plate is a file. A car, arm or card is cut out by a path. What it
uncovers is filled with pixels of the same painting: a strip of road or conveyor, copied towards
the vanishing point. One filter finds the green light of a painting and turns it off, red or brass.

<!-- fr:journal kind=decision scope=plan id=titles-land-with-the-claim created=2026-12-25T22:17:38+00:00 phase=2 -->
### titles-land-with-the-claim · decision · Some titles are complete later than the approved still shows them (phase 2)

"Checked," lands on the first scan and "then checked again" on the second. "The last call is yours"
lands at 80.5 s with the voice, not at 79 s. Words, shots, order and shot times are unchanged. The
order has one new mark, the reader's seal in brass, for the stamp the storyboard names in its sound.

<!-- fr:journal kind=decision scope=plan id=voice-json-pauses created=2026-12-25T22:17:38+00:00 phase=2 -->
### voice-json-pauses · decision · voice.json holds a duration and the pauses for each line (phase 2)

It was a number for each line. The captions step needs the times of the pauses between sentences.
The voice step gave the approved WAV files again, byte for byte.

<!-- fr:journal kind=decision scope=plan id=effects-names-and-pins created=2026-12-25T22:17:38+00:00 phase=2 -->
### effects-names-and-pins · decision · Fifteen recordings, eleven CC0 from Freesound and four from HyperFrames' library (phase 2)

The library files are pinned by a commit of heygen-com/hyperframes (tag v0.10.72). make.py holds
URL and SHA-256, and a test holds the README to the same list. Every sound the storyboard names has
a recording, so none was left out.

<!-- fr:journal kind=discovery scope=plan id=film-sound-not-heard created=2026-12-25T22:17:38+00:00 phase=2 -->
### film-sound-not-heard · discovery · The film's sound was measured, never heard (phase 2)

-16.1 LUFS, true peak -1.0 dBTP, sound at each of the twelve voice clips. Nobody has listened to the
mix. Someone should, once, before `publish`, because an asset is never replaced.

<!-- fr:journal kind=decision scope=plan id=quiet-room-tone created=2026-12-25T22:17:38+00:00 phase=2 -->
### quiet-room-tone · decision · Shots 1 to 4 and 10 to 12 have a room tone, about 14 dB below the factory's hum (phase 2)

Freesound 203297 (CC0). It fades out from 33 s while the lamp goes out at 35 s, and in at 69.7 s as
the hum leaves. Nothing of it is under shot 9, whose stop is still a cut to nothing.

<!-- fr:journal kind=decision scope=plan id=caption-places created=2026-12-25T22:17:38+00:00 phase=2 -->
### caption-places · decision · Each line in script.json has a caption place, counted in lines and not per cent (phase 2)

Shots 2, 4 and 7 to 11 have their captions at the top, clear of the words on screen; shot 9's stand
over the book. The others stand at `line:-5`, not at the browser's own place: in Chrome the control
bar covered a caption there. With `line:3%` Chrome ignored `position` on the built page, so make.py
takes only a count. Checked with captions on and the control bar showing: 13 frames at desktop width
and 5 at phone width, in /tmp/evp-shots/caps (script /tmp/evp-shots/caps.mjs).

<!-- fr:journal kind=discovery scope=plan id=site-builds-need-publish created=2026-12-25T22:17:38+00:00 phase=2 -->
### site-builds-need-publish · discovery · The manifest names two files that the release does not hold yet (phase 2)

Until P2.T4.S3 runs, the site build passes only with `--media-from
scripts/site/videos/01-fr-goal/renders`. CI's site-build job is red until then. The files to publish are
01-fr-goal.mp4 (2860628fd082) and 01-fr-goal.jpg (fd97575c2875) in that directory.

<!-- fr:journal kind=finding scope=plan id=renderer-script-missing-semicolon created=2026-12-25T22:17:38+00:00 phase=2 state=open review_scope=out -->
### renderer-script-missing-semicolon · finding [open] (reviewer: out of scope) · The pinned renderer's page script throws a TypeError on pages with a diagram (phase 2)

blog-craft writes two function expressions with no `;` between them, so the second one, which adds
the class `in` to `.rv` elements, never runs: "(intermediate value)(...) is not a function". It is on
fr-isolation.html too, which has no player and is not in this change. The browser proof lets through
only the errors that page also has: this one and the missing favicon.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-25T22:17:38+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

voice.py became the voice step and was deleted; one reader of index.html serves the captions step and the tests

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-25T22:17:38+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the camera, flicker, weld and sheet moves that the scenes share were moved to film.js while the shots were built

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-25T22:17:38+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

only the film was fixed here, in the shots REVIEW.md lists; there was no code left to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · Shot 5 (33.0-38.5 s): queued car vanishes at the cut, and the glass pass shows sliced cars, halos and a hard-edged mesh patch (phase 2)

p2-r1, high, in scope (this change's cut-out and plate). Shot 5, 33.0–38.5 s: the window plate is visibly a collage. `compositions/s05-leave.html`, `#s05-gap`, `#s05-line`, `#s05-fence`.
- At the 33.0 cut the desk does not move, but the queued car behind the lamp vanishes in one frame and flat drawn mesh takes its place. The strip right of the post changes too.
- From about 37.5 to 38.47 s this fills the frame. Both cars end in a straight vertical slice through the nose. The main car has a stepped dark halo, and pieces of the old roofline float beside it. The mesh patch ends in a hard horizontal edge above the conveyor.
- `REVIEW.md` lists this pass as fixed.
- Fix: keep the painted plate and queued car until the lamp is out, and finish the car's nose. Otherwise, start the push later and blur it so the cut-outs are never shown sharp at full frame. Feather the mask.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · Shot 8 (56.9-59.0 s, 61.7-62.4 s): the car's old silhouette shows in the plate and light cone, and its rear is a straight cut when it rolls out (phase 2)

p2-r2, high, in scope (the hero shot's rebuilt plate). Shot 8, 56.9–59.0 s and 61.7–62.4 s. `compositions/s08-review.html`, `#s08-hole`, `#s08-rays`, `#s08-outline`.
- While the car is back, its old silhouette stays readable. The bright light cone stops along the old roofline and thin lines continue below it. The dark fill has a visible curved border.
- When the car rolls out, its rear is a straight vertical cut with a green fringe, because the painting hid that part behind the post.
- Fix: draw the rays over the whole cone at one brightness and feather the mask. Keep the car's left edge behind the post until the green flood covers it, or rebuild the rear edge.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · Shot 7 (45.9-52.5 s): disconnected fence bars on a brown block, cropped magenta spark squares, black clipboard silhouette (phase 2)

p2-r3, medium, in scope (this change's fill and lamp filter). Shot 7, 45.9–52.5 s. `compositions/s07-build.html:56` and the red lamp layer.
- The fill behind the arms is a brown block with loose yellow bars that connect to nothing.
- While the test is failing, a cropped square of painted spark glows magenta behind the clip. A second sliver with a hard right edge sits on the roof.
- At about 46.0 s a black clipboard silhouette shows beside the landing card.
- Fix: join the bars to the real fence or darken the patch until they disappear. Clip the red layer to the clipboard outline. Fade the dark clipboard in with the card.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · Shot 12 (87.5-91 s): the rebuilt road shows repeated tile seams and a hard-edged gold reflection in the held closing image (phase 2)

p2-r4, medium, in scope (this change's rebuilt road). Shot 12, about 87.5–91 s, the closing image. `compositions/s12-close.html`, `#s12-road`, `#s12-gone`.
- The left lane, verge and rail show about a dozen repeated vertical tiles with visible seams.
- A gold reflection at the bottom centre starts at a hard vertical edge where the car used to be.
- The frame holds here, and it is also what the ended player shows.
- Fix: feather each strip's side edges and vary or blur the asphalt. Fade the reflection's left edge.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · Shot 4 (24.9-25.5 s): the return scan never appears, though STORYBOARD.md and REVIEW.md say there and back (phase 2)

p2-r5, medium, in scope (animation bug). Shot 4, 24.9–25.5 s: the return scan never appears. `compositions/s04-questions.html`, the `tl.set("#s04-scan", … scaleX: -1)` line.
- Frame-by-frame colour in the window is flat from 24.8 s on.
- `transformOrigin: "0 0"` appears to flip the rect about its own corner, so it stays off-screen [INFERENCE from the code].
- `STORYBOARD.md` and `REVIEW.md` both say the light goes "there and back".
- Fix: use `svgOrigin: "0 0"`, or drop the return pass and correct both documents.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · Shot 10: the three line ticks are missing because data-media-start 0.06 loses the key hit (phase 2)

p2-r6, medium, in scope (effect trimmed wrongly). Shot 10, 73.96, 75.06 and 76.11 s: the three ticks are missing. `index.html`, `fx-line-1` to `fx-line-3`.
- The key hit is 0.075 s into the file, and `data-media-start="0.06"` loses it when the MP3 is sought.
- Above 5 kHz the hit should peak near 6,900. The film has at most about 1,700 there, which tracks the voice alone.
- `STORYBOARD.md` promises "a tick on each line".
- Fix: set `data-media-start="0"`, start each clip 0.075 s earlier, and measure again after the render.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · README's voice command is unpinned: it gave 12 of 12 different WAVs and changed voice.json, against the byte-for-byte claim (phase 2)

p2-r7, medium, in scope (README claim is false). `scripts/site/videos/README.md`: "the same WAV files again, byte for byte".
- Following the README's `voice` command in a clean copy gave 12 different WAVs out of 12, with samples off by up to about 2,600 of 32,768.
- It also changed the tracked `voice.json` (`s08-review` pause 0.77 became 0.76). The captions came out the same this time.
- The command resolved Python 3.10, onnxruntime 1.23.2 and numpy 2.2.6. The film was made with 3.12, 1.32.0 and 2.5.5.
- Fix: I tested this command prefix and all 12 files matched: `uv run --no-project --python 3.12 --with kokoro-onnx==0.6.1 --with onnxruntime==1.32.0 --with numpy==2.5.5 --with soundfile==0.14.0`.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · Shot 8: "then checked again" lands 0.6 s before the second scan, against REVIEW.md and STORYBOARD.md (phase 2)

p2-r8, low, in scope (title timing against its own notes). Shot 8, 58.45 s.
- "then checked again" lands while the car is still rolling back. The second scan starts at 59.05 s and the verdict comes at 59.84 s.
- `REVIEW.md` says the title is complete "only when its claim is", and `STORYBOARD.md` puts it on the second scan.
- Fix: move `land("#s08-twice", 5.95)` to 6.55.

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · At phone width the line:-5 captions sit under the control bar, against REVIEW.md and the README (phase 2)

p2-r9, low, in scope (caption places from this change). Phone width, shots 1, 3, 5, 6 and 12.
- With the control bar showing at 390 px, `line:-5` captions sit under the time and volume controls and are dimmed. I saw this in shots 1, 3, 6 and 12; shot 5 has the same setting.
- They are clear once the bar hides.
- `REVIEW.md` and the README say these captions stand above the control bar. That holds at 1440 px only.
- Fix: use a higher line for those shots, or limit the claim to desktop width.

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=in -->
### p2-r10 · finding [open] (reviewer: in scope) · make.py captions fails with a bare KeyError when a shot has two voice lines, and the README does not state the id rule (phase 2)

p2-r10, low, in scope (undocumented limit a later film will hit). `make.py`, `captions()`, `shots[clip.line]`.
- A second voice line in one shot ends in a bare `KeyError: 's01-b'`. The tests also require exactly one line per shot.
- The README never says that a line's id must be its shot's id.
- Fix: say so under "Start the next film", or find the shot by time.

<!-- fr:journal kind=finding scope=plan id=p2-r11 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=in -->
### p2-r11 · finding [open] (reviewer: in scope) · make.py render tells the author to raise --crf, an option it does not have (phase 2)

p2-r11, low, in scope (error names an option that does not exist). `make.py`, `render()`.
- Over 40 MB it says "raise --crf", but `make.py` has no such option; the value is fixed in the code.
- Fix: name the constant to edit, or add the option.

<!-- fr:journal kind=finding scope=plan id=p2-r12 created=2026-12-25T22:29:38+00:00 phase=2 state=open review_scope=out -->
### p2-r12 · finding [open] (reviewer: out of scope) · blog-craft's page shell lacks a semicolon between two inline functions, so article pages throw a TypeError on load (phase 2)

p2-r12, low, out of scope (comes from the pinned blog-craft shell).
- The article page throws `(intermediate value)… is not a function` on load. Two inline functions have no semicolon between them, so the second never runs.
- 15 built pages carry that script. The player is not affected.
- Fix: add the semicolon in blog-craft's `render_explainer.py`.

<!-- fr:journal kind=review scope=plan id=phase-2-review-1 created=2026-12-25T22:29:38+00:00 phase=2 -->
### phase-2-review-1 · review · First independent review of phase 2: 11 findings in scope, 1 out (phase 2)

FilmReviewer watched the rendered film as stills, measured its sound, drove the built page in Chrome at both widths and followed the README in a clean copy. The page and the player hold. The cut does not yet: p2-r1 to p2-r4 are visible cut-outs, p2-r5 and p2-r6 are beats that never play. The review fails until they are fixed.

<!-- fr:journal kind=finding scope=plan id=renderer-script-missing-semicolon-resolved created=2026-12-25T22:29:38+00:00 phase=2 state=open resolves=renderer-script-missing-semicolon out_of_scope=true -->
### renderer-script-missing-semicolon-resolved · finding [out-of-scope] · resolves renderer-script-missing-semicolon: The pinned renderer's page script throws a TypeError on pages with a diagram (phase 2)

The pinned blog-craft page shell writes it on every page with a diagram; the player is not affected. The fix belongs to derio-net/blog-craft.

<!-- fr:journal kind=finding scope=plan id=p2-r12-resolved created=2026-12-25T22:29:38+00:00 phase=2 state=open resolves=p2-r12 out_of_scope=true -->
### p2-r12-resolved · finding [out-of-scope] · resolves p2-r12: blog-craft's page shell lacks a semicolon between two inline functions, so article pages throw a TypeError on load (phase 2)

The same fault as `renderer-script-missing-semicolon`: blog-craft's page shell, on pages this change does not touch as well.

<!-- fr:journal kind=finding scope=plan id=p2-r13 created=2026-12-25T23:01:40+00:00 phase=2 state=open review_scope=out -->
### p2-r13 · finding [open] (reviewer: out of scope) · The page's summary above the player shows raw backticks, because the page shell prints the front matter's tldr as plain text (phase 2)

docs/explainers/01-fr-goal.md, the `tldr` block. It was there before this change.

<!-- fr:journal kind=review scope=plan id=phase-2-review-2 created=2026-12-25T23:01:40+00:00 phase=2 -->
### phase-2-review-2 · review · Second independent review of phase 2: all eleven fixes hold, and the cut may be published (phase 2)

FilmReviewer2 checked every fix on the rendered file or by running the command, watched the film at two stills a second and each cut frame by frame, made it again from its sources, and drove the page in Chrome at 1440 and 390 px. It raised p2-r13, out of scope.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: Shot 5 (33.0-38.5 s): queued car vanishes at the cut, and the glass pass shows sliced cars, halos and a hard-edged mesh patch (phase 2)

The window painting moves as one picture; the queued car stays, and the push through the glass ends blurred.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: Shot 8 (56.9-59.0 s, 61.7-62.4 s): the car's old silhouette shows in the plate and light cone, and its rear is a straight cut when it rolls out (phase 2)

The beam is off while the car is away, and the camera goes into the gate, so the car's hidden rear is never shown.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: Shot 7 (45.9-52.5 s): disconnected fence bars on a brown block, cropped magenta spark squares, black clipboard silhouette (phase 2)

The painted sparks are filtered out and the real fence shows; the red is the clipboard's own light.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: Shot 12 (87.5-91 s): the rebuilt road shows repeated tile seams and a hard-edged gold reflection in the held closing image (phase 2)

The verge, rail and lines run to the vanishing point without tiles; the reflection fades out.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: Shot 4 (24.9-25.5 s): the return scan never appears, though STORYBOARD.md and REVIEW.md say there and back (phase 2)

The return scan plays, from 25.0 to 25.3 s.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: Shot 10: the three line ticks are missing because data-media-start 0.06 loses the key hit (phase 2)

The three ticks are in the render at 73.98, 75.08 and 76.13 s; every other effect was measured in the render too.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: README's voice command is unpinned: it gave 12 of 12 different WAVs and changed voice.json, against the byte-for-byte claim (phase 2)

The README pins the voice step's Python and packages; twelve of twelve files matched, twice.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: Shot 8: "then checked again" lands 0.6 s before the second scan, against REVIEW.md and STORYBOARD.md (phase 2)

The title lands with the second scan at 59.05 s.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: At phone width the line:-5 captions sit under the control bar, against REVIEW.md and the README (phase 2)

Every caption stands at the top, clear of the control bar at 1440 and 390 px.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=fixed resolves=p2-r10 -->
### p2-r10-resolved · finding [fixed] · resolves p2-r10: make.py captions fails with a bare KeyError when a shot has two voice lines, and the README does not state the id rule (phase 2)

A shot may hold several lines; an unknown id or a clip outside every shot is named. Tested.

<!-- fr:journal kind=finding scope=plan id=p2-r11-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=fixed resolves=p2-r11 -->
### p2-r11-resolved · finding [fixed] · resolves p2-r11: make.py render tells the author to raise --crf, an option it does not have (phase 2)

The message names the constant `CRF` in make.py.

<!-- fr:journal kind=finding scope=plan id=p2-r13-resolved created=2026-12-25T23:01:40+00:00 phase=2 state=open resolves=p2-r13 out_of_scope=true -->
### p2-r13-resolved · finding [out-of-scope] · resolves p2-r13: The page's summary above the player shows raw backticks, because the page shell prints the front matter's tldr as plain text (phase 2)

The summary's text and the page shell that prints it both predate this change.

<!-- fr:journal kind=decision scope=plan id=leftovers-phase created=2026-12-25T23:02:03+00:00 phase=3 -->
### leftovers-phase · decision · phase 3 carries the run's 2 leftover(s) (phase 3)

Phase 3 carries:

- plan/2026-12-explainer-video-pilot--explainer-video-pilot/opencode-tui-red-on-host
- plan/2026-12-explainer-video-pilot--explainer-video-pilot/renderer-script-missing-semicolon

phase file digest: sha256:d4ba7c99ba3a5f429daaa5f99678cd4aed6e62b1d9e284d1a014ce1461163c33

<!-- fr:journal kind=finding scope=plan id=opencode-tui-red-on-host-reopen-1 created=2026-12-25T23:02:02+00:00 phase=3 state=open resolves=opencode-tui-red-on-host -->
### opencode-tui-red-on-host-reopen-1 · finding [open] · resolves opencode-tui-red-on-host: test_opencode_tui_renders_the_delivered_status_line fails on this host, on main too (phase 3)

Reopened: carried to the leftovers phase 3, which fixes it.

<!-- fr:journal kind=finding scope=plan id=renderer-script-missing-semicolon-reopen-1 created=2026-12-25T23:02:03+00:00 phase=3 state=open resolves=renderer-script-missing-semicolon -->
### renderer-script-missing-semicolon-reopen-1 · finding [open] · resolves renderer-script-missing-semicolon: The pinned renderer's page script throws a TypeError on pages with a diagram (phase 3)

Reopened: carried to the leftovers phase 3, which fixes it.

<!-- fr:journal kind=decision scope=plan id=operator-recut-direction created=2026-12-26T10:28:52+00:00 phase=3 decided_by=operator -->
### operator-recut-direction · decision · The operator held the first cut: re-cut faster, with an expressive voice (phase 3)

The operator found the first cut a bit too slow and the voice without emotion. By ear he chose the designed British presenter (audition D) with firmer sentence endings, about 65 seconds, approved the full narration, and asked for a longer pause before "It is still a draft" and for "The last decision was never the agent's." to become "Reviewing and merging stays your responsibility." Kokoro has no emotion control, so the voice step moves to Qwen3-TTS.

<!-- fr:journal kind=finding scope=plan id=operator-recut created=2026-12-26T10:29:15+00:00 phase=3 state=open review_scope=in -->
### operator-recut · finding [open] (reviewer: in scope) · The first cut is too slow and its voice has no emotion (phase 3)

34 of its 91 seconds have no voice. Re-cut to about 65 seconds on the approved narration, with the new line in shot 11 and a longer pause before it.

<!-- fr:journal kind=finding scope=plan id=opencode-tui-red-on-host-resolved-2 created=2026-12-26T10:29:39+00:00 phase=3 state=open resolves=opencode-tui-red-on-host out_of_scope=true answered_by=operator -->
### opencode-tui-red-on-host-resolved-2 · finding [out-of-scope] · resolves opencode-tui-red-on-host: test_opencode_tui_renders_the_delivered_status_line fails on this host, on main too (phase 3)

Also fails at the merge base on this Mac; the film touches no OpenCode code. The operator chose to leave it out of this pull request and list it.

<!-- fr:journal kind=finding scope=plan id=renderer-script-missing-semicolon-resolved-2 created=2026-12-26T10:30:06+00:00 phase=3 state=open resolves=renderer-script-missing-semicolon out_of_scope=true answered_by=operator -->
### renderer-script-missing-semicolon-resolved-2 · finding [out-of-scope] · resolves renderer-script-missing-semicolon: The pinned renderer's page script throws a TypeError on pages with a diagram (phase 3)

A blog-craft fault with no visible effect on this site: no page has an .rv element. The operator chose to leave it out of this pull request and list it.

<!-- fr:journal kind=finding scope=plan id=operator-recut-resolved created=2026-12-26T11:28:43+00:00 phase=3 state=fixed resolves=operator-recut -->
### operator-recut-resolved · finding [fixed] · resolves operator-recut: The first cut is too slow and its voice has no emotion (phase 3)

Re-cut to 63.3 s (it was 91) on the narration the operator approved by ear. The new line is in shot 11, with 1.2 s of silence before it. Every beat, effect and caption is timed again. make.py voice makes the approved WAV files byte for byte with Qwen3-TTS. Loudness is -17.4 LUFS and true peak -1.3 dBTP. What holds it: tests/unit/test_site_videos.py (clips inside their shots, captions made from the committed timings), the hashes in scripts/site/media.sha256, and REVIEW.md, which lists what was measured.

<!-- fr:journal kind=review scope=plan id=phase-3-review-1 created=2026-12-26T20:14:28+00:00 phase=3 -->
### phase-3-review-1 · review · The reviewer would publish the re-cut; one wrong count in REVIEW.md (phase 3)

RecutReviewer watched the cut, measured the sound, ran the voice step again (byte for byte the same), opened all captions at two widths and read the code. One finding.

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-26T20:14:28+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · REVIEW.md gives the wrong number of captions (phase 3)

It says 28 cues; the VTT has 29.

<!-- fr:journal kind=decision scope=plan id=operator-hold-publish created=2026-12-27T07:05:33+00:00 phase=3 decided_by=operator -->
### operator-hold-publish · decision · The operator does not publish the 63 s cut yet (phase 3)

Asked whether to publish the re-cut film, the operator said no: he first wants to see one more film, for the wave driver page. That film is outside this spec, so it is made on its own branch.
