<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-landing-evidence

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-26T09:15:17+00:00 input=true -->
### operator-brief · discovery · The brief of batch landing-evidence

batch landing-evidence

Batch `landing-evidence` of derio-net/super-fr: 2 issues, delivered as ONE pull request.

Batch title: A gate is judged by the evidence of the commit that landed

super-fr#1954: the ledger reads the fr branch tip under quiet, not a commit anchored to the merged PR.
`triage/runview.py:39-42` uses the placement tip off repo. Distinguish frozen merge inputs from
legitimately later evidence and authenticate both; pinning all reads to the merge would hide real walks.

super-fr#1885: the driver's gate_blockers check reads the default-branch snapshot, not head-free, so
PR-carried outcomes still discharge an automated gate-pass. Explicitly omitted from merged PR #1935.
`triage/ledger.py:618` still calls gate_blockers without excluding evidence already present at the head.
Under quiet this needs the artifact pin, not a product checkout.

Why these belong together: PRs 3 and 4 of the plan, in one PR. #1954: read the delivered files at the fr
commit that was the tip when the PR landed, found from the forge push log and stored by the driver at the
landing; read later results from after-merge/ at the current tip; hold with a reason when the commit
cannot be told. #1885: exclude the evidence already present at that commit on both automatic routes;
fr gate pass --run stays as it is. Export the push-log reader so that #1971 can use it. The design is
decided: read the operator decisions of 2026-12-22 in the last comments of each issue and do not reopen
them. Line numbers are from v11.1.0, so confirm each defect on main first; one that is gone gets
evidence, not code. Fix small findings in this PR instead of filing them. Ask the operator only for a
real product decision, in one round, after the finding is on record. pytest -n 4 at most, one run at a
time; CI is the suite evidence. New sessions on Opus only. Change no login, token, role or ruleset.
Leave the PR draft; never approve or merge.

<!-- fr:journal kind=discovery scope=spec id=defects-confirmed-on-main created=2026-12-26T09:15:17+00:00 -->
### defects-confirmed-on-main · discovery · Both defects are on main at bcf91c3ff

#1954: `fr.triage.runview.commit_for` returns None for quiet and stealth, and `ledger._snapshot` and
`read_cursors` pass it on, so every file is read at the placement tip.
#1885: `ledger._blockers` calls `gate_blockers(root, state, instance, exit_=exit_)` with no exclusion,
and `gated_rows_at` reads each row with `row_walked(r)`.

<!-- fr:journal kind=discovery scope=spec id=push-log-probed created=2026-12-26T09:15:17+00:00 -->
### push-log-probed · discovery · The forge's push log answers for the fr branch

Read on 2026-12-26 with `per_page=100`: the newest 100 entries of `refs/heads/fr` go back less than a
day, are all of kind `push`, and join up (each `before` is the next older `after`). Pages follow by the
Link header's cursor. A PR's merge time is up to one second after the push of `main` that landed it.
The page cap of 30 is therefore about 3,000 pushes.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-26T09:15:17+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The change decides which evidence passes a merge gate, and who can alter it

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-26T09:15:17+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Every read that fails must hold the gate with a reason, never read as nothing owed

<!-- fr:journal kind=decision scope=spec id=gate-no-questions-brainstorm created=2026-12-26T09:15:48+00:00 -->
### gate-no-questions-brainstorm · decision · Operator gate `brainstorm` cleared without asking

The operator already answered every product question, in the comments of 2026-12-17 and 2026-12-22 on super-fr#1954 and super-fr#1885, and the brief says not to reopen them and to ask only for a new product decision. Exploring the code raised none. Verification is settled there too: sandbox repositories and CI, no step after the merge.

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · The Landing record leaves out the reviewed head, feature, run and frozen obligations that the agreed contract binds

check: decisions
target: spec
evidence: issue 1954 comment of 2026-12-17 ("Bind repository, PR, reviewed head, landing commit, feature, run and frozen obligations"); spec §"The landing baseline" ("The run and the feature are not in it") and R5 ("its merged head")
scope: The spec decides against the operator's recorded contract.
The contract binds the feature, the run and the frozen obligations (the typed lifecycle digest), and it names the reviewed head. The spec keeps the merged head only and works out feature and run from L each time. That working-out is the weak point under reused branches and converted layouts (see s4). Either add `feature`, `run`, `reviewed_head` and the obligations digest to `Landing` and check them on each use, or journal an operator decision that working them out from L meets the contract.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · _recorded_rows still adds the run's own rows from a fold frozen by commit dates, which breaks R1 and R3

check: codebase
target: spec
evidence: triage/ledger.py:289-361 (fold_of_space(..., only=others | {own}); `judged` returns the fold's row when the copy lacks it; rows += ...); acceptance/fold.py:733-745 and placement/merged.py:756-785 (freeze = `git log -1 --before=<committer time>`)
scope: The design keeps this read "as today" (R2), and this read reopens the hole R1 and R3 close.
The fold is asked for `own` as well as `others`. A feature's fragments are frozen at the last fr commit whose committer date is at or before the merge, which is exactly the "date written in a commit" R3 rejects. Any row the fold holds that the copy at L lacks is taken as the fold read it, so a later or back-dated commit adds rows to the gate. With a baseline, fold only `others` (or drop fold rows that `own` owns) so the copy at L is the only source of the run's own rows, and add a regression test.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Excluding entries by bare id drops later resolutions and later entries that reuse an excluded id

check: codebase
target: spec
evidence: ops/holds.py:54-73 (_latest_step_entries skips an excluded id before it reads `resolves`, so a later `fixed` record of an excluded owed entry finds no `latest[n]`); triage/ledger.py:450-464 (after-merge journal appended to the copy's own journal); spec R7, R9, §"Reading at the baseline" (Baseline.evidence = entry ids)
scope: R9 says a result recorded after the landing counts. The spec's exclusion as written loses two such results.
Case 1: an owed outcome present at L and resolved `fixed` after the merge reads "no recorded outcome" for good. Case 2: the spec and after-merge journals are folded together and excluded by id alone, so a later entry whose id equals one at L is also dropped. Specify the exclusion by entry identity (journal part, id and created), and say that a resolution written after L of an excluded owed entry counts as the step's outcome. Add both cases to the tests.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · How L's feature becomes the tip's feature is not specified, and ledger._feature ignores PlacementView.of_feature

check: codebase
target: spec
evidence: triage/ledger.py:652-656 (_feature calls view.layout().feature_of_branch(branch), not view.feature_of, so `only` is bypassed); ledger.py:316,325 (on_disk() with no feature), 456, 642; placement/view.py:74-78, 89-107, 191-192; placement/unconverted.py:172-205 (an old-layout L is converted locally with no `like` pins)
scope: The spec promises "the tip is asked for that same feature, by the name it has now" but names no mechanism, and the existing helper defeats the obvious one.
`_recorded_rows`, `_append_outcomes` and `_ledger_owed` all find the feature at the tip by branch, which gives the newest feature of a reused branch. When L is in the old layout, its local conversion can give feature ids that differ from the tip's pushed conversion. State the rule: map through the tip index's `formerly` and `known_as`, or convert L `like` the tip. Route every tip read through that one id (fix `_feature`, pass `feature=` to `on_disk`). An id that does not map one-to-one is an unreadable ledger.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The shared walk reader cannot both refuse unreadable fragments and leave fr ops gate unchanged

check: consistency
target: spec
evidence: ops/placement.py:999-1023 (_pin_walks skips an after-merge fragment that does not parse); spec §"Reading at the baseline" ("One that cannot be read makes the ledger unreadable, never an empty set") and R12
scope: The spec contradicts itself about the reader it extracts.
Today `_pin_walks` leaves out an unparsable after-merge fragment, as the fold does. Making the shared reader refuse it changes `fr ops gate` / `fr tester gate`, which R12 says must not change. Keeping the skip contradicts the sentence quoted above. Say which: most likely keep the skip, since the fold also counts no walk from such a fragment, and limit "unreadable" to a fragment in a feature's own root or a journal.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · The unknown-baseline hold collides with gate_actions' early return, the kanban wording and the remedy command

check: codebase
target: spec
evidence: triage/pr_gates.py:39-40 (`if ledger.rows is None: return []`), 64-73 (gate-held only when every row is walked); triage/kanban.py:163 ("gate's rows walked, but its steps or ops are still open"); commands/gate_cmd.py:144, 794-862 (several runs need --run; typed instances need their walker); verification/labels.py:417-420
scope: R6 behaviour the design names but does not place.
With rows None (nothing is planned from rows, R6), `gate_actions` returns before it could report anything. The spec should say `unknown` is checked first. A `gate-held` card for an unknown landing reads "rows walked" on the board, which is false: add an action kind or reword the phrase. `fr gate pass --pr <n> --gate <g>` is refused when several runs name the branch or the instance is typed. Have the report name `--run <run>` and, for a typed instance, `walker_command`.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The driver already replaces an unknown merge time with the first-seen time

check: codebase
target: spec
evidence: triage/wave_driver_snapshot.py:233-237, 255-256 (merged_at falls back to self._first_seen; merge_commit from pr_view); spec R4 ("the merge time is not known")
scope: R4 needs the source named, or the existing fallback quietly turns "unknown" into a guessed time.
`find_landing` must take the merge time only from the forge's `mergedAt` (facts or `pr_view`) and the merge commit only from `pr_view`'s `merge_commit`. It must never use the `merged_at` map that the close-out deadline uses. Name both sources in the Design and add a test where `mergedAt` is missing.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Planless debug runs are not covered on the automatic route

check: codebase
target: spec
evidence: ops/holds.py:340-359 (gate_blockers passes no `landing`, so gate_items gives post_items landing=None, which accepts any landing: tester/post.py:244-252, 291); triage/ledger.py:560-575 (_journal_paths copies no debug journal); verification/exit.py:180-197 (an unreadable followup → promotion_unknown); spec R7 ("an op's evidence"), R8
scope: R7 and R8 claim every automatic pass, and the spec says nothing about this run kind (the reviewer was asked to check it; unsure whether the operator wants it in).
Today such a run's gates never pass automatically, because the copy lacks its declaration and debug journal. That leaves no hole, only by accident. If a later change copies the journal, an outcome the PR carried would discharge, because `landing` is None. Say that planless debug runs stay held on the automatic route. Or, if they are in scope, pass the kept merged head as `landing` through `gate_blockers` and put the debug journal's ids in `Baseline.evidence`.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · Verification leaves out the cases the operator asked to be tested

check: decisions
target: spec
evidence: issue 1954 comments of 2026-12-17 ("Test both a later alteration and a valid later outcome"; "including squash/rebase, uncertainty, pre-existing evidence and legitimate later walks"); spec §Verification (four rows)
scope: The decision names test cases the Verification rows do not cover.
No row covers squash and rebase merges (R10's merge commit) or a valid later outcome counting, including one by the same person (R9). Add rows such as `squash-and-rebase-landings` and `a-later-result-counts`, so the regression suite is held to the contract.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · landings grows without bound

check: consistency
target: spec
evidence: spec R5 and §"The landing baseline" (records are added, nothing removes them); triage/batch.py:686-706 (each write re-parses the whole file); triage/model.py:2171-2185
scope: Worse than it needs to be: every gated PR ever merged stays in a file that is parsed and validated on every pass.
Add a removal rule: drop a record once its PR holds no post-merge gate label, or once its batch has closed out. Removal is done by `save_landings`, under the same refuse-or-write discipline.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · Under stealth, the client and branch used for the push log are not named

check: codebase
target: spec
evidence: placement/view.py:580-592 (stealth reads `stealth._remote_ref(tracking)` of a tracking clone); spec §"The landing baseline" ("the tracking repository under stealth")
scope: The design names the repository but not how to reach it (unsure how often the tracking repo is on another host).
The driver's forge client is per product repo, and the tracking repository may be on another host or forge, under a branch name other than `fr`. Say that the branch is the tracking branch's name, and that the client is the one for the tracking repo's host. Also say whether an unsupported or unreachable tracking forge is a final reason or one that may pass (R5).

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The new module and record reuse "landing", which already means the merged head

check: consistency
target: spec
evidence: ops/holds.py:186, 200-203 (`landing` = the PR's merged head); tester/post.py:42 (UNLANDED); triage/wave_driver_snapshot.py:426-443 (_lifecycle_of returns `landing` = head_oid); spec §"The landing baseline" (fr.triage.landing, Landing, find_landing)
scope: One name with two meanings, in the very module that passes both.
`gate_items(landing=...)` takes a product head, while `Landing` and the "landing baseline" are an fr commit. A caller could easily pass one where the other is meant. Name the new pieces after the spec's own term: `fr.triage.baseline`, `BaselineRecord` and `baselines:`.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · The Design shape leaves out files and a route the Design describes

check: consistency
target: spec
evidence: spec §"What stays open" (docs/fr-writer-trust.md, present at docs/fr-writer-trust.md), §"What the operator sees" and s6 (triage/kanban.py:163), R10; spec §"Design shape" (tree and flow)
scope: The picture must match the text.
The tree omits the `docs/fr-writer-trust.md` edit, and the kanban change if s6 is adopted. The flow draws only "push log of fr" and has no `repo` branch (merge commit on the default branch, artifacts at the tip, R10). Add all three.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-26T09:27:22+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · The spec journal records none of the operator decisions the spec relies on

check: decisions
target: spec
evidence: spec-journal.md (only `gate-no-questions-brainstorm`, which points to the issue comments); issue 1954 comments of 2026-12-17 and 2026-12-22, issue 1885 comments of 2026-12-17
scope: The decisions check and later reviews depend on these being on record.
Journal one `decision` entry per agreed point, quoting the comment URL: the binding contract, the push-log route, storing at landing, holding on unknown, the evidence delta on both routes, the manual CLI unchanged, the same person's later result counting, and the test cases. The spec can then be checked against entry ids instead of the brief.

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-26T09:27:22+00:00 state=open review_scope=out -->
### s15 · finding [open] (reviewer: out of scope) · Configuration and the runbook are still read at their tips

check: consistency
target: spec
evidence: triage/ledger.py:241-262 (config space at the configuration branch's tip; runbook and EXIT_INPUTS at the product ref), 576-596
scope: Already the case before this change, and the operator's decisions name only the delivered feature files.
A later edit to `.fr/` (an `exit:` remap, strategies) or to the runbook still changes what a gate asks for. Say in §"Not in this change" that this stays as it is, so R1's "ops" is not read as covering them.

<!-- fr:journal kind=finding scope=spec id=s16 created=2026-12-26T09:27:22+00:00 state=open review_scope=out -->
### s16 · finding [open] (reviewer: out of scope) · _ledger_owed has no callers

check: codebase
target: spec
evidence: triage/ledger.py:632-649 (no reference to it anywhere under packages/fr/src/fr)
scope: Dead code that predates this change.
Delete it, or wire it up, in a separate change.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-26T09:27:22+00:00 -->
### spec-review · review · independent spec review: 16 findings

verified:
- packages/fr/src/fr/triage/runview.py:39-42 — commit_for answers None off `repo`
- packages/fr/src/fr/triage/ledger.py:135-189 — read_cursors (branch=, view=, commit_for)
- packages/fr/src/fr/triage/ledger.py:241-262 — _snapshot
- packages/fr/src/fr/triage/ledger.py:289-361 — _recorded_rows (fold, _FOLDS keyed on tips)
- packages/fr/src/fr/triage/ledger.py:391-434 — _said_elsewhere
- packages/fr/src/fr/triage/ledger.py:450-464 — _append_outcomes reads after-merge at the tip
- packages/fr/src/fr/triage/ledger.py:467-557 — gated_rows_at; GatedRow uses row_walked(r) with no exclusion
- packages/fr/src/fr/triage/ledger.py:599-627 — _blockers calls gate_blockers(root, state, instance, exit_=exit_)
- packages/fr/src/fr/acceptance/walks.py:63 — row_walked(row, exclude_walks)
- packages/fr/src/fr/ops/holds.py:175-248, 340-359 — gate_items / gate_blockers take exclude_walks, exclude_outcomes, exclude_op_entries
- packages/fr/src/fr/ops/holds.py:54-73 — _latest_step_entries
- packages/fr/src/fr/ops/placement.py:708-760, 999-1023 — _AtPin, Exclusions, _pin_walks
- packages/fr/src/fr/placement/view.py:66-107, 191-196, 352-389 — PlacementView, of_feature, layout(commit), ledger
- packages/fr/src/fr/ghclient.py:95-176 — HeadChange, ACTIVITY_PAGE_CAP, head_changes_of
- packages/fr/src/fr/ghclient.py:208, 874 — UnsupportedForgeOperation; glab/tea head_changes unsupported
- packages/fr/src/fr/real_ghclient.py:58-59, 716-731 — activity route, head_changes
- packages/fr/src/fr/real_ghrestclient.py:902-914 — head_changes
- packages/fr/src/fr/triage/model.py:160-161, 2171-2185 — JUDGEMENTS_SCHEMA 18, Judgements lists
- packages/fr/src/fr/triage/batch.py:686-706, 782-788 — _replacement, save_queues
- packages/fr/src/fr/triage/batch_drive_types.py:154-184 — GateLedger, LooseLedger
- packages/fr/src/fr/triage/pr_gates.py:22-96 — gate_actions, gate-held
- packages/fr/src/fr/triage/wave_driver_snapshot.py:445-499 — _ledgers, _gated_rows, _ledger_rows memo
- packages/fr/src/fr/triage/wave_driver_execute.py:641-647, 760-806 — gate-held dedupe, _pass_gate
- packages/fr/src/fr/commands/triage_drive_loose.py:26-100 — _repo_read shares one read_cursors per repo; loose_ledgers
- packages/fr/src/fr/commands/gate_cmd.py:562-581 — fr gate pass --pr / --gate / --run
- packages/fr/src/fr/closeout.py:869-875, packages/fr/src/fr/commands/release_cmd.py:154-169 — other gated_rows_at callers pass no baseline
- docs/fr-writer-trust.md — exists

<!-- fr:journal kind=decision scope=spec id=contract-baseline created=2026-12-26T09:27:22+00:00 -->
### contract-baseline · decision · Operator contract of 2026-12-17 (issue 1954, comment 7803216366)

Bind repository, PR, reviewed head, landing commit, feature, run and frozen obligations. Under quiet and
stealth bind the placement commit at landing by a trusted receipt or a verified complete push chronology.
Return a specific unknown reason; automatic passes hold on unknown and never substitute the current tip.

<!-- fr:journal kind=decision scope=spec id=contract-delta created=2026-12-26T09:27:22+00:00 -->
### contract-delta · decision · Operator contract of 2026-12-17 (issues 1954 and 1885): the evidence delta

Evidence already in the baseline is taken out before row state and blockers are judged, on the batch and
the standalone automatic paths. A new, published result can count even from the same person. No new author
restriction, no change to the manual CLI. Test squash and rebase, uncertainty, pre-existing evidence, a
later alteration and a legitimate later walk, with disposable repositories and CI. No post-merge action.

<!-- fr:journal kind=decision scope=spec id=contract-push-log created=2026-12-26T09:27:22+00:00 -->
### contract-push-log · decision · Operator decision of 2026-12-22 (issues 1954 and 1885): the push log, kept at the landing

Find the fr commit that was the tip when the PR landed from the forge push log and read the delivered files
there; read later results from after-merge/ at the current tip; hold with a reason when that commit cannot
be told. The driver stores the commit when a PR lands, because the push log is long. The push-log reader is
exported for issue 1971. An old PR without a commit holds.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: The Landing record leaves out the reviewed head, feature, run and frozen obligations that the agreed contract binds

R5 and the Design bind the feature and the run too. The reviewed head is the merged head the queue checked the approval for; the obligations are bound by the commit that holds them.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: _recorded_rows still adds the run's own rows from a fold frozen by commit dates, which breaks R1 and R3

The Design leaves out of the fold any row of the run's own feature that the baseline does not hold; a test case is named.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Excluding entries by bare id drops later resolutions and later entries that reuse an excluded id

An outcome still owed at the baseline is not excluded, so its later settlement counts. fr never reuses an entry id; a hand-written repeat holds the gate, and the spec says so.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: How L's feature becomes the tip's feature is not specified, and ledger._feature ignores PlacementView.of_feature

The Design states the mapping (same id, or the old directories through formerly on both sides, one match or unreadable) and that every tip read takes the one id.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The shared walk reader cannot both refuse unreadable fragments and leave fr ops gate unchanged

The shared reader keeps the after-merge exception, so the DevOps stage does not change; everything else unreadable holds.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: The unknown-baseline hold collides with gate_actions' early return, the kanban wording and the remedy command

unknown is looked at first; the report names the walker and fr gate pass, with --run where needed; the board phrase is reworded.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The driver already replaces an unknown merge time with the first-seen time

The merge time is the forge's mergedAt only, never the first-seen fallback; a test case is named.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Planless debug runs are not covered on the automatic route

The spec says planless debug runs stay with their walkers on this route.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: Verification leaves out the cases the operator asked to be tested

A Tests section names every case of the contract, on both routes.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: landings grows without bound

A record is dropped once its PR holds no post-merge gate.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: Under stealth, the client and branch used for the push log are not named

The branch is the one the placement ref names, in the repository it is fetched from, through a client for that host. A forge that cannot answer is a reason that may pass.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The new module and record reuse "landing", which already means the merged head

Renamed: fr.triage.baseline, BaselineRecord, baselines.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: The Design shape leaves out files and a route the Design describes

The shape shows the docs page, the board phrase and the repo route.

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-26T09:27:22+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: The spec journal records none of the operator decisions the spec relies on

The three operator decisions are journaled in this record.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-26T09:27:22+00:00 state=open resolves=s15 out_of_scope=true -->
### s15-resolved · finding [out-of-scope] · resolves s15: Configuration and the runbook are still read at their tips

Not caused by this change: configuration and the runbook were already read at the tip of their own reviewed branch. The spec now says so under Not in this change.

<!-- fr:journal kind=finding scope=spec id=s16-resolved created=2026-12-26T09:27:22+00:00 state=open resolves=s16 out_of_scope=true -->
### s16-resolved · finding [out-of-scope] · resolves s16: _ledger_owed has no callers

Not caused by this change: the function lost its caller earlier. To be put to the operator with any other out-of-scope finding.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-26T09:27:44+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  an-unknown-landing-holds-the-gate: none
  evidence-from-before-the-merge-passes-nothing: none
  gates-ask-for-what-landed: none
  the-landing-is-kept: none
row_kinds:
  an-unknown-landing-holds-the-gate: none
  evidence-from-before-the-merge-passes-nothing: none
  gates-ask-for-what-landed: none
  the-landing-is-kept: none
run_gate: developer
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-12-batch-landing-evidence--landing-evidence-p2 created=2026-12-26T09:30:58+00:00 -->
### phase-split-2026-12-batch-landing-evidence--landing-evidence-p2 · decision · ask: super-fr#1885 is an ask of its own, reviewable once the baseline of #1954 exists

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-landing-evidence--landing-evidence-p1 created=2026-12-26T09:31:05+00:00 -->
### tier-2026-12-batch-landing-evidence--landing-evidence-p1 · decision · Phase 1 changes which commit every automatic gate pass is judged at, a gate path both routes rely on

<!-- fr:journal kind=finding scope=spec id=s16-resolved-2 created=2026-12-27T00:07:42+00:00 state=fixed resolves=s16 -->
### s16-resolved-2 · finding [fixed] · resolves s16: _ledger_owed has no callers

Deleted here: the brief asks for small findings to be fixed in this PR. It had no caller and no test.

<!-- fr:journal kind=finding scope=spec id=s15-resolved-2 created=2026-12-27T00:56:49+00:00 state=fixed resolves=s15 -->
### s15-resolved-2 · finding [fixed] · resolves s15: Configuration and the runbook are still read at their tips

The finding asked for the spec to say that this stays as it is. It does, under Not in this change, with the reason: configuration and the runbook are reviewed on the branch that holds them. The behaviour itself is unchanged.
