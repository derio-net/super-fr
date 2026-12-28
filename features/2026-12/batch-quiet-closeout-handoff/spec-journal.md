<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-quiet-closeout-handoff

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-28T18:14:50+00:00 input=true -->
### brief · discovery · The operator's brief for batch quiet-closeout-handoff

Batch quiet-closeout-handoff: deliver super-fr#2286 and super-fr#2287 as one draft PR.
#2286: the quiet close-out record can name an earlier phase head instead of the PR head that landed. Make merge evidence and the landed candidate's identity distinct in the record and its consumers; use the actual landed head where provable and never imply an arbitrary known head was reviewed otherwise; keep old records readable and merge detection offline; cover a true merge whose recorded head order differs from chronology, a branch ref gone in a fresh clone, and a branch that moves later.
#2287: fr pickup --run of a delivered run from a fresh base checkout prints a wait/repair unit before the valid close-out brief. Distinguish "cannot execute a unit here" from a published, completed delivery; keep the genuine unpublished, wrong-branch and incomplete-run warnings; stay read-only.
Never merge, mark ready, approve or change gate labels; never force-push; run no settle loop.

<!-- fr:journal kind=decision scope=spec id=record-shape created=2026-12-28T18:14:50+00:00 decided_by=operator -->
### record-shape · decision · A record names a head only when it is proven landed, marked landed: true

Asked in round 1. Otherwise no head is written; old records stay readable, and an unmarked head without a PR number is never taken as the landed one.

<!-- fr:journal kind=decision scope=spec id=pickup-complete-rule created=2026-12-28T18:14:50+00:00 decided_by=operator -->
### pickup-complete-rule · decision · Complete means the last step is done and the same cursor is on the pushed placement branch

Asked in round 1. Only then do the wrong-branch and unowned-feature facts stop applying; an unfinished or unpublished run keeps every warning.

<!-- fr:journal kind=decision scope=spec id=verify-candidate created=2026-12-28T18:14:50+00:00 decided_by=operator -->
### verify-candidate · decision · Verified by the candidate strategy with nothing to walk after the merge

Asked in round 1. One installed-build scenario plus unit tests for the edge cases.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-28T18:45:24+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The landed candidate comes from `found`, which holds live branch refs, not only the feature's own heads

check: consistency
target: spec
evidence: spec R1 ("when it is one of the feature's own heads") vs Design A ("the second one in `found`"); merged.py:520-527 (found = live refs + owned heads); merged.py:353 (_live_heads)
scope: R1 and Design A disagree, and Design A's version lets this change write `landed: true` for another feature's head.
R1 says the landed head is one of the feature's own heads, but `found` also holds whatever the branch ref names now. Take a reused branch. Feature A is squash-merged and its own heads never reach the default ref. Branch X is then reused by feature B, which is true-merged at Q2 with second parent L, X's tip. `_Judge` finds L for A, so A gets `landed = L`. The close-out then writes `head: L, landed: true` into A's record, and `_merged_landing` binds A's tester outcomes to L without asking the forge. The wrong `sha` is pre-existing. The `landed: true` marker of proof is new. Take the second parent only from the recorded heads (`owned`, including late heads), as R1 says. The issue's own cases (A, B, C recorded; fresh clone) still work.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-28T18:45:24+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · A fast-forward that lands a feature-internal merge commit sets `landed` to that commit's side parent

check: codebase
target: spec
evidence: Design A ("exactly two [parents], the second one in `found`"); refhistory.py:305-316 (entered = first line index that holds the commit)
scope: R1 says a fast-forward gives None, but the rule as written returns a wrong head in this case.
Machine 1 pushes B and `fr push` records it. Machine 2 commits A', pulls, and gets M = merge(A', B), which is pushed and recorded. The feature then lands by fast-forward. M is on the first-parent line, and B enters there at M's index. If no recorded head sits on A''s first-parent chain, `pos` is M, M has two parents, and its second parent B is in `found`. So `landed = B`, although the merge landed at M. Fix: also require that the introducing commit is not itself one of the feature's known heads (`line.history[pos]` not in `found`). The spec should list this among the unprovable cases.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-28T18:45:24+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Headless records change two readers of record heads that the spec never names (PR attribution and late-head confirmation)

check: codebase
target: spec
evidence: placement/ledger.py:153-158 (feature_of_pr: `real = r.pr is not None or r.head not in (None, r.merged)`, else `open_`); placement/rows_stand.py:292-295 (_confirmed: late heads count only when a record at feature.sha names them as `head`); spec R2, R3, §C
scope: R3 makes this change write headless git records, and it changes these consumers without the spec saying so.
Today every git close-out or archive record carries `head: heads[-1]`. Under R3, a fast-forward, an octopus or an unrecorded landed head writes `merged:` with no head and no `pr`. `feature_of_pr` then counts that merged feature as open. On a reused branch with an unmerged later feature, two open features make it raise FeatureUntold where it resolved before, or file the PR under the wrong feature. `rows_stand._confirmed` stops confirming late heads that a record's `head` used to name. §C should name both readers and say what each does with a record that has no head. For example, `feature_of_pr` could treat any non-`moved` merge record as naming a PR, and rows_stand could confirm against `landed`.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-28T18:45:24+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · `unowned feature or cursor` is not only a fact about the checkout, so dropping it whole lets a cursor filed nowhere or after the merge read as complete

check: codebase
target: spec
evidence: run/ticket_inputs.py:347-353 (`not home or home.after_merge or home.feature != layout.own` gives one string); artifacts/layout.py:58-62 (Home.after_merge); spec R7, §D ("blockers are all in inputs.misplaced")
scope: R7 rests on a false claim about the code, and the rule in §D can turn a cursor-placement problem into `complete`.
Of the three conditions behind that one string, only `home.feature != layout.own` is about the checkout. A cursor under no feature (`home` None) or under `after-merge/` is a fact about the cursor. Split the check in `collect` so that only the checkout's own feature goes into `misplaced`, or make §D's new question refuse when `home` is None or `after_merge`. R6 names `repo` and quiet but not stealth, whose pushed copy is the tracking ref. Say which copy stealth compares against.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-28T18:45:24+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R3's claim that known heads stay in feature.yaml is false under the clean layout

check: codebase
target: spec
evidence: closeout.py:1521-1527 and commands/archive_cmd.py:431-434 (record_head runs after the record is appended); artifacts/clean_layout.py:633-641 (add_head with existing records appends `- head: <sha>` to merged.yaml); clean_layout.py:566-568, 688-691 (heads include late heads)
scope: R3 states the post-change record layout wrongly.
Both merge writers append the `merged:` record first and then call `record_head` for every head. Once a feature has records, `CleanBookkeeping.add_head` appends heads that feature.yaml does not already hold to merged.yaml as late-head entries, not to feature.yaml. These entries are then read back as owned heads, which also feeds s1. State in R3 where the remaining known heads actually go, and decide whether merge-time heads should still be written as "late" heads.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-28T18:45:24+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · Verification has no `gate:` line, no settle overrides and no per-row verify lines

check: decisions
target: spec
evidence: brief discovery ("run no settle loop"); /tmp/qch-settings.json (artifacts.gates on, git.settle.conflicts=fix, git.settle.ci=fix); spec ## Verification; acceptance.yaml rows closeout-names-landed-head, pickup-delivered-is-complete; convention at fr/features/2026-11/batch-driver-truth/spec.md:172-181
scope: The spec omits declarations that the settings and the operator's brief require for this run.
Gates are on, so the missing `gate:` line is a finding. The operator chose no post-merge gate (verify-candidate), and other batch specs record that as `gate: developer`. The brief forbids a settle loop, but the repo default is `fix`. Without `settle.conflicts: report` and `settle.ci: report` lines, as the other batch specs carry, the pipeline would run settle loops. The two acceptance rows exist but the Verification section does not link them (`<row>: none — …`).

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-28T18:45:24+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The record-shape change contradicts a user-facing doc that the spec does not name

check: codebase
target: spec
evidence: docs/explainers/01-fr-goal.md:2017-2019 ("appends one record, `merged: <sha>` with the head it verified (and the pull request, for a forge merge)")
scope: R3 changes documented, user-visible behaviour.
After R3, a record carries a head only when it is proven landed, and then also `landed: true`. The explainer still says every record carries the verified head. Add the doc edit to the spec's scope, which docs-currency also requires.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-28T18:45:24+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · `fr placement move` keeps writing an unmarked `head:` although the record-shape decision says a record names a head only when proven landed

check: decisions
target: spec
evidence: decision record-shape; spec §B ("passes the commit it made up as the feature's head with no flag, and its bytes do not change"); placement/move_tree.py:207-216 (`closeout=done` move records with head == merged)
scope: The spec departs from the operator's decision without saying why; unsure whether the operator meant move records too, so tagged in.
A move record writes `head: <merge commit>` with no `landed`, and can also carry `closeout: true`. No reader takes that head as the landed one: ledger.py:154 treats head == merged as "names no PR", and `_corroborated` needs a `pr`. So dropping it changes no behaviour. Either drop it, or state why it stays. Also, the head is not "made up": move_tree.py:512 derives it from the default branch's history.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-28T18:45:24+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · `landed` already names a position-returning callable, and the spec adds two more meanings

check: consistency
target: spec
evidence: merged.py:130 (`Landed` alias), merged.py:140-141 (`MergedView.landed`), merged.py:432-445 (`_Line.landed` returns an int position); run/early_merge.py:315, placement/rows_stand.py:208,295, placement/live.py:112 (callers); spec R1 (`MergedFeature.landed`: a sha), §B (`CacheRecord.landed: bool`, `landed_head`)
scope: The spec introduces the clash.
After this change, `merges.landed(...)` returns a position, `feature.landed` a sha and `record.landed` a bool. early_merge.py and rows_stand.py read both the view and features side by side. Give the sha its own name (for example `landed_head`, matching CacheRecord's property) so that one word does not mean three things.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-28T18:45:24+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · Design shape omits the record-reading change and the new Inputs question

check: consistency
target: spec
evidence: spec ## Design shape vs §B (CacheRecord gains `landed`/`landed_head`; parse_cache reads `landed`) and §D (new `Inputs` question, `publication: published` override)
scope: The picture draws less than the Design describes.
The diff shows `record_text` and `_merged_landing` but not the reader side (`parse_cache` and `CacheRecord`), which R4 depends on. The pseudocode does not show that the check is limited to `remote=True` or that `publication` is overwritten. Add both, or narrow the Design text to match.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-28T18:45:24+00:00 -->
### spec-review · review · independent spec review: 10 findings

verified:
- packages/fr/src/fr/placement/merged.py:524 — `_Judge` walks `dict.fromkeys([*live, *owned])`
- packages/fr/src/fr/placement/merged.py:264-266 — `record_text` writes `head: heads[-1]`
- packages/fr/src/fr/placement/merged.py:278-288 — `append_record(feature_root, sha, heads, *, pr, closeout)`
- packages/fr/src/fr/placement/merged.py:92-121 — `MergedFeature` fields (sha, heads, position, how, pr); a new field can default after `adoption_commit`
- packages/fr/src/fr/placement/merged.py:166-179 — `CacheRecord(merged, head, pr, closeout, moved, archived)`
- packages/fr/src/fr/placement/merged.py:237-250 — parse_cache drops a non-str head and a non-int pr (R4's "ignored")
- packages/fr/src/fr/placement/merged.py:470-479 — `_corroborated` needs `pr` and a head among owned heads
- packages/fr/src/fr/placement/merged.py:535-547 — record path heads=(rec.head,); forge path heads=(merged_pr.head,) or ()
- packages/fr/src/fr/placement/refhistory.py:290-320 — `Ancestry` holds `parents` for the whole tip history read once (R2 holds)
- packages/fr/src/fr/closeout.py:995-1017 — `_merged_landing`: forge first, then the single head of a forge/record merge, else UNLANDED
- packages/fr/src/fr/closeout.py:1521-1527 — `_record_writes` appends the record and then records every head
- packages/fr/src/fr/closeout.py:1729 — landing is computed lazily from the merged feature
- packages/fr/src/fr/commands/archive_cmd.py:404-408 — archive record_text(feature.sha, feature.heads, pr=feature.pr)
- packages/fr/src/fr/placement/move_tree.py:207-216 — move record_text(part.head, (part.head,), closeout/moved)
- packages/fr/src/fr/run/early_merge.py:289-291,313-326 — set membership on feature.heads; `merges.landed`; PR/head tuple check on records
- packages/fr/src/fr/run/early_merge.py:43-60 — Closure is a `merged_before_deliver` item, not a `merged:` record
- packages/fr/src/fr/acceptance/ledger_fold.py:296-305 — PR match by merge commit, then number, then a known head
- packages/fr/src/fr/run/tickets.py:403-405 — `finished`
- packages/fr/src/fr/run/tickets.py:427-433 — `_next_action` checks blockers before finished
- packages/fr/src/fr/run/tickets.py:448-551 — `decide(..., remote=False)`; publication terms merged when remote
- packages/fr/src/fr/run/tickets.py:653-691 — `projected` applies the `waiting` publication override after decide
- packages/fr/src/fr/run/ticket_inputs.py:214-215 — `Inputs.misplaced` exists
- packages/fr/src/fr/run/ticket_inputs.py:251-306 — `publication` compares `view.feature_of(branch)` with `self.feature` ("feature not published")
- packages/fr/src/fr/run/ticket_inputs.py:345-353 — collect adds "unowned feature or cursor" / "wrong product branch"
- packages/fr/src/fr/run/ticket_source.py:68-70 — on_origin is None for a checkout source
- packages/fr/src/fr/run/publication.py — `waiting` (interrupted publication) exists
- packages/fr/src/fr/run/ready/judge.py:137-145,201-211 — `_misplaced`; a `complete` unit reads as "the run is delivered"
- packages/fr/src/fr/commands/pickup_cmd.py:37-46,123-158 — print_unit uses tickets.project, then the close-out brief
- packages/fr/src/fr/commands/run_cmd.py:2221,2254 — `fr run status --json` uses tickets.project

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-28T18:45:24+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · The landed rule has several merge topologies that need real git fixtures

<!-- fr:journal kind=lens scope=spec id=lens-docs-accuracy-1 created=2026-12-28T18:45:24+00:00 lens=docs-accuracy step=spec-review -->
### lens-docs-accuracy-1 · lens · The merge record's shape is documented in the fr-goal explainer and changes here

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-28T18:45:24+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The landed candidate comes from `found`, which holds live branch refs, not only the feature's own heads

R1 and Design A take the parent only from heads recorded before a merge record, never from a live ref or a late head.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-28T18:45:24+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: A fast-forward that lands a feature-internal merge commit sets `landed` to that commit's side parent

R1 and Design A refuse when the introducing commit is itself a known head; the one undetectable case is stated.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-28T18:45:24+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Headless records change two readers of record heads that the spec never names (PR attribution and late-head confirmation)

R3 adds an evidence list to a record with no landed head, and R9 makes feature_of_pr and _confirmed read it.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-28T18:45:24+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: `unowned feature or cursor` is not only a fact about the checkout, so dropping it whole lets a cursor filed nowhere or after the merge read as complete

R6, R7 and Design D answer no for a cursor with no home or below after-merge/, and say what stealth compares with.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-28T18:45:24+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R3's claim that known heads stay in feature.yaml is false under the clean layout

Design B says where the remaining heads go; R3 no longer claims feature.yaml.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-28T18:45:24+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: Verification has no `gate:` line, no settle overrides and no per-row verify lines

Verification has a gate line, both settle overrides as report, and one line per row.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-28T18:45:24+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The record-shape change contradicts a user-facing doc that the spec does not name

Design C names the explainer edit.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-28T18:45:24+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: `fr placement move` keeps writing an unmarked `head:` although the record-shape decision says a record names a head only when proven landed

Design B says why the move's record keeps its head: it equals merged, which readers take as naming no PR.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-28T18:45:24+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: `landed` already names a position-returning callable, and the spec adds two more meanings

The sha is landed_head on both classes.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-28T18:45:24+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: Design shape omits the record-reading change and the new Inputs question

The shape shows CacheRecord, both readers and the publication override.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-28T18:46:50+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  closeout-names-landed-head: developer
  pickup-delivered-is-complete: developer
row_kinds:
  closeout-names-landed-head: candidate
  pickup-delivered-is-complete: candidate
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-28T23:25:20+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: the candidate scenario runs the installed build through the whole hand-off, and the operator chose no gate after the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)
