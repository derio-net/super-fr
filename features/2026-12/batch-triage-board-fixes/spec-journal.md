<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-triage-board-fixes

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-25T06:30:23+00:00 input=true -->
### operator-brief · discovery · Batch triage-board-fixes: The triage board tells the truth

Nine member issues, delivered as one PR: super-fr#1814 (the facts-only board shows an
unrecorded First as approved), super-fr#1845 (Batches page scrolls sideways at phone width:
merge-queue report table), super-fr#1847 (a cancelled-only PR the driver will re-run is a
failing-ci Need), super-fr#1900 (the board's readiness does not know a repo is held under
ask), super-fr#1911 (shared_paths suffix matching is pairwise), super-fr#1854 (_URL_RE and
the repo regex accept any host and a repo segment like ../..), super-fr#1855 (forge error
text is printed after redact only, or not even that), super-fr#1179 (drive lock checked only
at the start of each watch iteration), super-fr#2184 (importing triage_kanban_cmd or
triage_admit_cmd before fr.cli fails on a cycle; wanted: every fr.commands module imports on
its own, one test holds it, shared names moved out, no lazy import that only hides the cycle).

Owns triage/views.py, lanes.py, kanban_render.py, history.py, path_match.py and the admit,
issue and kanban commands. Confirm each defect on main first. Fix small findings in this PR
instead of filing them. The other wave 37 batches own the other areas. pytest -n 2 at most in
the container, one run at a time; CI is the suite evidence. New sessions on Opus only. Leave
the PR draft; never approve or merge. No member issue is a phase tracking_issue. The wave
driver owns the PR's mergeability and CI: no fr pr settle loop.

<!-- fr:journal kind=decision scope=spec id=board-reads-live created=2026-12-25T06:30:23+00:00 decided_by=operator -->
### board-reads-live · decision · The board reads the driver's three live answers at render time

Question 1. Chosen over hedged wording from facts alone and over storing the answers in facts.json. Read only when they can change the page; a failed read is said on the page.

<!-- fr:journal kind=decision scope=spec id=verify-candidate created=2026-12-25T06:30:23+00:00 decided_by=operator -->
### verify-candidate · decision · Verified by candidate: CI tests, installed-build scenarios, a 390px browser check

Question 2. No post-merge row, so no gate and no Test Plan.

<!-- fr:journal kind=decision scope=spec id=hosts-stay-open created=2026-12-25T06:30:23+00:00 decided_by=operator -->
### hosts-stay-open · decision · Any well-formed host is still accepted

GitHub Enterprise hosts are supported by --host and tested. The gh and glab adapters already refuse a host the operator is not logged in to (GhHostRefusedError, GlabHostRefusedError), so the parser only checks the shape. Told to the operator with the question round.

<!-- fr:journal kind=decision scope=spec id=light-shape created=2026-12-25T06:30:23+00:00 decided_by=operator -->
### light-shape · decision · One agentic phase, on fr-goal-light

Nine small fixes in one area, read by one reviewer.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-25T06:30:23+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · R5 and R7 are about failed reads and what an error prints

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · R2 cannot work from facts: read_verdict's gate list needs the PR base, and a LivePr built from facts has none

check: codebase
target: spec
evidence: views.py:195-209 builds LivePr from facts with no base; PullRequest has no base field (model.py:418-447); ci_rerun.py:228-233 gates_for(None, ..., "") returns []; ci_rerun.py:89-91 no failing gate -> RED; ci_request.py:318-327 with a clone and base "" reads origin/HEAD and returns [] when .fr/ci.yaml declares nothing; the driver passes view base_ref (wave_driver_snapshot.py:200, wave_driver_reads.py:158-160)
scope: this change adds the board's re-run read, and as designed it gives the wrong answer
With no clone, every cancelled-only PR reads `red` and no note is written. That breaks R2, and it also breaks R5's "the page says what was not read". With a clone, it works only when `.fr/ci.yaml` declares the gates. Fix: have read_board read the PR's base (its `base_ref` in pr_view, one read per red PR beside commit_checks) or the default branch, and write a note when the base cannot be read. Two smaller points. A fresh RerunMemo per render reads a re-run the driver started, which the forge does not show yet, as `rerun`, not `wait` (ci_rerun.py:160-163), so the card text should cover both. read_verdict's `say` lines say "handing back as failing" (ci_rerun.py:155-158), which is the driver's wording, so the board's note should not repeat it.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · R3: a hold through queue_held_reason changes the verdict, but the PR is still admitted, ready and queued

check: codebase
target: spec
evidence: readiness.py:418 admits = d.ok and _admission(...); _admission (readiness.py:197-205) never asks queue_held_reason; batch_drive.py:875-877 puts admitted PRs in Pass.ready (batch_drive.py:1393); wave_queue.py:829-841/1024+ _cands -> _entries -> plan.entries and build/train actions; kanban.py:528-530 queued = entries+waiting, kanban.py:951 ready=plan.ready, waits.py:110 Wait("queue"); wave_queue.py:1321 _base_needs still added; the driver avoids all this with held_plan in _queue_gate (wave_driver_queue.py:617-621, queue_exec.py:1269-1273)
scope: this change adds the hold, and the hold as designed reaches only the verdict and the states
`states` and `queue_line` will read `waiting: <hold>` (wave_queue.py:1476-1477). But Pass.ready, plan.entries and the planned builds still treat the PR as ready, the card's wait reads "queue", and the queue's base Needs still show. Today's two reasons never reach planning: ci None is filtered out at views.py:221-225, and a release refusal goes through refused_repos. Fix: either the board replaces a held repo's QueuePlan with held_plan and drops its batches from `ready`, as the driver does, or _admission returns False while queue_held_reason(qs) holds. T5.S3 should also assert on Pass.ready, plan.entries, the queue actions and the card's wait.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · R1: column_of calls lane_of without the judged approval, so a card's column disagrees with its lane text and the Need

check: consistency
target: spec
evidence: kanban.py:463 column_of -> lane_of(batch, facts, stop); kanban.py:696 _card; views.py:583 needs_you; lanes.py:86-89 judges approval itself; views.py:578-579 "so Needs you now and the columns agree"
scope: this change gives lane_of an approval argument, and the column path does not get it
A First label from an untrusted adder, which the board now reads as Unlabelled, would get the Reviewer hint and Need from _card and needs_you. Its column, from column_of, would still come from the facts-only verdict (First counts as approved, approval.py:247-249). The spec should thread the reads' verdict through column_of too, and the plan should test that column and Need agree.

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · R2: nothing in the design makes the Reviewer lane's card text and Need give way to a re-run

check: consistency
target: spec
evidence: kanban.py:719-723 `red` is set only when the first action is a `warn`; kanban.py:739-740 the lane branch then prints "needs you: PR #n is delivered: approve it" (lanes.py:89); views.py:579 has_row counts only approve-pr/failing-ci/red-pr; handback_plan.py:72-81 a rerun is a `ci-rerun` action and a wait is a `warn` keyed ci-wait
scope: R2 promises this behaviour, and the mechanism is missing from the design
Once lane_of has the approval verdict, a red delivered PR still lands in the Reviewer lane. With a `rerun` verdict its first action is `ci-rerun`, so `red` is None and the card asks for approval. With either verdict, has_row is empty once the ci-wait warn is skipped, so the Reviewer Need "approve it" appears. Name the change: either `_card` treats ci-rerun and ci-wait as the red phrase and has_row counts them, or lane_of yields to `LivePr.rerun`.

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · R10: before_write placed right before facts.json misses debug_cutover.remember's state write

check: codebase
target: spec
evidence: triage_cmd.py:702-712 debug_cutover.remember runs before out.write_text at triage_cmd.py:715; debug_cutover.py:86-105 takes driver_state_lock and writes PENDING with write_text_atomic
scope: this change adds the hook, and where the spec puts it leaves a state write before it
If a driver starts during the forge read, the watch would still write the pending debug cutover (on a scope's first collect) and take the driver's state lock before before_write raises. Call before_write before `target_dir.mkdir` and debug_cutover.remember. T4.S1(b) should also assert that no cutover file was written.

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · R8 departs from the brief's 'shared names moved out, no lazy import that only hides the cycle' without a decision

check: decisions
target: spec
evidence: operator-brief (super-fr#2184 wanted: shared names moved out, no lazy import that only hides the cycle); spec §Imports "Function-level imports that exist today stay"; triage_kanban_cmd.py:374 `from fr.commands.triage_batch_cmd import ci_none_at  # it imports this module`; triage_cmd.py:1398 `from fr.commands.triage_kanban_cmd import (  # it imports this`; triage_drive_loop.py:86-618 function-level triage_batch_cmd imports
scope: the spec chose another shape than the brief asked for and recorded no decision
Moving registration out does end the import-time cycle. I checked the graph: batch -> kanban/drive_loop/triage_cmd, claim -> batch, and no edge back. But it keeps the function-level imports whose own comments say they exist because of the cycle: kanban -> batch while batch -> kanban, and triage_cmd -> kanban while kanban -> triage_cmd. That is exactly the lazy import the brief rules out. Either move the shared names out so those imports can go to the top, or record a decision that keeps them and why.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · The driver-written Backlog gets no checkouts, so its reads cannot use the driver's clones

check: codebase
target: plan
evidence: triage_cmd.py:1381-1391 write_backlog takes no checkouts; wave_driver_execute.py:531-542 the driver's write_backlog port passes none (write_board does, wave_driver_execute.py:445); wave_driver_ports.py:505
scope: the spec promises "the driver's own clone when it gave its checkouts" for every page it writes
The driver's Backlog would read settings and gates only from its working directory's clone, or note every repo as unread. Its Batches page would read through the driver's checkouts. The two pages would then disagree. Add `checkouts=` to write_backlog and pass `self.checkout_paths` from wave_driver_execute.py. That file, and its ports file if its type changes, are missing from the phase's `files`.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · Design shape omits render.py and cli.py, which the design changes

check: consistency
target: spec
evidence: render.py:1001-1015 _needs_section/render_backlog call needs_you and must take reads (plan files list render.py, T5.S4 "the Backlog's render"); cli.py:69 imports triage_app from triage_cmd and changes to the new module (plan T1.S2)
scope: the shape is this change's picture and leaves out two of the files it changes
Add `triage/render.py  # the Backlog's Needs take reads` and `cli.py  # imports triage_app from commands/triage.py` to the tree. If s3/s7 are fixed as proposed, also add the column_of change under kanban.py, and wave_driver_execute.py.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · IssueRef carries one client URL, but the two commands build different ones and must stay byte-equal

check: consistency
target: spec
evidence: triage_admit_cmd.py:101-105 admit builds https://{host}/{repo} (or /{repo}/-/issues/{n} for GitLab); triage_issue_cmd.py:75 issue show builds https://{host}/{repo}{infix}/issues/{n} for every URL ref; plan T2.S2 "stays byte-equal for every reference that was accepted before"
scope: the design and the plan contradict each other on a field this change adds
One `client URL` field cannot be byte-equal to both commands' URLs for the same URL ref. Either IssueRef carries the parts (host, repo, infix) and each command builds its own URL, or the spec picks one URL and drops the byte-equal promise for the other command.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · R5's masking covers the notes only; failed-read text also reaches the verdict, card and Need

check: consistency
target: spec
evidence: label_trust.py:122-125,149-152 put the raw exception in Unread.why; approval.py:642-647 untrusted_label returns it; readiness.py:310 prints "label not counted: <why>"; git_policy/writer.py:180-184 the hold reason embeds the SettingsError text; plan T5.S1 cleans "notes" only
scope: R5 is this change's, and the board publishes these strings
An unread adder becomes Unlabelled(why) with the forge's error inside it, and an unreadable settings file becomes the hold reason with its error. Both are printed on the card, the verdict and the Need, and `--publish` publishes the page. Pass the `why` and the hold reason through redact and visible in read_board, as the notes are, and test it.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · fail_forge redacts the whole message, so redact's home-path rule can eat the owner of an issue URL

check: codebase
target: spec
evidence: debt/render.py:34 _HOME `(?:/Users|/home)/[^/\s]+` -> `~`, applied by redact (debt/render.py:74-85); spec §Issue references "both commands use it for all their errors"; triage_admit_cmd.py:94 an error echoes the key/URL; triage_admit_cmd.py:197-203 an error that exits 1
scope: unsure — the whole-message redaction is new for admit; issue show already does it (triage_issue_cmd.py:48)
An admit error that names `https://github.com/home/x/issues/5` would print `https://github.com~/issues/5`, and the operator loses the repo they gave. Redact only the forge's text (the exception) and run visible over the whole line, or accept the rule and say so. fail_forge must also keep admit's exit code 1 for a half-written admission.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The driver-written page reads again what the same pass just read

check: codebase
target: spec
evidence: spec §Live answers "When the driver writes the page, the reads are made again"; wave_driver_snapshot.py:183-187 the pass already judged untrusted_label through self.trust; wave_driver_reads.py:150-161 it already set LivePr.rerun; wave_driver_reach.py:280-293 it already cached unattended_hold
scope: unsure — a cost this change adds on every driver pass, which R4 bounds but does not avoid
Each driver pass would repeat the label-event, permission, commit_checks and settings reads for every labelled, red or held repo. That spends quota on a paced driver, and the page can disagree with the pass that ran just before it. When the driver writes the page, build BoardReads from its own snapshot (approvals, live[*].rerun, _under_ask), or reuse its TrustReader and memo.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · plan: tasks 1 to 4 have no refactor step and give no reason

check: plan
target: plan
evidence: 01.yaml P1.T1-T4 run RED -> GREEN -> Commit; only P1.T5.S5 is a REFACTOR
scope: the light shape requires red -> green -> refactor, or a reason for none
Add a refactor step to T1-T4, or one line each saying why none is needed. For example, T2 deletes `_KEY_RE`, `_URL_RE`, `_REPO_RE` and `_checked`, which is itself the cleanup.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · plan: the spec does not say where `fr triage queue list` prints the notes, and T5.S3 does not test it

check: consistency
target: plan
evidence: R5 "The page says what was not read"; triage_queue_cmd.py:317-345 queue list prints only queue lines to stdout; plan T5.S3 "the notes are on the pages"
scope: R4 makes queue list use the same reads, and its output for an unread answer is undefined
queue list is not a page, so an unread adder, check or settings read would leave no trace there. Say where it prints them (one stderr line per cause, say). Have T5.S3 and the triage-board-truth scenario assert it, and fix its docstring "Read-only, from the collected facts".

<!-- fr:journal kind=finding scope=spec id=s15 created=2026-12-25T06:50:06+00:00 state=open review_scope=in -->
### s15 · finding [open] (reviewer: in scope) · The spec edits files outside the brief's owned set, and the plan names only wave_queue.py's overlap

check: decisions
target: plan
evidence: operator-brief "Owns triage/views.py, lanes.py, kanban_render.py, history.py, path_match.py and the admit, issue and kanban commands ... The other wave 37 batches own the other areas"; plan files add cli.py, triage_cmd.py, triage_queue_cmd.py, triage_drive_loop.py, kanban.py, render.py, wave_queue.py; _prose.md names only docs-and-validator's wave_queue.py
scope: unsure — the edits are needed for R4/R8, but the brief asks other batches' areas to be left to them
Check each non-owned file against the other wave 37 batches and record the result in _prose.md, as was done for wave_queue.py, so a merge conflict with a sibling batch is not a surprise.

<!-- fr:journal kind=review scope=spec id=spec-plan-review-1 created=2026-12-25T06:50:06+00:00 -->
### spec-plan-review-1 · review · independent spec review: 15 findings

findings: s1-s15 (all in scope)
verified:
- packages/fr/src/fr/triage/approval.py:642 — untrusted_label(trust, number, label)
- packages/fr/src/fr/triage/approval.py:100,109,247 — Unlabelled(why), First, is_approved counts First
- packages/fr/src/fr/triage/label_trust.py:105 — TrustReader(client, repo), never raises
- packages/fr/src/fr/triage/wave_driver_snapshot.py:183 — the driver turns an untrusted First into Unlabelled(why)
- packages/fr/src/fr/triage/readiness.py:310 — "label not counted: <why>"
- packages/fr/src/fr/triage/ci_rerun.py:132,228,237 — read_verdict(client, repo, head, gates, memo, say, handed=), gates_for(root, client, repo, base), batch_handed_back
- packages/fr/src/fr/triage/batch_drive_types.py:63,90 — LivePr.rerun: RerunVerdict | None
- packages/fr/src/fr/triage/handback_plan.py:31,64,83 — CI_WAIT, rerun_actions, red_actions
- packages/fr/src/fr/git_policy/writer.py:169 — refuse_unattended_under_ask(root), fails closed on unreadable settings
- packages/fr/src/fr/triage/wave_driver_queue.py:379 — _queue_refusal (the driver holds before planning)
- packages/fr/src/fr/triage/wave_queue.py:101,358 — QueueConfig; queue_held_reason order (release refusal, ci None, halt)
- packages/fr/src/fr/triage/readiness.py:387,524 — batch and operator verdicts become queue-held from queue_held_reason
- packages/fr/src/fr/triage/wave_queue.py:1476,1536,1625 — states/_verdict_state read `waiting: <reason>`; queue_line reads states
- packages/fr/src/fr/triage/views.py:164,378,692 — drive_snapshot, needs_you, next_up (next_up plans dispatch only, never a merge)
- packages/fr/src/fr/triage/kanban.py:488,893 — _default_plan, build_board
- packages/fr/src/fr/triage/lanes.py:42 — lane_of(batch, facts, stop)
- packages/fr/src/fr/commands/triage_kanban_cmd.py:411,514,642,684 — board_gated, write_board(checkouts=), recollect, _watch
- packages/fr/src/fr/triage/drive_lock.py:64 — live_driver(target)
- packages/fr/src/fr/commands/triage_cmd.py:119,604,612,1381 — fail, collect_into(after_write=), write_backlog
- packages/fr/src/fr/commands/triage_cmd.py:1525-1535 — the eleven trailing sibling imports (the cycle)
- packages/fr/src/fr/commands/triage_drive_loop.py:678-680 — trailing imports; moving them to the top adds no cycle once triage_cmd stops importing siblings
- packages/fr/src/fr/cli.py:69,193 — triage_app import and add_typer
- tests/unit/test_reconcile_closeout.py:12,133 — invokes triage_cmd.triage_app but imports triage_state_cmd itself, so it does not depend on the side effect
- tests/conftest.py:438-441 — cycle comment to correct
- no module outside fr/commands imports fr.commands at top level (grep)
- packages/fr/src/fr/commands/triage_queue_cmd.py:317 — queue list uses _default_plan
- packages/fr/src/fr/triage/kanban_render.py:117,580 and history.py:80,479 — both pages style .wave-scroll; report_table is shared
- packages/fr/src/fr/triage/path_match.py:47 and batch.py:972 — shared_paths pairwise over same_file
- packages/fr/src/fr/commands/triage_admit_cmd.py:48-51 and triage_issue_cmd.py:52-58 — _KEY_RE/_URL_RE accept `..` and Unicode; _REPO_RE/_checked only in issue show
- packages/fr/src/fr/triage/batch_dispatch.py:216 — visible keeps \n and \t
- packages/fr/src/fr/debt/render.py:74 — redact keeps `--digest sha256:<hex>`
- packages/fr/src/fr/gh.py:148, glab.py:57 — GhHostRefusedError, GlabHostRefusedError
- packages/fr/pyproject.toml:5 — Python >=3.14, so the plan's `python -P` works
- decisions board-reads-live, verify-candidate, hosts-stay-open, light-shape — honoured by R4/R5, Verification, R6, one phase

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-25T06:50:06+00:00 lens=security step=spec-plan-review -->
### lens-security-1 · lens · R5 to R7 parse outside references and publish forge error text (the spec reviewer's suggestion)

<!-- fr:journal kind=decision scope=spec id=lazy-imports-kept created=2026-12-25T06:50:06+00:00 -->
### lazy-imports-kept · decision · Function-level imports older than this change stay, except the board's own

s6. The cycle is cut where it starts, the registration at the end of triage_cmd, and no lazy import is added. ci_none_at and ci_is_none move to fr.triage so the board needs none. The ones left hide no import failure, and removing them would split files the driver-fixes batch changes in this wave.

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: R2 cannot work from facts: read_verdict's gate list needs the PR base, and a LivePr built from facts has none

The spec says read_board reads the PR's base (one pr_view per red PR), notes a base it cannot read, words its own notes, and says why a render may say re-run for one just asked for.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: R3: a hold through queue_held_reason changes the verdict, but the PR is still admitted, ready and queued

R3 names every surface; a hold admits nothing and the plan is one queue-held action with no entries.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: R1: column_of calls lane_of without the judged approval, so a card's column disagrees with its lane text and the Need

column_of takes the judged approval too.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: R2: nothing in the design makes the Reviewer lane's card text and Need give way to a re-run

The spec names has_row and _card as the places that give way to ci-rerun and ci-wait.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: R10: before_write placed right before facts.json misses debug_cutover.remember's state write

before_write runs before the first state write, debug_cutover.remember included.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: R8 departs from the brief's 'shared names moved out, no lazy import that only hides the cycle' without a decision

ci_none_at and ci_is_none leave the batch commands; the rest is the recorded decision lazy-imports-kept.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: The driver-written Backlog gets no checkouts, so its reads cannot use the driver's clones

The driver passes its own answers to write_backlog and write_board, so neither needs checkouts for them; wave_driver_execute.py is named in the spec.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: Design shape omits render.py and cli.py, which the design changes

Both files, and the others the corrections add, are in the design shape.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: IssueRef carries one client URL, but the two commands build different ones and must stay byte-equal

IssueRef carries the parts; each command builds its own URL.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: R5's masking covers the notes only; failed-read text also reaches the verdict, card and Need

R5 covers every text, cleaned in read_board.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: fail_forge redacts the whole message, so redact's home-path rule can eat the owner of an issue URL

fail_forge masks the exception's text only and keeps the exit code.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The driver-written page reads again what the same pass just read

A page the driver writes takes the answers of its last snapshot (R4).

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: plan: the spec does not say where `fr triage queue list` prints the notes, and T5.S3 does not test it

R5: on stderr for fr triage queue list.

<!-- fr:journal kind=finding scope=spec id=s15-resolved created=2026-12-25T06:50:06+00:00 state=fixed resolves=s15 -->
### s15-resolved · finding [fixed] · resolves s15: The spec edits files outside the brief's owned set, and the plan names only wave_queue.py's overlap

The spec lists the files and the two batches that expect to change some of them.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-25T06:50:06+00:00 state=refuted resolves=s13 -->
### s13-resolved · finding [refuted] · resolves s13: plan: tasks 1 to 4 have no refactor step and give no reason

fr-plan asks for a refactor step or a reason in the phase's step record, and says that at plan time it is a guess. Task 5 has the step; tasks 1 to 3 are themselves clean-ups. The executor states each reason in its record, and the phase's resolve enforces it.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-25T06:51:06+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  board-agrees-with-the-driver: none
  issue-reference-refused: none
  queue-report-fits-phone: none
  shared-files-same-answer: none
  triage-commands-import-alone: none
  watch-yields-to-a-driver: none
row_kinds:
  board-agrees-with-the-driver: candidate
  issue-reference-refused: candidate
  queue-report-fits-phone: none
  shared-files-same-answer: none
  triage-commands-import-alone: none
  watch-yields-to-a-driver: none
run_gate: none
run_kind: candidate
```
