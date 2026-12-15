<!-- fr:journal-schema=5 -->
# Journal: 2026-12-12-fr-branch-layout

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-12T21:01:23+00:00 input=true -->
### brief · discovery · The operator's brief and issue #2000

Operator's brief, 2026-12-12:

Design the clean layout of the quiet `fr` branch: derio-net/super-fr#2000 (read it with `fr triage issue show derio-net/super-fr#2000`; its comments hold the operator's decisions and the open questions). Context: super-fr itself moved to placement quiet on 2026-12-11 and that cut-over is finished; #1996, merged today, made every reader find a moved run's spec, plan and journals through `fr.run.held`, as a stopgap. Operator's decisions so far: the final state has no `moved__...` directories; this pass converts super-fr's existing `fr` branch and makes `fr placement move` write the clean structure from the start, here and in client repos; it lands before any other repo moves to quiet and before S4 (#1952) starts. The design itself is the operator's: ask, do not assume. Consider these in the same design, because the layout decides them: #1994, #1995, #2007, #1986, and the cross-root lookup and moved-owner rules that #1996 added. Also relevant to trust in that branch: #2006, #1954, #1971; say whether they belong here or stay separate. Constraints: every PR says "Part of #1934" and never uses a closing keyword on #1934; the wave driver and the merge queue stay stopped, so never start them or run `fr triage queue add`; the operator merges PRs by hand; never run `fr ops trust`, `fr ops attest` or `fr ops prove`. Other sessions may fix smaller quiet bugs in parallel, so keep this work to the layout.

derio-net/super-fr#2000, as read on 2026-12-12:

fr branch: make the layout intuitive (moved__ directories, one feature split in two)

Part of #1934.

The operator asked for another pass over the structure of the `fr` branch: they take issue with names like `features/moved__2026-12-09-quiet-cutover/` and want the layout to be much more intuitive. This issue records the request and what is there today. The design is still open and needs the operator's input (`/fr-brainstorming`).

## What is there today (2026-12-12, `fr` at ad20c4487)

- `features/` holds 610 directories in one flat list: 420 named `moved__…`, 151 `feat__…`, 35 `fix__…`, 4 others.
- `moved__` says how the directory was created (`fr placement move`), not what it holds. 248 of them are a dated spec slug and 163 are `moved__debug-…`, one directory for each old debug journal.
- One feature is often two directories. The move files a run's cursor, records and usage under its branch (`feat__x`) and its spec, plan, journals and acceptance rows under `moved__<spec slug>`. Of the 176 runs that name a spec, 175 have it in another directory.
- Finished and open features sit side by side. Only `merged.yaml` inside each tells them apart.
- A file sits deep: `features/<feature>/docs/fr/journals/plans/<slug>.md`, and `OWNER`, `BASE` and `HEADS` sit beside `docs/` with no explanation.

## Why it is more than looks

The split broke the cut-over's own DevOps gate twice, because readers look for a run's files beside its cursor:

- the gate found no plan for run `2026-12-07-cutover` (repaired by b3ca395cd);
- it found no spec, read the Test Plan as empty, and would have passed without its two live checks (repaired by ad20c4487).

`fr verification walk` also looks for a run only below the current branch's own feature directory.

## Questions for the pass

- What names a feature: its branch, its spec slug, or something the operator chooses?
- Should one feature always be one directory, with the split ones joined?
- Should open and finished features be separated, and should finished ones be grouped (by year, by epic)?
- Where do standalone debug journals go?
- Can the `docs/fr/…` nesting go, now that the branch holds nothing else?
- Is `ledger/` still needed as a separate tree beside a frozen feature?
- How do existing branches and repos already on quiet move to the new layout? This is an artifact-layout change, so it ships with its own migration.

comment by YiannisDermitzakis (MEMBER), 2026-12-12T19:22:03Z:
Operator's decision, 2026-12-12: this pass happens right after super-fr's own move and **before any other repo moves to quiet**. It converts super-fr's existing branch, and `fr placement move` then writes the clean layout from the start, here and in client repos. No `moved__…` directories in the final state.

super-fr's move is now finished (the DevOps gate of run `2026-12-07-cutover` closed out today).

Things from #1996 that this pass should settle rather than patch:

- Keep a run's spec, spec journal and acceptance rows beside the run. #1996 keeps only the plan and its journal there.
- 7 moved specs with gated rows have no single run that wrote them (4 have none, 3 have several: `2026-11-04-repo-feature-settings`, `2026-11-29-queue-overlap-authority`, `2026-11-29-run-state-ci-cost`). A walk of their rows can never count until each has an owner.
- The rule that finds the owner of a `moved__…` row (`moved_cursors`, `_moved_owner`) exists only for those directories and should go away with them.

comment by YiannisDermitzakis (MEMBER), 2026-12-12T20:47:44Z:
One more thing the new layout should settle: `fr closeout outcome --run` still refuses to record a new Test Plan outcome for a moved run, because the run's spec is in another feature root. `fr gate pass --walks owed` is the route until then. #1996 makes every reader find a moved run's spec, plan and journals (`fr.run.held`); once a run and its artifacts share one root again, that cross-root lookup can go.

<!-- fr:journal kind=decision scope=spec id=d-month-and-name created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-month-and-name · decision · A feature's directory is its month and its name, fixed when the run starts

The operator, 2026-12-12: option A (a fixed name, never moved by state), with only the month kept and no day: features/2026-12/quiet-cutover. The name is the branch without its type prefix. The operator also asked to check how epics, specs, plans, acceptance, runs and debug journals fit together, which the spec's sections A and D answer.

<!-- fr:journal kind=decision scope=spec id=d-files-by-role created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-files-by-role · decision · Inside a feature a file is named by its role; epics sit beside features

The operator, 2026-12-12: option A. No docs/fr/ nesting below a feature; an epic is epics/<name>/ and the spec's epic: key stays the link; a fix on its own is its own feature.

<!-- fr:journal kind=decision scope=spec id=d-feature-yaml created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-feature-yaml · decision · feature.yaml is a new registered artifact kind that replaces OWNER, BASE and HEADS

The operator, 2026-12-12: option A, after asking whether it exists only to bridge old and new. It does not: every feature has one. Only the formerly key is a bridge, and only converted features carry it.

<!-- fr:journal kind=decision scope=spec id=d-after-merge created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-after-merge · decision · What is recorded after a merge lives in the feature's own after-merge/ directory

The operator, 2026-12-12: option A, 'keep everything together and consistent'. The top-level ledger/ goes, and only after-merge/ changes once a feature has merged.

<!-- fr:journal kind=decision scope=spec id=d-one-directory-one-branch created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-one-directory-one-branch · decision · One directory is one branch, one PR and one merge; more branches mean an epic

The operator, 2026-12-12: option A; with epics there should be no new cases of one spec built by several branches. The historic ones get a spec key that only a conversion or a move writes.

<!-- fr:journal kind=decision scope=spec id=d-repo-directory created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-repo-directory · decision · What belongs to no feature goes to repo/, and the v1 archive plans are kept

The operator, 2026-12-12: option B. repo/old-plans/ keeps the .v1-archive plans, and the legacy acceptance file is named legacy-acceptance.yaml.

<!-- fr:journal kind=decision scope=spec id=d-one-switch created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-one-switch · decision · One clean switch: fr reads one quiet layout, and the new fr refuses to write to an unconverted branch

The operator, 2026-12-12: option A. One conversion command; work an older fr pushes later is folded in; the workarounds of PR #1996 are deleted.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-verification · decision · Verified before the merge on a copy of the real branch, after it by two ops under the devops gate

The operator, 2026-12-12: option A. A candidate walk converts a clone of the real fr branch and CI converts a made-up repo. After the merge, a rehearsal with the released fr and then the real conversion hold the devops gate. A client repo is tried when the first one moves.

<!-- fr:journal kind=decision scope=spec id=d-one-layout-module created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-one-layout-module · decision · Every reader and writer asks one layout module

The operator, 2026-12-12: approach A, over translating paths at the edge and over a clean layout under repo too.

<!-- fr:journal kind=decision scope=spec id=d-one-pr created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-one-pr · decision · Delivered as one PR, with the mechanical step as its own phases first

The operator, 2026-12-12: option B, one PR over two. One spec, one plan, one run.

<!-- fr:journal kind=decision scope=spec id=d-spec-approved created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-spec-approved · decision · The spec is approved, with the calls fr's agent made

The operator, 2026-12-13: 'yes I approve'. This covers the calls listed with the spec: ids in dash form; spec-journal.md and one plan-journal per plan in after-merge/; three shared branches split into two features each; fr run adopt --take-over for an abandoned branch; repo/evidence/ and repo/formerly.yaml; the conversion as one merge commit, pushed plainly; between merge and conversion the new fr reads but writes only what the devops gate records; and the epic's sub-feature S6, which S4 waits for.

<!-- fr:journal kind=decision scope=spec id=d-epic-s6-after created=2026-12-13T07:18:40+00:00 decided_by=operator -->
### d-epic-s6-after · decision · S6 enters the epic after this work has merged and the branch is converted

The operator, 2026-12-13: wait for the fix. `fr epic save` refuses the epic metadata-off-product-branch because 35 imported decisions name journals that `fr epic check` looks for only in the caller's own root since the move to quiet. R9 (a journal's `imported=` resolves) fixes that. Then S6 (#2000) is added with `fr epic edit` and `fr epic save`, S4 needs S6, and the epic is never edited past the check.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R5 has no place for the merged head that close-out records after the merge

R5: a head learned after the merge goes to after-merge/merged.yaml.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · No rule for a file that first reached its root after the merge

Section D: it takes its role's place, in the version frozen where it came from.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Which original date a joined feature's commit carries is not said

Section E, the date of a commit; R17 proves each feature freezes at the same content.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · How base and heads are built when parts join or split is not stated

Section D, branch, base and heads: from the run's directory alone; both halves of a split get all.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · legacy-acceptance.yaml has nowhere to keep its merge position

Section E: repo/formerly.yaml holds it; later amendments are placed by the commit that added them.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · An older fr cannot simply push after the conversion, as R21 assumes

Confirmed on a scratch repository: a code push conflicts on HEADS and is refused, an edit follows git's rename, a new file arrives in the old form. R21 and section E rewritten to that.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The R19 exception needs an old-layout writer the spec rules out, and the gate's commits can trip R18

Section E: placement_writes asks old_layout.py, and the gate pushes before it runs an op.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · old_layout.py does not give the fold, debt and gate functions what they need

Sections C and E: these functions take a layout as an argument, and old_layout.py implements the same interface, owners included.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R24's new owner rule can change gated-row answers

R24: the owner cannot be told when the feature has no branch or another's spec key names it, which is today's answer; R17 compares withheld rows too.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · A second run's id can equal the id of another feature

R10: a second run adds --run-2.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · Change fragments of fork pull requests have no place

Section A: a fork key beside branch, matched as a pair.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · File roles and joining rules omit some files fr writes

R3 and section D rules 4 and 5 name them.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · A split journal makes one id two files, and no row covers the epic check

R9, and the reworded row fr-branch-old-ids-resolve.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · Several requirements are cited by a row that would pass without them

Three rows added (one branch for each feature, the conversion's refusals, release fragments) and two reworded.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-13T07:36:49+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · A third kind of history reader loses versions at the merge commit

Section E claims completeness over the history readers; fragment_versions is a third.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-13T07:36:49+00:00 -->
### spec-review · review · independent spec review: 15 findings, 14 fixed in the spec, 1 refuted

Reviewed read-only by fr-spec-reviewer. s6 and s10 were tried on a scratch repository.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-13T07:36:49+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · The conversion, its refusals and the window with an older fr must fail closed on shared, pushed state

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-13T07:36:49+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · The conversion's proof rests on rows and an old-side reader that must be able to fail

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R5 has no place for the merged head that close-out records after the merge

R5: a head learned after the merge goes to after-merge/merged.yaml.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: No rule for a file that first reached its root after the merge

Section D: it takes its role's place, in the version frozen where it came from.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Which original date a joined feature's commit carries is not said

Section E, the date of a commit; R17 proves each feature freezes at the same content.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: How base and heads are built when parts join or split is not stated

Section D, branch, base and heads: from the run's directory alone; both halves of a split get all.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: legacy-acceptance.yaml has nowhere to keep its merge position

Section E: repo/formerly.yaml holds it; later amendments are placed by the commit that added them.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: An older fr cannot simply push after the conversion, as R21 assumes

Confirmed on a scratch repository: a code push conflicts on HEADS and is refused, an edit follows git's rename, a new file arrives in the old form. R21 and section E rewritten to that.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The R19 exception needs an old-layout writer the spec rules out, and the gate's commits can trip R18

Section E: placement_writes asks old_layout.py, and the gate pushes before it runs an op.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: old_layout.py does not give the fold, debt and gate functions what they need

Sections C and E: these functions take a layout as an argument, and old_layout.py implements the same interface, owners included.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R24's new owner rule can change gated-row answers

R24: the owner cannot be told when the feature has no branch or another's spec key names it, which is today's answer; R17 compares withheld rows too.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: A second run's id can equal the id of another feature

R10: a second run adds --run-2.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: Change fragments of fork pull requests have no place

Section A: a fork key beside branch, matched as a pair.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: File roles and joining rules omit some files fr writes

R3 and section D rules 4 and 5 name them.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: A split journal makes one id two files, and no row covers the epic check

R9, and the reworded row fr-branch-old-ids-resolve.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-13T07:36:49+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: Several requirements are cited by a row that would pass without them

Three rows added (one branch for each feature, the conversion's refusals, release fragments) and two reworded.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-13T07:36:49+00:00 state=refuted resolves=s10 -->
### s10-resolved · finding [refuted] · resolves s10: A third kind of history reader loses versions at the merge commit

Tried on a scratch repository: the reader's own git log finds all five versions across the merge commit. Section E now names this reader, because it must recognise the old paths in history.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-13T07:44:37+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  fr-branch-clean-layout: none
  fr-branch-convert: none
  fr-branch-convert-real-copy: none
  fr-branch-convert-refuses: none
  fr-branch-converted-live: devops
  fr-branch-old-ids-resolve: none
  fr-branch-one-feature-one-branch: none
  fr-branch-release-fragments: none
  fr-branch-unconverted-safe: none
  placement-move-clean-layout: none
  run-found-anywhere: none
row_kinds:
  fr-branch-clean-layout: candidate
  fr-branch-convert: candidate
  fr-branch-convert-real-copy: candidate
  fr-branch-convert-refuses: candidate
  fr-branch-converted-live: live
  fr-branch-old-ids-resolve: candidate
  fr-branch-one-feature-one-branch: candidate
  fr-branch-release-fragments: candidate
  fr-branch-unconverted-safe: candidate
  placement-move-clean-layout: candidate
  run-found-anywhere: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-12-fr-branch-layout-p1 created=2026-12-13T07:47:23+00:00 -->
### tier-2026-12-12-fr-branch-layout-p1 · decision · the fold, the debt engine and every gate reader change how they find their files; a wrong answer here silently clears or owes work in every repo

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-12-fr-branch-layout-p2 created=2026-12-13T07:47:37+00:00 -->
### phase-split-2026-12-12-fr-branch-layout-p2 · decision · review-size: the rest of the mechanical move touches about a hundred modules; with phase 1 it is too much for one review

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-12-fr-branch-layout-p3 created=2026-12-13T07:47:51+00:00 -->
### phase-split-2026-12-12-fr-branch-layout-p3 · decision · risk-first: the new artifact kind, names and ids are settled and tested as data before any reader or writer uses them

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-12-fr-branch-layout-p4 created=2026-12-13T07:48:05+00:00 -->
### phase-split-2026-12-12-fr-branch-layout-p4 · decision · risk-first: the joining rules and the shape of the converted commits are proven before the switch depends on them

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-12-fr-branch-layout-p4 created=2026-12-13T07:48:18+00:00 -->
### tier-2026-12-12-fr-branch-layout-p4 · decision · a migration of the whole placement branch: the commits it builds decide what counts as merged

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-12-fr-branch-layout-p5 created=2026-12-13T07:48:31+00:00 -->
### phase-split-2026-12-12-fr-branch-layout-p5 · decision · ask: one directory is one branch, and a run is found from anywhere; this is the switch itself

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-12-fr-branch-layout-p5 created=2026-12-13T07:48:43+00:00 -->
### tier-2026-12-12-fr-branch-layout-p5 · decision · changes every quiet and stealth write path, the ownership rule and the gate's matching at once

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-12-fr-branch-layout-p6 created=2026-12-13T07:48:56+00:00 -->
### phase-split-2026-12-12-fr-branch-layout-p6 · decision · ask: the conversion command, its checks and refusals, and an older fr's late work

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-12-fr-branch-layout-p6 created=2026-12-13T07:49:10+00:00 -->
### tier-2026-12-12-fr-branch-layout-p6 · decision · the safety check of a one-time conversion of shared, pushed state, and folding in concurrent work

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-12-fr-branch-layout-p7 created=2026-12-13T07:49:25+00:00 -->
### phase-split-2026-12-12-fr-branch-layout-p7 · decision · ask: the move writes the clean layout and can be resumed

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-12-fr-branch-layout-p8 created=2026-12-13T07:49:38+00:00 -->
### phase-split-2026-12-12-fr-branch-layout-p8 · decision · ask: releases find fragments in both layouts, and a person can read the branch

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-12-fr-branch-layout-p1 created=2026-12-13T08:03:55+00:00 -->
### phase-split-2026-12-12-fr-branch-layout-p1 · decision · risk-first: the one layout module and the readers that decide rows, debt and gates move first, with today's answers, so a fault shows before the layout itself changes

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-12-fr-branch-layout-p6-1 created=2026-12-13T08:04:09+00:00 -->
### phase-split-2026-12-12-fr-branch-layout-p6-1 · decision · review-size: the conversion command, its checks, the frozen old finder and folding in late work are too much to review together with the engine (phase 4) or the switch (phase 5)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-12-fr-branch-layout-p8-1 created=2026-12-13T08:04:22+00:00 -->
### phase-split-2026-12-12-fr-branch-layout-p8-1 · decision · review-size: scripts, skills, pages and the branch's README touch many files outside the package and read better apart from the code they describe

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-12-fr-branch-layout-p7 created=2026-12-14T18:55:18+00:00 -->
### tier-2026-12-12-fr-branch-layout-p7 · decision · rewrites the migration that every other repo will run once on its own history, with its verification and its resume; the first run on the standard tier stopped without a change

<!-- fr:journal kind=decision scope=spec id=leftovers-feat-fr-branch-layout-a6ebf5bcd55b-6d6816c8 created=2026-12-15T04:41:21+00:00 decided_by=operator -->
### leftovers-feat-fr-branch-layout-a6ebf5bcd55b-6d6816c8 · decision · Hand off
