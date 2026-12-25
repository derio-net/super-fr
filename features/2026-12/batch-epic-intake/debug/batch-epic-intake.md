<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-epic-intake--batch-epic-intake

<!-- fr:journal kind=repro scope=debug id=repro-status-date created=2026-12-25T00:21:02+00:00 -->
### repro-status-date · repro · An impossible date in one run cursor escapes the epic status handler

yaml.safe_load("created: 2026-13-45") raises a plain ValueError (month must be in 1..12). epic/status.py _run_specs catches yaml.YAMLError, OSError and UnicodeError only.

<!-- fr:journal kind=repro scope=debug id=repro-status-owner created=2026-12-25T00:21:16+00:00 -->
### repro-status-owner · repro · A run whose spec another feature owns hides every row

On main at bbf7c89b, `fr epic status event-driven-a-la-carte --offline` in this repo exits 2 and prints no table: the run of 2026-11-acceptance-fragments recorded a spec that 2026-11-repo-feature-settings owns.

<!-- fr:journal kind=ruled-out scope=debug id=one-shared-cause created=2026-12-25T00:21:29+00:00 -->
### one-shared-cause · ruled-out · The three members do not share one root cause

They share the epic area, not a cause: an identity never resolved at intake (#2170), a supported setup never written or tested (#2171), and reads in epic status that do not contain their own failures (#2172, two sites).

<!-- fr:journal kind=root-cause scope=debug id=root-causes created=2026-12-25T00:21:40+00:00 -->
### root-causes · root-cause · Three independent root causes, one with two sites

#2170: nothing maps an issue number to a chart row. fr-goal and fr-brainstorming run `fr epic check <slug> --ready S<n>` only when the request already names the slug and S id, and `fr run start --issue` (epic/guards.py run_issue_refusal) refuses a parent issue but never looks for the issue among the charts sub-features. So a blocked child starts as an ordinary feature.

#2171: epic/ready.py is right to answer unknown for an issue it cannot read, but neither docs/epics.md nor fr-wayfinding says which chart setup works under stealth or how to recover, and only a unit rule covers it.

#2172: _run_specs in epic/status.py (a) does not catch the plain ValueError PyYAML raises for an impossible date, and (b) resolves a run spec with layout.emitted(spec, feature=<the runs feature>), which refuses a spec another feature owns; nothing catches that refusal, so one run hides every row.

<!-- fr:journal kind=decision scope=debug id=scope-and-intake created=2026-12-25T00:41:17+00:00 decided_by=operator -->
### scope-and-intake · decision · All three causes in one PR; #2170 gets a lookup command and a refusal in fr run start --issue

Asked once, at the batch stop for more than one root cause, in a three-question form. The operator chose:
1. Scope: All three in this one PR.
2. How #2170 recognises an epic child: Lookup command plus refusal in fr run start --issue.
3. Manual steps: Nothing before merge or after landing.

<!-- fr:journal kind=discovery scope=debug id=old-root-spec created=2026-12-25T00:58:54+00:00 -->
### old-root-spec · discovery · A spec recorded under the old artifact root resolved to a path below spec.md

Found by running the fix on this repo. CleanLayout.emitted reads an old-root name (docs/superpowers/...) through id_of_rel but stripped the prefix of the new root from it, so it returned `spec.md/docs/superpowers/...`. Such a run could never match a row, and it is the form #2172's second case names. Fixed where it is made, in clean_layout.py, one line; the status test covers the old root, the new root and a `features/...` path.

<!-- fr:journal kind=discovery scope=debug id=fix-2170 created=2026-12-25T00:58:54+00:00 -->
### fix-2170 · discovery · Fix for #2170: fr epic child, and fr run start --issue refuses a child that is not ready

epic/intake.py looks an issue up in every live chart as it landed (default branch under repo, placement branch under quiet and stealth). It answers a child, no child, or refuses: two rows, an unreadable chart, a parent issue, another repository. fr run start --issue makes the same lookup before a workspace is made and again inside it, since a stealth or freshly cut workspace may hold another chart. fr-goal, fr-brainstorming and fr-wayfinding run it before any question.
Tests, failing first: tests/unit/test_epic_intake.py (blocked child, ready child, plain issue, same number in another repo, ambiguous and unreadable charts, the printed line carried into a spec that epic status then finds).

<!-- fr:journal kind=discovery scope=debug id=fix-2171 created=2026-12-25T00:58:54+00:00 -->
### fix-2171 · discovery · Fix for #2171: two supported stealth setups and a way out, documented and tested

ready.py is unchanged: an issue it cannot read stays unknown. docs/epics.md gives two setups (local proof: the needed child's Issue cell empty; issue proof: no parent issue, checked online) and the recovery from `cannot read #n`. tests/unit/test_epic_root_verbs.py tests parent and child references separately, walks the recovery, and asserts the tracking location is never shown. These tests passed before the fix: the gap was the guide.

<!-- fr:journal kind=discovery scope=debug id=fix-2172 created=2026-12-25T00:58:54+00:00 -->
### fix-2172 · discovery · Fix for #2172: a run that cannot be read or resolved is named, every row is printed

status.py reports whatever reading or parsing one cursor raises, and resolves a recorded spec through the feature that owns it. A spec no feature holds is named in the same list. The same impossible date in a spec's or a chart's front matter no longer gives a traceback. On this repo `fr epic status event-driven-a-la-carte --offline` went from exit 2 with no table to four rows and no unreadable run.

<!-- fr:journal kind=discovery scope=debug id=clean-index-flake created=2026-12-25T00:58:54+00:00 -->
### clean-index-flake · discovery · An existing timing flake in test_clean_layout_index.py, not touched here

test_a_checkout_read_again_opens_only_the_files_that_changed failed 1 run in 5 in the container: it rewrites a file with the same size within the filesystem's mtime resolution. Unrelated to this change.

<!-- fr:journal kind=review scope=debug id=review-final-head created=2026-12-25T01:57:43+00:00 -->
### review-final-head · review · Independent review of the final head: no findings

EpicIntakeLastReview read the whole diff at 1af07feeca and raised nothing. Five earlier reviews raised 20 findings, all in scope and all fixed with tests; they are rework-1 to rework-20 here, because each fix reissued this step. Every reviewer agreed that no work remains before merge or after landing.

<!-- fr:journal kind=finding scope=debug id=rework-1 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-1 · finding [open] (reviewer: in scope) · Stealth intake read a stale tracking clone after the documented fetch, so a blocked child started

Raised by EpicIntakeReview.

<!-- fr:journal kind=finding scope=debug id=rework-2 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-2 · finding [open] (reviewer: in scope) · fr run start --issue from a base clone behind origin/main refused a ready child

Raised by EpicIntakeReview.

<!-- fr:journal kind=finding scope=debug id=rework-3 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-3 · finding [open] (reviewer: in scope) · Started work was missed when its spec was only at the fetched ref, and a duplicate run started

Raised by EpicIntakeReview.

<!-- fr:journal kind=finding scope=debug id=rework-4 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-4 · finding [open] (reviewer: in scope) · A spec with an impossible date was silently treated as naming no epic

Raised by EpicIntakeReview.

<!-- fr:journal kind=finding scope=debug id=rework-5 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-5 · finding [open] (reviewer: in scope) · Tracebacks for a non-UTF-8 chart and for deeply nested front matter

Raised by EpicIntakeReview.

<!-- fr:journal kind=finding scope=debug id=rework-6 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-6 · finding [open] (reviewer: in scope) · ArtifactView.epics() listed nested Markdown files as charts

Raised by EpicIntakeReview.

<!-- fr:journal kind=finding scope=debug id=rework-7 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-7 · finding [open] (reviewer: in scope) · The workspace check was untested, left an unmentioned workspace and printed its notice twice

Raised by EpicIntakeReview.

<!-- fr:journal kind=finding scope=debug id=rework-8 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-8 · finding [open] (reviewer: in scope) · fr run start --stealth from inside the stealth workspace skipped both checks

Raised by EpicIntakeRecheck.

<!-- fr:journal kind=finding scope=debug id=rework-9 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-9 · finding [open] (reviewer: in scope) · An unreadable spec of a closed-out feature blocked intake of every epic child

Raised by EpicIntakeRecheck.

<!-- fr:journal kind=finding scope=debug id=rework-10 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-10 · finding [open] (reviewer: in scope) · A stale checkout copy of a spec caused a false refusal

Raised by EpicIntakeRecheck.

<!-- fr:journal kind=finding scope=debug id=rework-11 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-11 · finding [open] (reviewer: in scope) · Two unmerged features on one child locked each other out

Raised by EpicIntakeRecheck.

<!-- fr:journal kind=finding scope=debug id=rework-12 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-12 · finding [open] (reviewer: in scope) · Three new guards had no test

Raised by EpicIntakeRecheck.

<!-- fr:journal kind=finding scope=debug id=rework-13 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-13 · finding [open] (reviewer: in scope) · A file kept beside a spec was taken as an unreadable live spec, so every child was refused

Raised by EpicIntakeFinalReview.

<!-- fr:journal kind=finding scope=debug id=rework-14 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-14 · finding [open] (reviewer: in scope) · An unlanded edit adding the epic key to a landed spec was ignored

Raised by EpicIntakeFinalReview.

<!-- fr:journal kind=finding scope=debug id=rework-15 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-15 · finding [open] (reviewer: in scope) · status.showUntrackedFiles=no hid a new uncommitted spec

Raised by EpicIntakeFinalReview.

<!-- fr:journal kind=finding scope=debug id=rework-16 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-16 · finding [open] (reviewer: in scope) · fr epic child printed a check without --offline under stealth with a parent issue

Raised by EpicIntakeFinalReview.

<!-- fr:journal kind=finding scope=debug id=rework-17 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-17 · finding [open] (reviewer: in scope) · An unlanded archive move counted as delivery

Raised by EpicIntakeClosingReview.

<!-- fr:journal kind=finding scope=debug id=rework-18 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-18 · finding [open] (reviewer: in scope) · An unrelated local edit revived a key the ref had removed

Raised by EpicIntakeClosingReview.

<!-- fr:journal kind=finding scope=debug id=rework-19 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-19 · finding [open] (reviewer: in scope) · A malformed epic key was neither named by status nor refused at intake

Raised by EpicIntakeClosingReview.

<!-- fr:journal kind=finding scope=debug id=rework-20 created=2026-12-25T01:57:43+00:00 state=open review_scope=in -->
### rework-20 · finding [open] (reviewer: in scope) · A malformed key the checkout added to a landed spec was dropped

Raised by EpicIntakeHeadReview.

<!-- fr:journal kind=finding scope=debug id=rework-1-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-1 -->
### rework-1-resolved · finding [fixed] · resolves rework-1: Stealth intake read a stale tracking clone after the documented fetch, so a blocked child started

Intake fetches the branch that holds the charts itself and refuses when it cannot; --no-fetch opts out. Commit a8c1ac5200.

<!-- fr:journal kind=finding scope=debug id=rework-2-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-2 -->
### rework-2-resolved · finding [fixed] · resolves rework-2: fr run start --issue from a base clone behind origin/main refused a ready child

Delivery evidence is read at the ref the chart is read at. Commit a8c1ac5200.

<!-- fr:journal kind=finding scope=debug id=rework-3-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-3 -->
### rework-3-resolved · finding [fixed] · resolves rework-3: Started work was missed when its spec was only at the fetched ref, and a duplicate run started

Specs at the ref are read too; a child another unmerged feature has started is refused under quiet and stealth. Commit a8c1ac5200.

<!-- fr:journal kind=finding scope=debug id=rework-4-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-4 -->
### rework-4-resolved · finding [fixed] · resolves rework-4: A spec with an impossible date was silently treated as naming no epic

epic status names the spec and the reason; intake refuses a live one. Commit a8c1ac5200.

<!-- fr:journal kind=finding scope=debug id=rework-5-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-5 -->
### rework-5-resolved · finding [fixed] · resolves rework-5: Tracebacks for a non-UTF-8 chart and for deeply nested front matter

Both are refused by name. Commit a8c1ac5200.

<!-- fr:journal kind=finding scope=debug id=rework-6-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-6 -->
### rework-6-resolved · finding [fixed] · resolves rework-6: ArtifactView.epics() listed nested Markdown files as charts

Only files directly in the epics directory are charts. Commit a8c1ac5200.

<!-- fr:journal kind=finding scope=debug id=rework-7-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-7 -->
### rework-7-resolved · finding [fixed] · resolves rework-7: The workspace check was untested, left an unmentioned workspace and printed its notice twice

It runs only when the placement differs from the base, names the kept workspace and prints once; tested from a quiet base clone and with --stealth. Commit a8c1ac5200.

<!-- fr:journal kind=finding scope=debug id=rework-8-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-8 -->
### rework-8-resolved · finding [fixed] · resolves rework-8: fr run start --stealth from inside the stealth workspace skipped both checks

The first check is deferred only when the checkout is not stealth itself. Commit 22881ebcf0.

<!-- fr:journal kind=finding scope=debug id=rework-9-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-9 -->
### rework-9-resolved · finding [fixed] · resolves rework-9: An unreadable spec of a closed-out feature blocked intake of every epic child

Its closed-out state is read from the merge records; it no longer blocks and is named when a needed child is not proved delivered. Commit 22881ebcf0.

<!-- fr:journal kind=finding scope=debug id=rework-10-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-10 -->
### rework-10-resolved · finding [fixed] · resolves rework-10: A stale checkout copy of a spec caused a false refusal

A copy that is only behind the ref adds nothing. Commit 22881ebcf0.

<!-- fr:journal kind=finding scope=debug id=rework-11-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-11 -->
### rework-11-resolved · finding [fixed] · resolves rework-11: Two unmerged features on one child locked each other out

A branch that already works on the child may go on; the notice names both. Commit 22881ebcf0.

<!-- fr:journal kind=finding scope=debug id=rework-12-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-12 -->
### rework-12-resolved · finding [fixed] · resolves rework-12: Three new guards had no test

Each has one. Commit 22881ebcf0.

<!-- fr:journal kind=finding scope=debug id=rework-13-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-13 -->
### rework-13-resolved · finding [fixed] · resolves rework-13: A file kept beside a spec was taken as an unreadable live spec, so every child was refused

Only top-level Markdown files of the specs directory are specs. Commit e40128a3ff.

<!-- fr:journal kind=finding scope=debug id=rework-14-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-14 -->
### rework-14-resolved · finding [fixed] · resolves rework-14: An unlanded edit adding the epic key to a landed spec was ignored

The checkout adds what it says of an epic, also on a landed spec. Commit e40128a3ff.

<!-- fr:journal kind=finding scope=debug id=rework-15-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-15 -->
### rework-15-resolved · finding [fixed] · resolves rework-15: status.showUntrackedFiles=no hid a new uncommitted spec

Intake no longer depends on git status: it compares the spec with the merge-base version. The test sets that configuration. Commit e40128a3ff.

<!-- fr:journal kind=finding scope=debug id=rework-16-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-16 -->
### rework-16-resolved · finding [fixed] · resolves rework-16: fr epic child printed a check without --offline under stealth with a parent issue

The printed check follows the same rule as fr run start. Commit e40128a3ff.

<!-- fr:journal kind=finding scope=debug id=rework-17-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-17 -->
### rework-17-resolved · finding [fixed] · resolves rework-17: An unlanded archive move counted as delivery

With a ref, only what landed proves a child delivered. Commit 0fe939528c.

<!-- fr:journal kind=finding scope=debug id=rework-18-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-18 -->
### rework-18-resolved · finding [fixed] · resolves rework-18: An unrelated local edit revived a key the ref had removed

The key is compared with its merge-base version, not the file. Commit 0fe939528c.

<!-- fr:journal kind=finding scope=debug id=rework-19-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-19 -->
### rework-19-resolved · finding [fixed] · resolves rework-19: A malformed epic key was neither named by status nor refused at intake

Status names it; intake refuses a live one. Commit 0fe939528c.

<!-- fr:journal kind=finding scope=debug id=rework-20-resolved created=2026-12-25T01:57:43+00:00 state=fixed resolves=rework-20 -->
### rework-20-resolved · finding [fixed] · resolves rework-20: A malformed key the checkout added to a landed spec was dropped

The name test is gone; the merge-base comparison alone decides. Commit 1af07feeca.

<!-- fr:journal kind=discovery scope=debug id=reopened-for-main created=2026-12-25T02:21:26+00:00 -->
### reopened-for-main · discovery · Reopened to shorten the guide's sentences and merge main; the causes and the followup are unchanged

CI's writing-standards check refused six sentences of docs/epics.md. They are shorter now, AGENTS.md names epic/intake.py, and origin/main (v11.5.4, batch gate-records) is merged without a conflict.

<!-- fr:journal kind=review scope=debug id=review-merged-head created=2026-12-25T02:25:57+00:00 -->
### review-merged-head · review · Independent review of the merged head: no findings

EpicIntakeWordingReview read the head 1cdbcdc36c and raised nothing. EpicIntakeMergedReview read the merge of origin/main and the shortened guide just before it, found the merge clean and raised two guide sentences, rework-21 and rework-22. Both agree that no work remains before merge or after landing.

<!-- fr:journal kind=finding scope=debug id=rework-21 created=2026-12-25T02:25:57+00:00 state=open review_scope=in -->
### rework-21 · finding [open] (reviewer: in scope) · The guide said status always prints every row, but an unparseable merged.yaml or closed.yaml refuses

Raised by EpicIntakeMergedReview.

<!-- fr:journal kind=finding scope=debug id=rework-22 created=2026-12-25T02:25:57+00:00 state=open review_scope=in -->
### rework-22 · finding [open] (reviewer: in scope) · The guide said fr epic child names a live spec's branch, which holds only under quiet and stealth

Raised by EpicIntakeMergedReview.

<!-- fr:journal kind=finding scope=debug id=rework-21-resolved created=2026-12-25T02:25:57+00:00 state=fixed resolves=rework-21 -->
### rework-21-resolved · finding [fixed] · resolves rework-21: The guide said status always prints every row, but an unparseable merged.yaml or closed.yaml refuses

The sentence names the cases in which every row still prints. Commit 1cdbcdc36c.

<!-- fr:journal kind=finding scope=debug id=rework-22-resolved created=2026-12-25T02:25:57+00:00 state=fixed resolves=rework-22 -->
### rework-22-resolved · finding [fixed] · resolves rework-22: The guide said fr epic child names a live spec's branch, which holds only under quiet and stealth

The sentence says under which placements and until when the branch is named. Commit 1cdbcdc36c.
