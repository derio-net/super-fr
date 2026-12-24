<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-reviewed-note-conflicts--reviewed-note-conflicts

<!-- fr:journal kind=discovery scope=plan id=stamps-batch-reader created=2026-12-24T17:09:41+00:00 phase=1 -->
### stamps-batch-reader · discovery · The stamp files are read through fr.artifacts.view's _ls and _cat_each (phase 1)

`fr.docs.load.stamps_at` imports `_ls` (one `ls-tree` per commit) and `_cat_each` (one
`cat-file --batch` for both commits) lazily, as `fr.config.space` already does, so no
import cycle arises. `ViewUnreachable` becomes a `DocsEnvError`. The git process count is
the same for 1 and 50 stamp files (test_docs_cmd.py).

<!-- fr:journal kind=discovery scope=plan id=stamps-unquoted-bad-date created=2026-12-24T17:09:41+00:00 phase=1 -->
### stamps-unquoted-bad-date · discovery · An unquoted impossible date is unreadable YAML, not a `reviewed` error (phase 1)

`load_foreign(text, StrictLoader)` turns the constructor's ValueError for an unquoted
`2026-02-30` into a `yaml.YAMLError`, so that file is a `bad-stamp` whose message says
"unreadable YAML: ValueError: day is out of range for month". A quoted one names
`reviewed`. A repeated page names the page through the loader's duplicate-key problem.

<!-- fr:journal kind=decision scope=plan id=status-json-reviewed-in created=2026-12-24T17:09:41+00:00 phase=1 -->
### status-json-reviewed-in · decision · `fr docs status --json` adds `reviewed_in` beside `reviewed` (phase 1)

`reviewed` stays the `<date> <note>` string (null with no stamp), so a reader of the old
shape keeps working; `reviewed_in` names the stamp file the latest stamp came from, or the
page itself for its own line. One function, `fr.docs.stamps.latest`, picks it for the text,
the JSON and the deliver digest.

<!-- fr:journal kind=decision scope=plan id=merge-base-span created=2026-12-24T17:09:41+00:00 phase=1 -->
### merge-base-span · decision · `fr.docs.load.Span` holds the merge base and HEAD, resolved once per evaluation (phase 1)

`changed_paths(root, span)` and `stamps_at(root, [span.merge_base, span.head])` read the
same two commits; `Outcome.merge_base` carries it to `docs_witness`, which no longer calls
`merge_base_of` a second time.

<!-- fr:journal kind=finding scope=plan id=ruff-ts-bundle-digest created=2026-12-24T17:09:41+00:00 phase=1 state=open review_scope=out -->
### ruff-ts-bundle-digest · finding [open] (reviewer: out of scope) · `ruff check .` fails on scripts/ts_bundle_digest.py line 2 (E501), on origin/main too (phase 1)

The docstring's first line is 101 characters. The file is untouched by this branch
(`git diff origin/main -- scripts/ts_bundle_digest.py` is empty); every file this branch
changed passes ruff check and ruff format --check.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-24T17:09:41+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a new pure module and one optional field: written once to the shape the tests ask, nothing duplicated to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-24T17:09:41+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the change deletes one front matter line per page and adds one assertion: no structure to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-24T17:09:41+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

text edits, regenerated mirrors and one entry in each of two denylists: no code shape to change

<!-- fr:journal kind=finding scope=plan id=a1-p1-r1 created=2026-12-24T18:18:03+00:00 phase=1 state=open review_scope=in -->
### a1-p1-r1 · finding [open] (reviewer: in scope) · The advised unquoted note loses everything after ` #`, so notes that name an issue are cut and can collide between parallel pull requests (phase 1)

Returned as p1-r1 by reviewer PhaseOneReview in attempt 1. Reproduced by the reviewer with two pull requests on one day. A `: ` in a note failed with no hint to quote it.

<!-- fr:journal kind=finding scope=plan id=a1-p1-r2 created=2026-12-24T18:18:03+00:00 phase=1 state=open review_scope=in -->
### a1-p1-r2 · finding [open] (reviewer: in scope) · An unreadable tracked stamp file gives exit 2 or a silent pass instead of bad-stamp (phase 1)

Returned as p1-r2 by reviewer PhaseOneReview in attempt 1. A file deleted but not staged, a dangling link and a submodule entry. R6 asks for bad-stamp in every mode.

<!-- fr:journal kind=finding scope=plan id=a1-p1-r3 created=2026-12-24T18:18:03+00:00 phase=1 state=open review_scope=in -->
### a1-p1-r3 · finding [open] (reviewer: in scope) · The printed stamp example is not valid YAML when the page path holds YAML's special characters (phase 1)

Returned as p1-r3 by reviewer PhaseOneReview in attempt 1. render.py printed the path as a plain key.

<!-- fr:journal kind=finding scope=plan id=a1-p1-r4 created=2026-12-24T18:18:03+00:00 phase=1 state=open review_scope=in -->
### a1-p1-r4 · finding [open] (reviewer: in scope) · Surrogates and line-breaking control characters pass the stamp parser (phase 1)

Returned as p1-r4 by reviewer PhaseOneReview in attempt 1. A surrogate crashed `fr docs status` or `fr docs check --base`.

<!-- fr:journal kind=finding scope=plan id=a1-p1-r5 created=2026-12-24T18:18:03+00:00 phase=1 state=open review_scope=in -->
### a1-p1-r5 · finding [open] (reviewer: in scope) · A stale page with only an untouched old stamp gets no explanation naming the file (phase 1)

Returned as p1-r5 by reviewer PhaseOneReview in attempt 1. R2, the Design shape and the guide say it does.

<!-- fr:journal kind=finding scope=plan id=a1-p1-r6 created=2026-12-24T18:18:03+00:00 phase=1 state=open review_scope=in -->
### a1-p1-r6 · finding [open] (reviewer: in scope) · The own_artifacts marker text in pyproject.toml omits .docs-reviews/ (phase 1)

Returned as p1-r6 by reviewer PhaseOneReview in attempt 1. tests/fr_scope.py and AGENTS.md list it.

<!-- fr:journal kind=review scope=plan id=review-phase-1 created=2026-12-24T18:18:03+00:00 phase=1 -->
### review-phase-1 · review · Attempt 1: six findings, all in scope, all fixed (phase 1)

Reviewer PhaseOneReview found no way for a stamp readable at the merge base to count again.
It raised p1-r1 to p1-r6 and suggested the security and docs-accuracy lenses, which the
feature already has. It declined to judge a stamp deleted from main and later restored (R2
defines new by the merge base alone).

<!-- fr:journal kind=finding scope=plan id=a2-p1-r7 created=2026-12-24T18:18:03+00:00 phase=1 state=open review_scope=in -->
### a2-p1-r7 · finding [open] (reviewer: in scope) · A plain note wrapped onto a line starting with # is silently cut and passes (phase 1)

Returned as p1-r7 by reviewer PhaseOneReviewTwo in attempt 2.

<!-- fr:journal kind=finding scope=plan id=a2-p1-r8 created=2026-12-24T18:18:03+00:00 phase=1 state=open review_scope=in -->
### a2-p1-r8 · finding [open] (reviewer: in scope) · A huge integer key in a stamp file crashes fr docs check and status (phase 1)

Returned as p1-r8 by reviewer PhaseOneReviewTwo in attempt 2.

<!-- fr:journal kind=finding scope=plan id=a2-p1-r9 created=2026-12-24T18:18:03+00:00 phase=1 state=open review_scope=in -->
### a2-p1-r9 · finding [open] (reviewer: in scope) · The comment guard copies the rest of the file for every plain text, so it is quadratic (phase 1)

Returned as p1-r9 by reviewer PhaseOneReviewTwo in attempt 2.

<!-- fr:journal kind=finding scope=plan id=a2-p1-r10 created=2026-12-24T18:18:03+00:00 phase=1 state=open review_scope=in -->
### a2-p1-r10 · finding [open] (reviewer: in scope) · The double-quotes advice is added to errors it cannot fix (phase 1)

Returned as p1-r10 by reviewer PhaseOneReviewTwo in attempt 2.

<!-- fr:journal kind=finding scope=plan id=a2-p1-r11 created=2026-12-24T18:18:03+00:00 phase=1 state=open review_scope=in -->
### a2-p1-r11 · finding [open] (reviewer: in scope) · For an old stamp in an edited old file the message advises a new note, which is refused again (phase 1)

Returned as p1-r11 by reviewer PhaseOneReviewTwo in attempt 2.

<!-- fr:journal kind=review scope=plan id=review-phase-1-final created=2026-12-24T18:18:03+00:00 phase=1 -->
### review-phase-1-final · review · Attempt 3 on the final tree: no findings (phase 1)

Each fix of a finding ends the review ticket, so the phase was reviewed three times by three independent reviewers: six findings, five findings, none. Reviewer PhaseOneReviewThree ran about 60 stamp texts through the parser and checked R1 to R12.

<!-- fr:journal kind=finding scope=plan id=a1-p1-r1-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=fixed resolves=a1-p1-r1 -->
### a1-p1-r1-resolved · finding [fixed] · resolves a1-p1-r1: The advised unquoted note loses everything after ` #`, so notes that name an issue are cut and can collide between parallel pull requests (phase 1)

The parser refuses a text cut off at ` #` and tells the author to quote; the output, guide and rule show the note in double quotes. Tested with `#2182` and `a: b` notes.

<!-- fr:journal kind=finding scope=plan id=a1-p1-r2-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=fixed resolves=a1-p1-r2 -->
### a1-p1-r2-resolved · finding [fixed] · resolves a1-p1-r2: An unreadable tracked stamp file gives exit 2 or a silent pass instead of bad-stamp (phase 1)

Both readers carry a link, a submodule entry or an unreadable file as a bad-stamp. Tested in all three modes and in status.

<!-- fr:journal kind=finding scope=plan id=a1-p1-r3-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=fixed resolves=a1-p1-r3 -->
### a1-p1-r3-resolved · finding [fixed] · resolves a1-p1-r3: The printed stamp example is not valid YAML when the page path holds YAML's special characters (phase 1)

The key is quoted when YAML would not read it back. Tested with four paths.

<!-- fr:journal kind=finding scope=plan id=a1-p1-r4-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=fixed resolves=a1-p1-r4 -->
### a1-p1-r4-resolved · finding [fixed] · resolves a1-p1-r4: Surrogates and line-breaking control characters pass the stamp parser (phase 1)

Page paths, notes, keys and file names with control characters or surrogates are a bad-stamp whose message prints. Tested.

<!-- fr:journal kind=finding scope=plan id=a1-p1-r5-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=fixed resolves=a1-p1-r5 -->
### a1-p1-r5-resolved · finding [fixed] · resolves a1-p1-r5: A stale page with only an untouched old stamp gets no explanation naming the file (phase 1)

The finding names the page's latest old stamp, one line only. Tested, and the guide says so.

<!-- fr:journal kind=finding scope=plan id=a1-p1-r6-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=fixed resolves=a1-p1-r6 -->
### a1-p1-r6-resolved · finding [fixed] · resolves a1-p1-r6: The own_artifacts marker text in pyproject.toml omits .docs-reviews/ (phase 1)

The marker text lists it.

<!-- fr:journal kind=finding scope=plan id=ruff-ts-bundle-digest-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=open resolves=ruff-ts-bundle-digest out_of_scope=true -->
### ruff-ts-bundle-digest-resolved · finding [out-of-scope] · resolves ruff-ts-bundle-digest: `ruff check .` fails on scripts/ts_bundle_digest.py line 2 (E501), on origin/main too (phase 1)

scripts/ts_bundle_digest.py is the same on origin/main, and CI lints packages/ and tests/ only.

<!-- fr:journal kind=finding scope=plan id=a2-p1-r7-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=fixed resolves=a2-p1-r7 -->
### a2-p1-r7-resolved · finding [fixed] · resolves a2-p1-r7: A plain note wrapped onto a line starting with # is silently cut and passes (phase 1)

The guard moved to the mapping and refuses a comment indented deeper than the note's key. Tested, with comments between entries still allowed.

<!-- fr:journal kind=finding scope=plan id=a2-p1-r8-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=fixed resolves=a2-p1-r8 -->
### a2-p1-r8-resolved · finding [fixed] · resolves a2-p1-r8: A huge integer key in a stamp file crashes fr docs check and status (phase 1)

A key that is no text is named by its type. Tested for a page key and a top-level key.

<!-- fr:journal kind=finding scope=plan id=a2-p1-r9-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=fixed resolves=a2-p1-r9 -->
### a2-p1-r9-resolved · finding [fixed] · resolves a2-p1-r9: The comment guard copies the rest of the file for every plain text, so it is quadratic (phase 1)

It matches at the text's own end. 860,000 characters now take 0.5 s, as the loader alone does.

<!-- fr:journal kind=finding scope=plan id=a2-p1-r10-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=fixed resolves=a2-p1-r10 -->
### a2-p1-r10-resolved · finding [fixed] · resolves a2-p1-r10: The double-quotes advice is added to errors it cannot fix (phase 1)

It is given for a cut text and for syntax errors only; a control character is named as such. Tested.

<!-- fr:journal kind=finding scope=plan id=a2-p1-r11-resolved created=2026-12-24T18:18:03+00:00 phase=1 state=fixed resolves=a2-p1-r11 -->
### a2-p1-r11-resolved · finding [fixed] · resolves a2-p1-r11: For an old stamp in an edited old file the message advises a new note, which is refused again (phase 1)

A stamp in a file already there is always told to use a new file. Tested.

<!-- fr:journal kind=decision scope=plan id=leftovers-phase created=2026-12-24T18:18:25+00:00 phase=2 -->
### leftovers-phase · decision · phase 2 carries the run's 1 leftover(s) (phase 2)

Phase 2 carries:

- plan/2026-12-batch-reviewed-note-conflicts--reviewed-note-conflicts/ruff-ts-bundle-digest

phase file digest: sha256:9f86921ca8ac6fca980887d82586d71a65b2f08a707af64d1727038a073e520d

<!-- fr:journal kind=finding scope=plan id=ruff-ts-bundle-digest-reopen-1 created=2026-12-24T18:18:25+00:00 phase=2 state=open resolves=ruff-ts-bundle-digest -->
### ruff-ts-bundle-digest-reopen-1 · finding [open] · resolves ruff-ts-bundle-digest: `ruff check .` fails on scripts/ts_bundle_digest.py line 2 (E501), on origin/main too (phase 2)

Reopened: carried to the leftovers phase 2, which fixes it.

<!-- fr:journal kind=finding scope=plan id=ruff-ts-bundle-digest-resolved-2 created=2026-12-24T18:21:40+00:00 phase=2 state=fixed resolves=ruff-ts-bundle-digest -->
### ruff-ts-bundle-digest-resolved-2 · finding [fixed] · resolves ruff-ts-bundle-digest: `ruff check .` fails on scripts/ts_bundle_digest.py line 2 (E501), on origin/main too (phase 2)

Wrapped the 101-character first docstring line of scripts/ts_bundle_digest.py: the summary line keeps its sentence and the spec reference (2026-12-15-omp-harness §C) moves to its own paragraph; nothing else in the file changed (commit 4063d02e6b). RED was `uv run ruff check scripts/ts_bundle_digest.py` failing with E501; GREEN is that command passing (and ruff format --check). The check itself is the pin: a line-length rule needs no test of its own, so no test file was added and CI's lint scope is unchanged. Nothing hashes this script's text (`git grep -n ts_bundle_digest`: build-ts.sh calls it, the two bundle tripwires import it; the digest covers package sources, not scripts/), and tests/unit/test_tripwire_{omp,opencode}_bundle.py pass (14).

<!-- fr:journal kind=review scope=plan id=review-phase-2 created=2026-12-24T18:22:55+00:00 phase=2 -->
### review-phase-2 · review · Independent review of phase 2: no findings (phase 2)

Reviewer PhaseTwoReview checked that only the docstring of scripts/ts_bundle_digest.py changed, that its meaning is kept, that ruff passes and that nothing hashes the script's text.

<!-- fr:journal kind=finding scope=plan id=a1-l-security-r1 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-security-r1 · finding [open] (reviewer: in scope) · The ` #` scan in _StampLoader reruns for every alias, so one valid 800 KB stamp file can hang fr docs check for minutes

Returned as l-security-r1 by LensSecurity in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-security-r2 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-security-r2 · finding [open] (reviewer: in scope) · Stamp blobs are read whole into memory before the size limit applies

Returned as l-security-r2 by LensSecurity in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-security-r3 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-security-r3 · finding [open] (reviewer: in scope) · The mixed-stamps message prints stamp file names unescaped, so a name can forge a GitHub Actions command

Returned as l-security-r3 by LensSecurity in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-docs-accuracy-r1 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · The guide never says a stamp must be committed before the check sees it

Returned as l-docs-accuracy-r1 by LensDocsAccuracy in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-docs-accuracy-r2 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · The guide's Limits still say the check proves the page was touched

Returned as l-docs-accuracy-r2 by LensDocsAccuracy in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-docs-accuracy-r3 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · docs/merge-protection.md says a dependency edit still needs its page

Returned as l-docs-accuracy-r3 by LensDocsAccuracy in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r1 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-tests-r1 · finding [open] (reviewer: in scope) · No test has main move on after the branch was cut

Returned as l-tests-r1 by LensTests in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r2 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-tests-r2 · finding [open] (reviewer: in scope) · The newness key is tested only through the note

Returned as l-tests-r2 by LensTests in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r3 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-tests-r3 · finding [open] (reviewer: in scope) · Every merge base in the tests holds at most one old stamp

Returned as l-tests-r3 by LensTests in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r4 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-tests-r4 · finding [open] (reviewer: in scope) · The deliver digest test passes with the added stamps removed from the digest

Returned as l-tests-r4 by LensTests in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r5 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-tests-r5 · finding [open] (reviewer: in scope) · No test catches a stale finding that shows another page's refused stamp or the page's own line

Returned as l-tests-r5 by LensTests in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r6 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-tests-r6 · finding [open] (reviewer: in scope) · The assertion for the -2 suffix advice matches the printed date

Returned as l-tests-r6 by LensTests in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r7 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-tests-r7 · finding [open] (reviewer: in scope) · The stamp readers have no test for a non-ASCII name, an executable file or invalid UTF-8

Returned as l-tests-r7 by LensTests in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r8 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-tests-r8 · finding [open] (reviewer: in scope) · An empty reviewed: line was a bad-page and is now accepted silently

Returned as l-tests-r8 by LensTests in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r9 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a1-l-tests-r9 · finding [open] (reviewer: in scope) · docs-review-stamps.sh never edits a page or writes a malformed stamp, though its row claims both

Returned as l-tests-r9 by LensTests in attempt 1.

<!-- fr:journal kind=finding scope=plan id=a2-l-security-r1 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a2-l-security-r1 · finding [open] (reviewer: in scope) · The alias scan memo is per mapping, so a 230 KB stamp file still costs 13 s

Returned as l-security-r1 by LensSecurityTwo in attempt 2.

<!-- fr:journal kind=finding scope=plan id=a2-l-docs-accuracy-r1 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a2-l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · AGENTS.md describes the stamp reads as they were before the size check

Returned as l-docs-accuracy-r1 by LensDocsAccuracyTwo in attempt 2.

<!-- fr:journal kind=finding scope=plan id=a2-l-tests-r1 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a2-l-tests-r1 · finding [open] (reviewer: in scope) · A check that wrongly counts a staged, uncommitted stamp passes every docs test

Returned as l-tests-r1 by LensTestsTwo in attempt 2.

<!-- fr:journal kind=finding scope=plan id=a2-l-tests-r2 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a2-l-tests-r2 · finding [open] (reviewer: in scope) · The refusal of a stamp file name with control characters has no test

Returned as l-tests-r2 by LensTestsTwo in attempt 2.

<!-- fr:journal kind=finding scope=plan id=a3-l-security-r1 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a3-l-security-r1 · finding [open] (reviewer: in scope) · About 12,000 colliding integer keys take 2.6 to 3.3 s to parse

Returned as l-security-r1 by LensSecurityThree in attempt 3.

<!-- fr:journal kind=finding scope=plan id=a4-l-security-r1 created=2026-12-24T19:25:00+00:00 state=open review_scope=in -->
### a4-l-security-r1 · finding [open] (reviewer: in scope) · A tagged mapping key passes the new key guard and crashes fr docs check

Returned as l-security-r1 by LensSecurityFour in attempt 4.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-24T19:25:00+00:00 state=open review_scope=out -->
### l-security-r1 · finding [open] (reviewer: out of scope) · `stale` and `uncovered` findings of fr docs check print changed file names unescaped

packages/fr/src/fr/docs/render.py:47 and check.py:83. A pull request author can put terminal escape codes in the output. Pass each name through `fr.docs.stamps.shown`, the `stale` message included.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-24T19:25:00+00:00 state=open review_scope=out -->
### l-docs-accuracy-r1 · finding [open] (reviewer: out of scope) · docs/docs-currency.md says a push that touches the docs config deploys the site

docs/docs-currency.md, "How this repo builds its site". `.fr/docs.yaml` is on fr-config, and pages.yml publishes a change to it only by its daily schedule, a manual run or the next deploying push. Drop "the config" from the sentence and say so.

<!-- fr:journal kind=review scope=plan id=lens-review-final created=2026-12-24T19:25:00+00:00 -->
### lens-review-final · review · Lens review of the final tree: nothing in scope, two older issues

Each fix of a finding ends the review ticket, so docs-accuracy, security and tests ran five times: 15, 4, 1, 1 and 0 findings in scope, all fixed. They ran a sixth time on the same tree, one dispatch per reviewer, because fr reads no reviewer id from an omp `task` call with several items; again nothing in scope. No round found an old stamp that counts. All 39 touched pages were read in full in the first two rounds. A cap on the total size of all stamp files was suggested and left out: each distinct file is bounded and visible in the diff.

<!-- fr:journal kind=finding scope=plan id=a1-l-security-r1-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-security-r1 -->
### a1-l-security-r1-resolved · finding [fixed] · resolves a1-l-security-r1: The ` #` scan in _StampLoader reruns for every alias, so one valid 800 KB stamp file can hang fr docs check for minutes

Each text is scanned once, however many aliases share it, and a stamp file is at most 256 KiB. The attack takes 0.2 s. Tested.

<!-- fr:journal kind=finding scope=plan id=a1-l-security-r2-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-security-r2 -->
### a1-l-security-r2-resolved · finding [fixed] · resolves a1-l-security-r2: Stamp blobs are read whole into memory before the size limit applies

Sizes are asked first; a file over 256 KiB is a bad-stamp and never read, and a blob under many names is read once. Tested in the check and in status.

<!-- fr:journal kind=finding scope=plan id=a1-l-security-r3-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-security-r3 -->
### a1-l-security-r3-resolved · finding [fixed] · resolves a1-l-security-r3: The mixed-stamps message prints stamp file names unescaped, so a name can forge a GitHub Actions command

Names are escaped. Tested with a newline and an escape code.

<!-- fr:journal kind=finding scope=plan id=a1-l-docs-accuracy-r1-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-docs-accuracy-r1 -->
### a1-l-docs-accuracy-r1-resolved · finding [fixed] · resolves a1-l-docs-accuracy-r1: The guide never says a stamp must be committed before the check sees it

The stamp section, the adoption steps and the check's own fix text say so.

<!-- fr:journal kind=finding scope=plan id=a1-l-docs-accuracy-r2-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-docs-accuracy-r2 -->
### a1-l-docs-accuracy-r2-resolved · finding [fixed] · resolves a1-l-docs-accuracy-r2: The guide's Limits still say the check proves the page was touched

It says someone edited the page or stamped it.

<!-- fr:journal kind=finding scope=plan id=a1-l-docs-accuracy-r3-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-docs-accuracy-r3 -->
### a1-l-docs-accuracy-r3-resolved · finding [fixed] · resolves a1-l-docs-accuracy-r3: docs/merge-protection.md says a dependency edit still needs its page

It says edited or stamped.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r1-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-tests-r1 -->
### a1-l-tests-r1-resolved · finding [fixed] · resolves a1-l-tests-r1: No test has main move on after the branch was cut

Added. Comparing with the base's tip now fails it.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r2-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-tests-r2 -->
### a1-l-tests-r2-resolved · finding [fixed] · resolves a1-l-tests-r2: The newness key is tested only through the note

Added a case for another day and one for another page. Both mutants fail.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r3-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-tests-r3 -->
### a1-l-tests-r3-resolved · finding [fixed] · resolves a1-l-tests-r3: Every merge base in the tests holds at most one old stamp

Added a copy of the second of two. The mutant fails.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r4-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-tests-r4 -->
### a1-l-tests-r4-resolved · finding [fixed] · resolves a1-l-tests-r4: The deliver digest test passes with the added stamps removed from the digest

A later stamp on main hides the new one from the listing, and a second test covers the listing alone. The mutant fails.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r5-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-tests-r5 -->
### a1-l-tests-r5-resolved · finding [fixed] · resolves a1-l-tests-r5: No test catches a stale finding that shows another page's refused stamp or the page's own line

Added. Both mutants fail.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r6-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-tests-r6 -->
### a1-l-tests-r6-resolved · finding [fixed] · resolves a1-l-tests-r6: The assertion for the -2 suffix advice matches the printed date

It asserts `suffix (-2)`. The mutant fails.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r7-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-tests-r7 -->
### a1-l-tests-r7-resolved · finding [fixed] · resolves a1-l-tests-r7: The stamp readers have no test for a non-ASCII name, an executable file or invalid UTF-8

Added all three. The mutants fail.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r8-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-tests-r8 -->
### a1-l-tests-r8-resolved · finding [fixed] · resolves a1-l-tests-r8: An empty reviewed: line was a bad-page and is now accepted silently

Only a missing key means no line. Tested.

<!-- fr:journal kind=finding scope=plan id=a1-l-tests-r9-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a1-l-tests-r9 -->
### a1-l-tests-r9-resolved · finding [fixed] · resolves a1-l-tests-r9: docs-review-stamps.sh never edits a page or writes a malformed stamp, though its row claims both

The scenario does both.

<!-- fr:journal kind=finding scope=plan id=a2-l-security-r1-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a2-l-security-r1 -->
### a2-l-security-r1-resolved · finding [fixed] · resolves a2-l-security-r1: The alias scan memo is per mapping, so a 230 KB stamp file still costs 13 s

The memo is kept for the whole file: 0.35 s. Tested.

<!-- fr:journal kind=finding scope=plan id=a2-l-docs-accuracy-r1-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a2-l-docs-accuracy-r1 -->
### a2-l-docs-accuracy-r1-resolved · finding [fixed] · resolves a2-l-docs-accuracy-r1: AGENTS.md describes the stamp reads as they were before the size check

Corrected.

<!-- fr:journal kind=finding scope=plan id=a2-l-tests-r1-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a2-l-tests-r1 -->
### a2-l-tests-r1-resolved · finding [fixed] · resolves a2-l-tests-r1: A check that wrongly counts a staged, uncommitted stamp passes every docs test

The test covers untracked and staged. The mutant fails.

<!-- fr:journal kind=finding scope=plan id=a2-l-tests-r2-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a2-l-tests-r2 -->
### a2-l-tests-r2-resolved · finding [fixed] · resolves a2-l-tests-r2: The refusal of a stamp file name with control characters has no test

Tested with good and malformed text. The mutant fails.

<!-- fr:journal kind=finding scope=plan id=a3-l-security-r1-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a3-l-security-r1 -->
### a3-l-security-r1-resolved · finding [fixed] · resolves a3-l-security-r1: About 12,000 colliding integer keys take 2.6 to 3.3 s to parse

A key that is no text is refused before anything is built: 0.2 s. Tested.

<!-- fr:journal kind=finding scope=plan id=a4-l-security-r1-resolved created=2026-12-24T19:25:00+00:00 state=fixed resolves=a4-l-security-r1 -->
### a4-l-security-r1-resolved · finding [fixed] · resolves a4-l-security-r1: A tagged mapping key passes the new key guard and crashes fr docs check

Every key must be a text scalar, judged as the mapping is composed. Tested, and 60,000 fuzzed files gave no crash. The earlier guard also broke the rule that only fr/yamlio.py overrides construct_mapping, which CI caught.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-24T19:25:00+00:00 state=open resolves=l-security-r1 out_of_scope=true -->
### l-security-r1-resolved · finding [out-of-scope] · resolves l-security-r1: `stale` and `uncovered` findings of fr docs check print changed file names unescaped

The merge base prints the same raw names; this change escapes the names it introduced.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-24T19:25:00+00:00 state=open resolves=l-docs-accuracy-r1 out_of_scope=true -->
### l-docs-accuracy-r1-resolved · finding [out-of-scope] · resolves l-docs-accuracy-r1: docs/docs-currency.md says a push that touches the docs config deploys the site

The sentence and the workflow are the same at the merge base.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved-2 created=2026-12-24T19:29:20+00:00 state=open resolves=l-security-r1 tracked_by=https://github.com/derio-net/super-fr/issues/2221 -->
### l-security-r1-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2221] · resolves l-security-r1: `stale` and `uncovered` findings of fr docs check print changed file names unescaped

Filed at deliver as https://github.com/derio-net/super-fr/issues/2221.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved-2 created=2026-12-24T19:29:20+00:00 state=open resolves=l-docs-accuracy-r1 tracked_by=https://github.com/derio-net/super-fr/issues/2222 -->
### l-docs-accuracy-r1-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2222] · resolves l-docs-accuracy-r1: docs/docs-currency.md says a push that touches the docs config deploys the site

Filed at deliver as https://github.com/derio-net/super-fr/issues/2222.
