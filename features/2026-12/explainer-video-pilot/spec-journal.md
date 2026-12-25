<!-- fr:journal-schema=6 -->
# Journal: 2026-12-explainer-video-pilot

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-25T19:50:59+00:00 input=true -->
### operator-brief · discovery · The operator's brief, verbatim

First message: "I want to create explainer videos for my explainer pages. They should be
embedded in github-pages but can they? If we have a lot of those, won't they exceed the
size limit for the pages? What are these limits?"

Second message, after the limits and a recommendation to keep the files as release
assets copied in at deploy: "Yes, let's pilot it with 01-fr-goal using the release
assets approach. How will the video itself be made?"

<!-- fr:journal kind=decision scope=spec id=d-telling created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-telling · decision · The film tells "While you were away"

Chosen by the operator from five tellings. You answer one question round and leave; the film follows the work until you return to a pull request.

<!-- fr:journal kind=decision scope=spec id=d-voice created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-voice · decision · The voice is Kokoro, on the author's machine

Chosen by the operator over HeyGen, their own recording and no voice. It is free, needs no account and can be repeated for later pages.

<!-- fr:journal kind=decision scope=spec id=d-length created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-length · decision · About 90 seconds

Chosen by the operator. It covers the promise, the loop and where the reader steps in.

<!-- fr:journal kind=decision scope=spec id=d-storyboard created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-storyboard · decision · The operator reviews the script and scene sketches before animation

Chosen by the operator, since later videos will copy the pilot.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-verification · decision · Local proof before merge, one live check after

Chosen by the operator. The site deploys only from main, so the published page is checked once after the merge.

<!-- fr:journal kind=decision scope=spec id=d-open-notes created=2026-12-25T19:50:59+00:00 decided_by=operator -->
### d-open-notes · decision · No further constraints on the content

Asked for anything the film must say, show or avoid, the operator answered "not now. Dazzle me :)".

<!-- fr:journal kind=discovery scope=spec id=release-assets-not-embeddable created=2026-12-25T19:50:59+00:00 -->
### release-assets-not-embeddable · discovery · A release download is served as an attachment

A ranged request for a public release MP4 answered 206 with content-type application/octet-stream and content-disposition attachment, from a signed URL that expires. The site therefore copies the asset at deploy and never links to it.

<!-- fr:journal kind=discovery scope=spec id=renderer-passes-video created=2026-12-25T19:50:59+00:00 -->
### renderer-passes-video · discovery · The renderer passes a video element through unchanged

A local build of 01-fr-goal with a video, poster and captions track kept the markup as written. The player must sit above the illustration marker, which has to precede a heading directly.

<!-- fr:journal kind=finding scope=spec id=first-review-1 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### first-review-1 · finding [open] (reviewer: in scope) · A change to scripts/site_media.py would not redeploy the site

Returned as s1 by SpecReviewer in the first attempt of this step, which was abandoned when the product tree changed.

check: codebase
target: spec
evidence: spec "Fetching" and "Design shape"; .github/workflows/pages.yml:11-20; tests/unit/test_pages_workflow.py:43-55
scope: this change adds a build input that the deploy trigger does not cover
The push filter names `scripts/build-site.py` and `scripts/site/**`. `scripts/site_media.py`
matches neither, so a merged fix to the fetcher deploys nothing until the daily run.
`test_triggers_cover_every_input_of_the_site` pins the path set exactly. Either add the file
to `paths:` and to that test, or put the script under `scripts/site/`, and say so in the
Design and the Design shape.

<!-- fr:journal kind=finding scope=spec id=first-review-2 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### first-review-2 · finding [open] (reviewer: in scope) · The unknown-media check would miss `poster=`, which the builder's attribute scan does not read

Returned as s2 by SpecReviewer in the first attempt of this step, which was abandoned when the product tree changed.

check: codebase
target: spec
evidence: spec R4, "Building" and "The page"; scripts/build-site.py `_RAW_ATTR` (`href|src` only), `_refuse_unsupported` (line by line), `_SITE_ROUTE` (acceptance only)
scope: R4 promises that any unknown media name fails the build
The page names its poster in `poster="./media/..."`. The existing scan matches only `href` and
`src`, so a check built on it passes a misspelt or absent poster. Say that the check covers
`src`, `poster` and Markdown links under `media/`, and add the poster case to the unit tests.

<!-- fr:journal kind=finding scope=spec id=first-review-3 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### first-review-3 · finding [open] (reviewer: in scope) · R4 says the site build copies and checks the binaries; the Design gives that to a separate command

Returned as s3 by SpecReviewer in the first attempt of this step, which was abandoned when the product tree changed.

check: consistency
target: spec
evidence: spec R4, R5, R6 against "Fetching" and "Building"; scripts/build-site.py `build()`; docs/docs-currency.md, "Write a page that builds" (the preview command)
scope: the spec contradicts itself about which command fails and what a local build contains
In the Design, `build-site.py` checks names and copies captions, and only `site_media.py fetch`
downloads and hashes. So `build-site.py` alone exits 0 with no video in the output, although
R4 says a missing asset fails the build and R6 says a local build plays its own copy.
Either define "the build" as both commands and give the two-command local sequence, or have
`build-site.py` report that the media is not there yet.

<!-- fr:journal kind=finding scope=spec id=first-review-4 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### first-review-4 · finding [open] (reviewer: in scope) · The author documentation is missing from the design, and docs currency will require it

Returned as s4 by SpecReviewer in the first attempt of this step, which was abandoned when the product tree changed.

check: codebase
target: spec
evidence: docs/docs-currency.md:9-16 (`covers:` holds scripts/build-site.py, scripts/site/** and .github/workflows/pages.yml); docs/merge-protection.md:18 (covers .github/workflows/ci.yml); .github/workflows/ci.yml `docs-check`
scope: this change alters every one of those covered paths
`docs/docs-currency.md` is the page that tells authors how the site is built, how to add
pictures and how to preview. It needs the `./media/` route, the manifest, the fetch and publish
commands and the captions directory, or later videos cannot "reuse the path". The Design shape
omits it. `docs/merge-protection.md` also needs an edit or a stamp, because `ci.yml` changes.
Add both, and add `scripts/site_media.py` to the `covers:` of docs-currency.md.

<!-- fr:journal kind=finding scope=spec id=first-review-5 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### first-review-5 · finding [open] (reviewer: in scope) · Nobody is assigned to create the release and upload the assets before the merge

Returned as s5 by SpecReviewer in the first attempt of this step, which was abandoned when the product tree changed.

check: consistency
target: spec
evidence: spec "Release", "Fetching" (`publish` "uploads the assets"; "a person runs it, never CI"), "Building", and Test Plan pre-merge step 1
scope: the pre-merge proof and a green site-build both depend on this step
"Created with `--latest=false`" names no actor or command, and `publish` is described only as
uploading, which fails when the release does not exist. The PR's `site-build` stays red and
`explainer-video-plays` cannot be proven until both have happened. Say whether `publish`
creates the release when it is absent, and who runs it at what point before merge. If the
operator runs it, carry it as a pre-merge op in the plan's `ops.yaml`.

<!-- fr:journal kind=finding scope=spec id=first-review-6 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### first-review-6 · finding [open] (reviewer: in scope) · "The release tooling reads `v` tags, so neither sees it" is not true of fr's latest-release readers

Returned as s6 by SpecReviewer in the first attempt of this step, which was abandoned when the product tree changed.

check: codebase
target: spec
evidence: spec "Release"; packages/fr/src/fr/real_ghclient.py:1080-1083 (`repos/{repo}/releases/latest`); packages/fr/src/fr/cloud.py:129-135; packages/fr/src/fr/commands/triage_drive_cmd.py:193-200
scope: the spec's safety argument for the new release rests on this claim
Two readers ask GitHub for the latest release and do not filter on `v`: the cloud doctor and
the triage driver, which can reinstall fr from the answer. Only the `--latest=false` flag
protects them, so one creation without it would hand them `site-media` as an fr version.
Correct the sentence. Also consider creating the release with `--prerelease`: GitHub never
serves a prerelease as the latest one, so the protection would not rest on that flag.

<!-- fr:journal kind=finding scope=spec id=first-review-7 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### first-review-7 · finding [open] (reviewer: in scope) · R8's make sequence has undeclared inputs and no check

Returned as s7 by SpecReviewer in the first attempt of this step, which was abandoned when the product tree changed.

check: consistency
target: spec
evidence: spec R8, "Where things live", Test Plan; scripts/site/videos/01-fr-goal/.gitignore (ignores `assets/`); index.html:6 and :9-12; voice.py:1-10
scope: R8 is a requirement of this change and the design does not yet meet it
The spec says the make step copies the pictures, but the film also loads four font files from
the ignored `assets/fonts/`. They are not in this repository: files with the same names are in
blog-craft's `shared/fonts/broadsheet` directory. The voice also needs kokoro-onnx, soundfile
and downloaded model files, and `index.html` loads GSAP from a CDN. No step says how the VTT
timings or the poster are produced. Name the make command or notes file, every input and its
source, and the caption and poster steps. Add a check that a clean checkout can run it.

<!-- fr:journal kind=finding scope=spec id=first-review-8 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### first-review-8 · finding [open] (reviewer: in scope) · The row says nothing is downloaded before play, but R1 loads a poster, and the Test Plan checks neither

Returned as s8 by SpecReviewer in the first attempt of this step, which was abandoned when the product tree changed.

check: consistency
target: spec
evidence: spec R1; acceptance.yaml `explainer-video-plays` (acceptance text; `visual.states` poster and phone-width); Test Plan pre-merge step 1
scope: the acceptance row is false as worded, and part of R1 is untested
R1 promises only that the video file is not fetched, while the row says "nothing is downloaded",
and the browser does download the poster on page load. Reword the row to say the video file.
The pre-merge step covers play, seek and captions only. Add the poster, the phone width, no
autoplay, and no request for the MP4 before play is pressed.

<!-- fr:journal kind=finding scope=spec id=first-review-9 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### first-review-9 · finding [open] (reviewer: in scope) · The local seek proof needs a server that answers range requests

Returned as s9 by SpecReviewer in the first attempt of this step, which was abandoned when the product tree changed.

check: consistency
target: spec
evidence: spec Test Plan pre-merge step 1 ("serve it over HTTP ... seek past the middle")
scope: the pre-merge proof can fail or mislead with the most obvious server
[INFERENCE, not run] Python's `http.server` ignores `Range` headers, and Chromium then may not
seek, or may jump back to the start. A correct page would fail the check. Name a server that
answers 206, or state the requirement in the step.

<!-- fr:journal kind=finding scope=spec id=first-review-10 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### first-review-10 · finding [open] (reviewer: in scope) · "The reader approves the storyboard" names the wrong person

Returned as s10 by SpecReviewer in the first attempt of this step, which was abandoned when the product tree changed.

check: decisions
target: spec
evidence: decision d-storyboard ("The operator reviews the script and scene sketches before animation"); spec "The film", last sentence; R1 and R7 use "reader" for the site visitor
scope: the spec misstates a recorded decision
Everywhere else "the reader" is the person visiting the page. Write "the operator", and record
the approval already given in the journal. The review itself is not pending.

<!-- fr:journal kind=finding scope=spec id=first-review-11 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### first-review-11 · finding [open] (reviewer: in scope) · R3's promise that older commits still build needs a rule that assets are never deleted or replaced

Returned as s11 by SpecReviewer in the first attempt of this step, which was abandoned when the product tree changed.

check: consistency
target: spec
evidence: spec R3 and "Release"; scripts/setup-release-app.sh:161-162 (`protect release tags` covers `refs/tags/v*` only)
scope: R3 states a guarantee that nothing in the design keeps
Hash-named assets help only while the old ones stay on the release. The spec itself notes that
the ruleset does not cover this tag, and gives no retention rule. A deleted current asset would
also stop every later deploy, the daily one included. State that assets are only ever added,
and that `publish` refuses to overwrite one (no `--clobber`).

<!-- fr:journal kind=review scope=spec id=spec-review-first created=2026-12-25T20:16:12+00:00 -->
### spec-review-first · review · first independent spec review (SpecReviewer): 11 findings

All 11 findings are in scope and none asks for a redesign. The main ones are the deploy trigger
(s1), the poster check (s2), what "the build" means (s3) and the unassigned upload (s5).
Decisions d-telling, d-voice, d-length, d-verification and d-open-notes are honoured.
d-storyboard is honoured in substance but misworded (s10).
Nothing was run: this was a read-only review. GitHub's published limits, the live rulesets and
the release state were not checked.
verified:
- scripts/build-site.py:1 — exists; `_SITE_ROUTE` treats `./acceptance/` as a site route, as the spec says
- scripts/build-site.py `_illustrate` — an illustration marker must directly precede an h2 or h3, so the player goes above it
- scripts/build-site.py `build()` — refuses before writing any page and copies only the illustrations in use, so film sources do not reach the site
- .github/workflows/pages.yml:86-88 — "Build site from sources" writes `_site`; the upload step follows it
- .github/workflows/ci.yml:563-582 — `site-build` builds `_site`; `ci-ok` needs it (ci.yml:603-606)
- .github/workflows/ci.yml:565 — `site-build` runs in every lane but landed, deferred and reused, so a ready PR with a missing asset is red
- scripts/site/article.css:1 — exists; loaded on article pages only
- docs/explainers/01-fr-goal.md:33-35 — the first illustration marker sits above the first section
- docs/explainers/01-fr-goal.md:1013-1015, 1205-1209 — the test-first and draft pull request claims in the film
- docs/explainers/01-fr-goal.md:78-82 — the claim that a run can be picked up after the chat ends
- scripts/setup-release-app.sh:161 and docs/merge-protection.md:48 — `protect release tags` covers `refs/tags/v*`
- scripts/bootstrap.sh:131-132 — the install channels filter on `v<version>` tags, so `site-media` is ignored
- packages/fr/src/fr/triage/release_facts.py:55 — reads `refs/tags/v*`
- fr-config:.fr/docs.yaml — selects docs/explainers/*.md, docs/*.md and docs/reference/*.md; `must_cover` names skills only
- scripts/check-change-fragment.py:49-78 — no path in the Design shape requires a change fragment
- scripts/site/illustrations/ — all eight pictures in the film's `assets/art/` have a source of the same name there
- scripts/site/videos/01-fr-goal/index.html — 1920x1080, 91 seconds, consistent with R7
- spec "Verification" and acceptance.yaml — the three row ids and their verify levels agree; the heading is exactly `## Test Plan`

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The captions cannot be timed from script.json and voice.json alone

check: consistency
target: spec
evidence: spec "Making it" (`captions`: "from `script.json` and `voice.json` alone"; `voice` "writes the durations and pauses to `voice.json`"); scripts/site/videos/01-fr-goal/index.html:38-49; scripts/site/videos/01-fr-goal/voice.json; scripts/site/videos/01-fr-goal/voice.py:43-44
scope: introduced by this change (the fix for s7); followed as written, it gives wrong captions
A VTT cue needs a time on the film's clock. The two named inputs hold the text and the length
of each spoken line. The spoken lines add up to about 57 s and the film lasts 91 s. The shot
starts are only in `index.html` (`data-start` 0, 7, 14.5, 23, ...), and no file yet records
when a voice line starts inside its shot. Pauses found inside a line do not supply either.
Cues built by adding up the lengths would drift by up to half a minute. The planned unit test
would still pass, because it only compares the file with the same command's output.
Name the source of each line's start: `captions` can read the voice clips' starts from
`index.html`, or one committed timing file can feed both the film and the captions. Have the
unit test check that every cue lies inside its shot.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-25T20:16:12+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · The explainers-currency rule would still say ./acceptance/ is the only site route

check: codebase
target: spec
evidence: spec "Building" (`./media/` becomes a site route) and "Documentation"; .claude/rules/explainers-currency.md:78, :75 and :120-133; .opencode/instructions/explainers-currency.md:78; scripts/sync-opencode.py:67
scope: this change makes a sentence of the repo's own authoring rule false
The rule that agents load when they edit an explainer says "`./acceptance/` is the one site
route a page may name directly". It also lists what fails the build and gives the local
preview command. The spec updates `docs/docs-currency.md` only, so the rule would forbid the
player this feature adds and would not mention `--media-from` or the media refusals.
`docs-check` does not catch this: `docs-currency.md` covers the rule file, not the reverse.
Add the rule to Documentation and the Design shape, with its OpenCode mirror regenerated by
`scripts/sync-opencode.py`.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-25T20:16:12+00:00 -->
### spec-review · review · independent spec review: 2 findings

This is the second review, of the corrected spec. Both findings are in scope and neither asks
for a redesign. The fixes for s1 to s11 are in the spec, apart from the row wording of s8,
which is known to be pending. Only the s7 fix brings a new problem (s12).
The recorded decisions d-telling, d-voice, d-length, d-storyboard, d-verification and
d-open-notes are honoured. The storyboard approval was taken as given.
Note, not a finding: the manifest holds no file sizes, so the budget check (R5) has to get
them from the release or from the files.
Nothing was run. GitHub's limits, the live rulesets and the release state were not checked.
verified:
- scripts/build-site.py:60 — `_SITE_ROUTE` knows `acceptance/` only, so `./media/` is a real change
- scripts/build-site.py `_RAW_ATTR` — matches `href` and `src` only; R4 and Building now name `poster` too (s2)
- scripts/build-site.py `build()` — refuses before it writes a page, which fits filling `<out>/media` first (s3)
- scripts/build-site.py `_illustrate` — a marker must precede an h2 or h3, so the player goes above it
- .github/workflows/pages.yml:11-20 — the path filter lacks `scripts/site_media.py`; the spec adds it (s1)
- tests/unit/test_pages_workflow.py:43-55 — pins that path set exactly
- .github/workflows/pages.yml:86-88 and .github/workflows/ci.yml:582 — both run the same build command, so neither command changes
- .github/workflows/ci.yml:563-582 — `site-build` exists; `ci-ok` needs it
- scripts/site/article.css:1 — exists, and the build adds it to article pages only
- docs/explainers/01-fr-goal.md:33-35 — the first illustration marker precedes the first section
- docs/explainers/01-fr-goal.md:10-11, 71-72, 80-82, 1013, 1207-1208 — question round, separate workspace, resuming, failing test first and the draft pull request, as the film says
- docs/docs-currency.md:9-16 — covers build-site.py, scripts/site/** and pages.yml; the spec adds the new script (s4)
- docs/docs-currency.md:302-405 — the site-building guide the spec extends
- packages/fr/src/fr/real_ghclient.py:1080-1091 — `latest_release` reads `releases/latest` with no `v` filter (s6)
- packages/fr/src/fr/cloud.py:129-135 and packages/fr/src/fr/commands/triage_drive_cmd.py:199 — the two callers the spec names
- packages/fr/src/fr/triage/release_facts.py:52-60, scripts/release_check.py:157-165 and scripts/bootstrap.sh:130 — ignore a tag named `site-media`
- scripts/setup-release-app.sh:161 — `protect release tags` covers `refs/tags/v*` only
- .github/workflows/ — no workflow is triggered by a tag or a release, so `site-media` starts none
- scripts/site/illustrations/ — holds a source for all eight paintings the scenes name
- scripts/site/videos/01-fr-goal/index.html:6 and package.json — GSAP 3.15.0 and HyperFrames 0.10.72 are pinned
- scripts/site/videos/01-fr-goal/index.html:9-12 — the four font files the `assets` step must supply; IBM Plex Mono is bundled with HyperFrames
- scripts/site/videos/01-fr-goal/.gitignore — keeps copied and generated files out of git
- spec "Verification", Test Plan and acceptance.yaml — the three row ids and their verify levels agree; the heading is exactly `## Test Plan`; the Test Plan covers poster, phone width, no MP4 request and a 206 server (s8, s9)
- spec R3, R8, "Release", "The film" and "Making it" — hold the fixes for s5, s7, s10 and s11

<!-- fr:journal kind=decision scope=spec id=d-storyboard-approved created=2026-12-25T20:16:12+00:00 -->
### d-storyboard-approved · decision · The operator approved the script and the storyboard

Shown the twelve shots, the script and the narration, and asked to name a shot to change or say "go", the operator said "go". They named no other voice, so `af_heart` stays.

<!-- fr:journal kind=decision scope=spec id=d-one-build-command created=2026-12-25T20:16:12+00:00 -->
### d-one-build-command · decision · The site build fetches the media itself

The spec first gave the copy to a second command beside `build-site.py`. One command keeps CI, the deploy and a local preview the same, and leaves `ci.yml` alone. The price is that a build needs the release to answer; `--media-from` covers work before an upload.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-25T20:16:12+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · the fetch must fail closed on network, hash, size and manifest errors

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2026-12-25T20:16:12+00:00 lens=docs-accuracy step=spec-review -->
### lens-docs-accuracy-1 · lens · the change adds an author workflow and a film that makes claims about fr-goal

<!-- fr:journal kind=finding scope=spec id=first-review-1-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=first-review-1 -->
### first-review-1-resolved · finding [fixed] · resolves first-review-1: A change to scripts/site_media.py would not redeploy the site

`scripts/site_media.py` joins the `paths:` filter of `pages.yml` and the test that pins it (Building, Design shape).

<!-- fr:journal kind=finding scope=spec id=first-review-2-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=first-review-2 -->
### first-review-2-resolved · finding [fixed] · resolves first-review-2: The unknown-media check would miss `poster=`, which the builder's attribute scan does not read

R4 and Building name `src`, `poster` and Markdown links; the unit test names each.

<!-- fr:journal kind=finding scope=spec id=first-review-3-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=first-review-3 -->
### first-review-3-resolved · finding [fixed] · resolves first-review-3: R4 says the site build copies and checks the binaries; the Design gives that to a separate command

`build-site.py` is the one build: it fills and checks `<out>/media` itself, before writing a page. R4 and R6 now hold for a local build too.

<!-- fr:journal kind=finding scope=spec id=first-review-4-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=first-review-4 -->
### first-review-4-resolved · finding [fixed] · resolves first-review-4: The author documentation is missing from the design, and docs currency will require it

`docs/docs-currency.md` is in the design and covers the new script. `ci.yml` no longer changes (s3), so `merge-protection.md` owes nothing.

<!-- fr:journal kind=finding scope=spec id=first-review-5-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=first-review-5 -->
### first-review-5-resolved · finding [fixed] · resolves first-review-5: Nobody is assigned to create the release and upload the assets before the merge

`publish` creates the release when it is absent; the run publishes after rendering and before pushing the page and manifest that name the film.

<!-- fr:journal kind=finding scope=spec id=first-review-6-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=first-review-6 -->
### first-review-6-resolved · finding [fixed] · resolves first-review-6: "The release tooling reads `v` tags, so neither sees it" is not true of fr's latest-release readers

Sentence corrected, naming the two `releases/latest` readers. The release is a prerelease as well as `--latest=false`.

<!-- fr:journal kind=finding scope=spec id=first-review-7-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=first-review-7 -->
### first-review-7-resolved · finding [fixed] · resolves first-review-7: R8's make sequence has undeclared inputs and no check

`make.py` and its README are the one sequence, with every input and its source, captions and poster included. Unit tests hold what a clean checkout can check.

<!-- fr:journal kind=finding scope=spec id=first-review-8-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=first-review-8 -->
### first-review-8-resolved · finding [fixed] · resolves first-review-8: The row says nothing is downloaded before play, but R1 loads a poster, and the Test Plan checks neither

The row now says the video file is not fetched; the Test Plan covers poster, phone width, no autoplay and no MP4 request.

<!-- fr:journal kind=finding scope=spec id=first-review-9-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=first-review-9 -->
### first-review-9-resolved · finding [fixed] · resolves first-review-9: The local seek proof needs a server that answers range requests

The Test Plan step asks for a server that answers range requests with 206.

<!-- fr:journal kind=finding scope=spec id=first-review-10-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=first-review-10 -->
### first-review-10-resolved · finding [fixed] · resolves first-review-10: "The reader approves the storyboard" names the wrong person

Says the operator, and the approval is recorded as d-storyboard-approved.

<!-- fr:journal kind=finding scope=spec id=first-review-11-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=first-review-11 -->
### first-review-11-resolved · finding [fixed] · resolves first-review-11: R3's promise that older commits still build needs a rule that assets are never deleted or replaced

R3 and Release: assets are only added; `publish` never overwrites or deletes.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The captions cannot be timed from script.json and voice.json alone

`index.html` is named as the one clock: `captions` reads each voice clip's start there. The unit test checks that every clip and cue lies inside its shot.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-25T20:16:12+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: The explainers-currency rule would still say ./acceptance/ is the only site route

The rule and its generated mirror are in Documentation and the Design shape.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-25T20:16:35+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  explainer-video-live: tester
  explainer-video-plays: none
  site-media-fail-closed: none
row_kinds:
  explainer-video-live: live
  explainer-video-plays: none
  site-media-fail-closed: none
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-explainer-video-pilot--explainer-video-pilot-p2 created=2026-12-25T20:18:50+00:00 -->
### phase-split-2026-12-explainer-video-pilot--explainer-video-pilot-p2 · decision · ask: the film and its page are an ask of their own, on top of a site build that carries media

Phase 1 is code that fails closed and is reviewed as code. Phase 2 is a film, reviewed by watching it.

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-explainer-video-pilot--explainer-video-pilot-p2 created=2026-12-25T20:19:03+00:00 -->
### tier-2026-12-explainer-video-pilot--explainer-video-pilot-p2 · decision · the motion of twelve shots is design judgement that the storyboard leaves open
