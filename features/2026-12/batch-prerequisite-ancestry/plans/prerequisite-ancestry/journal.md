<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-prerequisite-ancestry--prerequisite-ancestry

<!-- fr:journal kind=decision scope=plan id=requires-cold-start-moved created=2026-12-30T13:16:32+00:00 phase=1 -->
### requires-cold-start-moved · decision · The cold-start decision is `branchrefs.cold_start_base`, and it names why local HEAD was taken (phase 1)

`_cold_start_base` left `isolation/local.py` (1719 lines, budget 1735, not raised) for `fr.isolation.branchrefs.cold_start_base`, which takes the lifecycle's four git reads as callables and returns `ColdStart(start_point, line, fallback)`. `fallback` is the reason the start fell back to local HEAD (no origin remote, origin unreachable, git fetch origin failed, `--no-fetch` with no local tracking ref, the default ref missing after a fetch) and None for a found ref and for `--base`, so a branch with a record refuses exactly those starts. The printed lines are byte for byte today's.

<!-- fr:journal kind=decision scope=plan id=requires-fr-start-name created=2026-12-30T13:16:32+00:00 phase=1 -->
### requires-fr-start-name · decision · The driver's recorded start is read by `requires.fr_start`, not `recorded_start` (phase 1)

`fr.isolation.landing.recorded_start` already exists and means the state record's `base_sha`; a second function of that name in `fr.isolation.requires` would read as the same thing. `fr_start` reads `branch.<b>.fr-start`. A local branch whose tip equals it is the driver's new branch: `_git_worktree_add` returns it as `base_sha` and the preserved-records restore runs with `new_branch=True`.

<!-- fr:journal kind=decision scope=plan id=requires-one-refusal created=2026-12-30T13:16:32+00:00 phase=1 -->
### requires-one-refusal · decision · One refusal builder, `requires.refusal`, for every start that is refused (phase 1)

`requires.check` (a start that lacks a landing) and `requires.local_head_refusal` (a new branch from local HEAD) both build their RequiresError through `requires.refusal`, which says nothing was made, switched or changed and names the recovery. `up` in devcontainer and host-worktree mode (`_git_worktree_add`), external mode (`_ensure_branch`, before any `git switch`) and `ensure_run_workspace` (cases 1 and 2 through `requires.check_checkout`; case 3 through `up`) all raise it. RequiresError subclasses IsolationError, so the CLIs' exit 2 holds. A landing `fr isolation up --requires` adds carries the label `--requires`; one already recorded keeps its own label.

<!-- fr:journal kind=discovery scope=plan id=requires-unreachable-origin-at-the-cli created=2026-12-30T13:16:32+00:00 phase=1 -->
### requires-unreachable-origin-at-the-cli · discovery · At the CLI an unreachable origin is refused by the placement read before the branch is classified (phase 1)

`fr isolation up` reads the quiet switch on origin first (R23) and refuses an unreachable origin there, before `_git_worktree_add`, with or without a record. So the scenario shows that refusal unchanged, and reaches the local-HEAD start through the way in it names, `--no-fetch` with no local origin/main: today's warning without a record, refused with one. The origin-unreachable fallback itself (the branch probe fails after the switch read passed) is pinned in tests/unit/test_isolation_requires_up.py through `_git_worktree_add`, with and without a record.

<!-- fr:journal kind=discovery scope=plan id=requires-macos-non-utf8-names created=2026-12-30T13:16:32+00:00 phase=1 -->
### requires-macos-non-utf8-names · discovery · Two test_isolation_superseded tests fail on this macOS host with or without this change (phase 1)

`test_nul_delimited_history_preserves_path_identity[a\udcffb]` and `test_cr_and_non_utf8_names_cannot_take_credit_for_siblings` fail with `OSError: [Errno 92] Illegal byte sequence`: APFS refuses a non-UTF-8 file name. They fail the same with this phase's changes stashed, so they are the host's, not this change's; CI on Linux runs them.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-30T13:16:32+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

A new leaf module with one git helper (`_git`) and one error wording (`_words`) every function shares; nothing duplicated to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-30T13:16:32+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

A scenario script, its one-line test and documentation; the scenario's repeated assertion became its `refused` helper as it was written, so nothing was left to clean.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · A repository git refuses to read (dubious ownership, or none) yields "no record", so a checkout lacking a landing passes; read with `git config --local` (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · The printed recovery (`git branch -D`, then rerun) drops the record, and the rerun checks out a stale origin/<b> without the landing (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · Recovery steps cannot be carried out for a workspace, a local or remote branch without one, external mode (`--base` ignored) and `fr run start` (no `--base`) (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · An empty `fr-requires` value is filtered out and read as no record instead of raising (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · A mistaken `--requires` blocks the branch with no documented removal, the refusal says nothing changed though the record did, and invalid branch names are recorded (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · `down` then `up` of a branch still at its `fr-start` treats it as new and does not restore its own preserved records (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · Every reused local branch with no record makes an extra `fr-start` config read that can fail the `up`; read it only when landings exist (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · The printed scratch-worktree merge stops on a conflict before its cleanup, leaving the branch checked out in an unnamed temporary directory, and neither the message nor the rerun gives a way on (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · The printed rerun drops the original command's --stealth and --repo, so following it after `fr run start --stealth` makes a repo-placement workspace that the stealth start then refuses (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · `fr run start` adds "After that, run `fr run start` again" to every RequiresError, including an unreadable or malformed record that prints no recovery step (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · For a new branch the steps only say to wait and rerun, with no fetch or `--unshallow`: a shallow clone, or a rerun with `--no-fetch`, is refused forever though origin's default branch holds the landing (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · In external mode, following the steps of a refused `fr run start` on a new branch detaches HEAD and starts the run there: the branch is never created and the run file is left uncommitted (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · "Run the same `fr isolation up` again" repeats a `--base` that lacks the landing, so the numbered steps are refused every time (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r14 · finding [open] (reviewer: in scope) · In a single-branch clone of another branch the printed fetch brings no origin/<default>, so `remote set-head origin --auto` fails and the merge of origin/HEAD has nothing to merge (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r15 · finding [open] (reviewer: in scope) · The external-mode merge step gives no conflict guidance, though the explainer and the skill say the message does (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r16 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r16 · finding [open] (reviewer: in scope) · The printed fetch takes the default branch's name from the clone's cached origin/HEAD without asking origin: after origin renames its default branch, step 1 fails on a missing ref and a reused workspace is refused every time (phase 1)

<!-- fr:journal kind=finding scope=plan id=p1-r17 created=2026-12-30T14:43:55+00:00 phase=1 state=open review_scope=in -->
### p1-r17 · finding [open] (reviewer: in scope) · With origin/HEAD unset, a default branch not called main and no forge answer, a `--no-fetch` rerun still looks for origin/main after the printed fetch and is refused every time, though the explainer says it finds the fetched branch (phase 1)

<!-- fr:journal kind=review scope=plan id=p1-review created=2026-12-30T14:43:55+00:00 phase=1 -->
### p1-review · review · Independent review of phase 1: 17 in-scope findings over one review and four fix checks, all fixed (phase 1)

ReviewerP1 raised p1-r1 to p1-r7 over ebbf5e5f..230d938d. Fix checks by fresh agents: CheckerP1 (p1-r8 to p1-r10), CheckerP1b (p1-r11 to p1-r15), CheckerP1c (p1-r16, p1-r17), CheckerP1d (none). The operator allowed the fourth round.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: A repository git refuses to read (dubious ownership, or none) yields "no record", so a checkout lacking a landing passes; read with `git config --local` (phase 1)

f40eb0fe4c: the record is read and written with git config --local, so an unreadable repository raises; tested.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: The printed recovery (`git branch -D`, then rerun) drops the record, and the rerun checks out a stale origin/<b> without the landing (phase 1)

f40eb0fe4c, ed3af54ede: no recovery deletes a branch, and the rerun carries --requires for every landing.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: Recovery steps cannot be carried out for a workspace, a local or remote branch without one, external mode (`--base` ignored) and `fr run start` (no `--base`) (phase 1)

f40eb0fe4c, ed3af54ede: one way out per kind of start; the tests run the printed steps.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: An empty `fr-requires` value is filtered out and read as no record instead of raising (phase 1)

f40eb0fe4c: an empty value raises; tested.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: A mistaken `--requires` blocks the branch with no documented removal, the refusal says nothing changed though the record did, and invalid branch names are recorded (phase 1)

f40eb0fe4c: the refusal says the record stays and prints how to take out one landing; invalid branch names are refused first.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: `down` then `up` of a branch still at its `fr-start` treats it as new and does not restore its own preserved records (phase 1)

f40eb0fe4c: fr-start is dropped once the first worktree exists.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: Every reused local branch with no record makes an extra `fr-start` config read that can fail the `up`; read it only when landings exist (phase 1)

f40eb0fe4c: fr-start is read only when the branch has landings.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: The printed scratch-worktree merge stops on a conflict before its cleanup, leaving the branch checked out in an unnamed temporary directory, and neither the message nor the rerun gives a way on (phase 1)

ed3af54ede: the merge happens in a named worktree, with conflict guidance and a separate remove step.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: The printed rerun drops the original command's --stealth and --repo, so following it after `fr run start --stealth` makes a repo-placement workspace that the stealth start then refuses (phase 1)

ed3af54ede: the last step repeats the same command, so its options stay.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: `fr run start` adds "After that, run `fr run start` again" to every RequiresError, including an unreadable or malformed record that prints no recovery step (phase 1)

ed3af54ede: only a refused start (StartRefusedError) carries recovery text.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: For a new branch the steps only say to wait and rerun, with no fetch or `--unshallow`: a shallow clone, or a rerun with `--no-fetch`, is refused forever though origin's default branch holds the landing (phase 1)

a9b02ec0cb: every kind starts with a fetch, with --unshallow in a shallow clone.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: In external mode, following the steps of a refused `fr run start` on a new branch detaches HEAD and starts the run there: the branch is never created and the run file is left uncommitted (phase 1)

a9b02ec0cb: external mode makes the branch instead of detaching HEAD.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: "Run the same `fr isolation up` again" repeats a `--base` that lacks the landing, so the numbered steps are refused every time (phase 1)

a9b02ec0cb: the last step says to drop or change a stale --base.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r14 -->
### p1-r14-resolved · finding [fixed] · resolves p1-r14: In a single-branch clone of another branch the printed fetch brings no origin/<default>, so `remote set-head origin --auto` fails and the merge of origin/HEAD has nothing to merge (phase 1)

a9b02ec0cb: the fetch names origin's default branch with an explicit refspec.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r15 -->
### p1-r15-resolved · finding [fixed] · resolves p1-r15: The external-mode merge step gives no conflict guidance, though the explainer and the skill say the message does (phase 1)

a9b02ec0cb: the external merge step uses the shared conflict wording.

<!-- fr:journal kind=finding scope=plan id=p1-r16-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r16 -->
### p1-r16-resolved · finding [fixed] · resolves p1-r16: The printed fetch takes the default branch's name from the clone's cached origin/HEAD without asking origin: after origin renames its default branch, step 1 fails on a missing ref and a reused workspace is refused every time (phase 1)

85bf56bf13: origin is asked for its default branch first; tested after a rename.

<!-- fr:journal kind=finding scope=plan id=p1-r17-resolved created=2026-12-30T14:43:55+00:00 phase=1 state=fixed resolves=p1-r17 -->
### p1-r17-resolved · finding [fixed] · resolves p1-r17: With origin/HEAD unset, a default branch not called main and no forge answer, a `--no-fetch` rerun still looks for origin/main after the printed fetch and is refused every time, though the explainer says it finds the fetched branch (phase 1)

85bf56bf13: a step records the default branch's name in the clone; tested with it unset and out of date.

<!-- fr:journal kind=decision scope=plan id=p2-record-through-requires created=2026-12-30T17:00:01+00:00 phase=2 -->
### p2-record-through-requires · decision · The dispatch writes the record through fr.isolation.requires.record; only the branch goes through gitseam.Checkout.make_branch (phase 2)

The record's owner is `fr.isolation.requires`, which the worker reads; a second writer of the same git config keys in gitseam would be a second convention. The branch is made by `Checkout.make_branch` (`git branch --no-track`), which fails rather than moves a branch that appeared meanwhile.

<!-- fr:journal kind=decision scope=plan id=p2-adopt-default-records-only created=2026-12-30T17:00:01+00:00 phase=2 -->
### p2-adopt-default-records-only · decision · Adopting a session on the default branch records the landings and makes no branch; `fr isolation up` makes it (phase 2)

Making the branch before `up` would make a re-run of a stopped adopt refuse the branch as one that already exists (`reusable_workspace` with no workspace). The record is written first, so the `up` that enters the workspace checks its new start against it (phase 1).

<!-- fr:journal kind=decision scope=plan id=p2-board-not-checked created=2026-12-30T17:00:01+00:00 phase=2 -->
### p2-board-not-checked · decision · The board never reports a missing proof as unproven; it reads `not checked here` (phase 2)

`drive_snapshot` builds `proofs_read=False`; a batch whose repositories have no clone gets no proof, so `pass_gate` says NOT_CHECKED and `next_up` never calls it next. The driver's snapshot sets `proofs_read=True`, so a missing answer there is NOT_PROVEN, a hold. `board_proofs` reads a clone only for a proposed batch with prerequisites.

<!-- fr:journal kind=decision scope=plan id=p2-scenario-driver-pass created=2026-12-30T17:00:01+00:00 phase=2 -->
### p2-scenario-driver-pass · decision · The scenario runs the driver's pass decisions and its real dispatch, not the whole loop (phase 2)

fixtures/prerequisite-landings.py runs each pass as the driver does with --yes (`pass_proofs` over a fetched clone, `drive_pass`, `dispatch_batch` with `read_errors=True`, a lost proof held as `_act` holds it) over real repositories, FakeGhClient and a stub runner that runs the installed `fr isolation up --requires` itself. The lease, claims sync, collect and page writes of `fr triage batch drive` are left out: a fake forge for all of them is the merge-train scenarios' size. With the pass gate broken to ignore holds, the scenario failed (a batch dispatched through a failed fetch); restored, it passes through the candidate install.

<!-- fr:journal kind=discovery scope=plan id=p2-replace-fixtures-are-repositories created=2026-12-30T17:00:01+00:00 phase=2 -->
### p2-replace-fixtures-are-repositories · discovery · Fake clones in the replace and drive-command tests are now `git init`ed repositories (phase 2)

`batch replace`, the idle restart and a fresh recovery session read the batch branch's record in the clone and fail closed when git cannot read it, so the fixtures whose clone path was a bare directory (test_triage_batch_replace's env, test_triage_batch_drive_cmd's checkout and primary worktree) now make it a repository.

<!-- fr:journal kind=discovery scope=plan id=p2-superseded-host-failures created=2026-12-30T17:00:01+00:00 phase=2 -->
### p2-superseded-host-failures · discovery · The two test_isolation_superseded failures are the host's, on origin/main too (phase 2)

`test_nul_delimited_history_preserves_path_identity[a\udcffb]` and `test_cr_and_non_utf8_names_cannot_take_credit_for_siblings` fail with `OSError: [Errno 92] Illegal byte sequence` in pathlib's mkdir of a non-UTF-8 name on APFS; origin/main's copy of the file fails the same here, and this branch changes neither the test nor fr/isolation/superseded.

<!-- fr:journal kind=discovery scope=plan id=p2-change-fragment-unchecked-locally created=2026-12-30T17:00:01+00:00 phase=2 -->
### p2-change-fragment-unchecked-locally · discovery · scripts/check-change-fragment.py could not judge the fragment before the push (phase 2)

Under quiet the script reads the fragment from origin/fr by GITHUB_HEAD_REF; the fragment (`schema_version: 1`, `bump: minor`) is committed on the local fr checkout (8b57d9739e) and is read there once the driver pushes.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-30T17:00:01+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

dependency_state_at is the one rule; meets_dependency, its last callers (placement_gate, replay, views, kanban, batch list, drive_pass) and the pass's dead/meets checks went with it

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-30T17:00:01+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

prerequisites.py reuses fr.isolation.requires (missing, start_of, check's steps) rather than a second ancestry check; nothing duplicated was left

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-30T17:00:01+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

_cloud_preflight moved to cloud_brief.py and the pass's checks to prerequisites.pass_gate; the driver's runner rule became prerequisites.runs_here, shared with the board

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t5 created=2026-12-30T17:00:01+00:00 phase=2 -->
### no-refactor-p2-t5 · discovery · no-refactor-because P2.T5 (phase 2)

a scenario, its test and documentation; the scenario's repeated pass became World.drive and its recovery-following became follow() as they were written, so nothing was left to clean

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · On GitLab and Gitea the new typed-obligations read raises UnsupportedForgeOperation, which READ_ERRORS does not hold: read_board (the pages) and batch adopt crash where the board gave a proof before (phase 2)

Returned by CheckerP2 to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · batch adopt skips its record step when every prerequisite is waived, so a waived landing stays in the branch's record and isolation up, restart and replace still refuse (phase 2)

Returned by CheckerP2 to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · batch waive stamps the plain clock while a waiver older than the prerequisite's last event no longer counts: with clock skew it prints "waived" and the batch stays blocked (phase 2)

Returned by CheckerP2 to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · The gate reason (StartProof.gate) carries PR label text uncleaned, so batch dispatch, batch adopt and the driver's hold line can print control characters from a malformed gate label (phase 2)

Returned by CheckerP2 to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · The driver's pages read every merged prerequisite's PR comments again on each render, although the pass has just read the same typed obligations (phase 2)

Returned by CheckerP2 to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · The default-branch adopt test claims the record is written before the workspace is entered, but reversing the two steps leaves the tests green (phase 2)

Returned by CheckerP2 to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2-r7 · finding [open] (reviewer: in scope) · Phase 2's git init in the drive checkout fixture broke test_triage_default_checkout.py, whose clone into that directory failed at fd0054b66; already fixed at e62a32bf0 in tests/unit/test_triage_default_checkout.py (phase 2)

Returned by CheckerP2 to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2a-r1 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2a-r1 · finding [open] (reviewer: in scope) · A prerequisite in a repository with no clone raises typer.Exit out of the proof and stops the whole driver (phase 2)

Returned by ReviewerP2a to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2a-r2 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2a-r2 · finding [open] (reviewer: in scope) · `batch dispatch` by hand launches past a held ops-post gate (waived or not) and past an unwaived partial prerequisite (phase 2)

Returned by ReviewerP2a to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2a-r3 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2a-r3 · finding [open] (reviewer: in scope) · An unreadable workspace raises PermissionError out of `prove` and aborts every pass instead of holding one batch (phase 2)

Returned by ReviewerP2a to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2a-r4 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2a-r4 · finding [open] (reviewer: in scope) · Following the printed recovery for a stale origin-only branch leads to the "already on origin" refusal, which stops the driver (phase 2)

Returned by ReviewerP2a to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2a-r5 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2a-r5 · finding [open] (reviewer: in scope) · Every stale-start hold runs its own `git ls-remote` (up to 60 s), per batch, on each pass and each board render (phase 2)

Returned by ReviewerP2a to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2a-r6 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2a-r6 · finding [open] (reviewer: in scope) · One live batch in an uncloned repository makes the idle restart skip every session (phase 2)

Returned by ReviewerP2a to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2a-r7 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2a-r7 · finding [open] (reviewer: in scope) · A hand dispatch can never prove a cross-repository prerequisite, and its recovery names a next pass that does not exist (phase 2)

Returned by ReviewerP2a to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2a-r8 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2a-r8 · finding [open] (reviewer: in scope) · After origin changes its default branch the hold uses the cached old name and prints advice that is wrong or never clears (phase 2)

Returned by ReviewerP2a to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2a-r9 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2a-r9 · finding [open] (reviewer: in scope) · A waiver does not cover a landing already in the branch's record, so the batch launches into a worker refusal (phase 2)

Returned by ReviewerP2a to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2b-r1 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2b-r1 · finding [open] (reviewer: in scope) · `batch adopt` and hand `batch dispatch` never ask the stage and gate rule: a prerequisite owing ops-post, or an unwaived partial one, is accepted and launched (phase 2)

Returned by ReviewerP2b to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2b-r10 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2b-r10 · finding [open] (reviewer: in scope) · The replay ends a waived dependent's waiting span at the prerequisite's end, not at the waiver (phase 2)

Returned by ReviewerP2b to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2b-r11 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2b-r11 · finding [open] (reviewer: in scope) · The `--after` help still says obsolete meets it, and AGENTS.md:377 and herdr-control-sessions.md:550 still say writers stamp schema 20 (phase 2)

Returned by ReviewerP2b to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2b-r2 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2b-r2 · finding [open] (reviewer: in scope) · Forge and git text in a hold is printed uncleaned by `batch dispatch`, `batch adopt` and the driver: a token and control characters reach the terminal (phase 2)

Returned by ReviewerP2b to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2b-r3 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2b-r3 · finding [open] (reviewer: in scope) · R14 and lost-proof wiring is untested: removing adopt's proof, the restart exclusion or the executor's hold catch leaves the tests I ran green (phase 2)

Returned by ReviewerP2b to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2b-r4 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2b-r4 · finding [open] (reviewer: in scope) · The scenario never runs `batch drive`, the real stop after the launch (event not written) or the chain's second start; a loop test with a real proof is feasible and missing (phase 2)

Returned by ReviewerP2b to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2b-r5 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2b-r5 · finding [open] (reviewer: in scope) · Pages and `queue list` read one merged PR once per dependent per render, and run a `git ls-remote` per stale start, on every driver pass too (phase 2)

Returned by ReviewerP2b to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2b-r6 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2b-r6 · finding [open] (reviewer: in scope) · A waived left-scope prerequisite makes `board_proofs` skip the batch, so the pages say "not checked here" for a batch the driver would start (phase 2)

Returned by ReviewerP2b to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2b-r7 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2b-r7 · finding [open] (reviewer: in scope) · `batch edit` keeps the waiver of a removed prerequisite, and it counts again when the prerequisite is added back or returns to the same stage (phase 2)

Returned by ReviewerP2b to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2b-r8 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2b-r8 · finding [open] (reviewer: in scope) · The printed `fr triage batch waive` and `edit` recovery commands carry no scope arguments and exit 2 as printed (phase 2)

Returned by ReviewerP2b to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2b-r9 created=2026-12-30T19:23:25+00:00 phase=2 state=open review_scope=in -->
### p2b-r9 · finding [open] (reviewer: in scope) · Adopt with a prerequisite in another repository is always refused with "the next pass checks again", which is untrue for adopt, replace and hand dispatch (phase 2)

Returned by ReviewerP2b to a review that was abandoned (ticket 05a4ba013564); kept by fr at the abandon.

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r8 · finding [open] (reviewer: in scope) · The Batches card shows "queued" for a dependent whose proof the stage and ops-post gate holds (typed obligations owed or unread), naming no prerequisite or way out (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r9 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r9 · finding [open] (reviewer: in scope) · The printed `batch edit` way out is refused for a cancelled or abandoned dependent, which on GitLab and Gitea leaves it no way to be dispatched or adopted again (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r10 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r10 · finding [open] (reviewer: in scope) · A landing hold is not asked again on a quiet pass, so a failed read or a followed local recovery can wait 15 minutes or more although the text says the next pass checks again (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r11 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r11 · finding [open] (reviewer: in scope) · A forge answer that is not JSON raises ValueError past READ_ERRORS, ends the whole pass and stops unrelated batches, and makes read_board raise (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r12 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r12 · finding [open] (reviewer: in scope) · Removing a prerequisite with `batch edit` leaves its landing in the branch's record, so a stale branch is launched into a worker refusal (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r13 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r13 · finding [open] (reviewer: in scope) · Driver wiring is untested: mutants of the partial ops-post read, the cross-repository clones, the taken-branch hold, the page handovers, the unstarted count and queue list's proofs survive (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r14 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r14 · finding [open] (reviewer: in scope) · Hand dispatch of an already dispatched batch prints a stale-start hold with merge steps instead of saying it was already started (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r15 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r15 · finding [open] (reviewer: in scope) · The recovery commands on the pages carry no --dir or --workspace, so pasted elsewhere they read another state or none (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r16 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r16 · finding [open] (reviewer: in scope) · With origin/HEAD unset, read_board runs `git remote set-head` (contacting origin and writing the clone) and continuing runs ls-remote, against the plan and the docs (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r17 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r17 · finding [open] (reviewer: in scope) · A failed merged-PR read is not kept, so it is repeated once per dependent in each render and pass (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r18 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r18 · finding [open] (reviewer: in scope) · fr-triage.md:72 still shows `schema: 20` for a new file, and the model.py:2236 comment names the removed meets_dependency (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r19 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r19 · finding [open] (reviewer: in scope) · The 10-pass retry limit restarts only when the queue's records change and is shared by every hold and the queue of a repo, so passes with forge or judgement changes use it up and a later landing waits for the next pass that reads the repo, against the printed text (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r20 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r20 · finding [open] (reviewer: in scope) · A failed read of a merged prerequisite's typed obligations gives a gate wait, not a hold, so the next pass stays quiet and does not ask again although the text says they are read again each time (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r21 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r21 · finding [open] (reviewer: in scope) · board_proofs reads the clone's default branch outside any guard, so a clone it cannot enter makes read_board raise PermissionError where it gave a hold before (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r22 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r22 · finding [open] (reviewer: in scope) · The card of a gated dependent in Waiting says it waits for the queue and shows the prerequisite as satisfied, against its own hint (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r23 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r23 · finding [open] (reviewer: in scope) · The page scope arguments' wiring (driver backlog, write_board, write_backlog, backlog command) and the recheck after a hold found at dispatch are untested: all five mutants survive 642 tests (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r24 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r24 · finding [open] (reviewer: in scope) · The page snapshot's new dep_lifecycle makes pass_gate answer waiting for a dependent the page has no proof of (no readable clone or no origin/HEAD), so its Batches card says "queued" in Proposed with the prerequisite satisfied, where it said its landings were not checked here (phase 2)

<!-- fr:journal kind=finding scope=plan id=p2-r25 created=2026-12-31T00:11:35+00:00 phase=2 state=open review_scope=in -->
### p2-r25 · finding [open] (reviewer: in scope) · _proofs records an unread-obligations retry for every chosen batch whatever its stage, so one already dispatched forces up to 10 planned passes that can start nothing (11 collects in 14 passes against 4 before) (phase 2)

<!-- fr:journal kind=review scope=plan id=p2-review created=2026-12-31T00:11:35+00:00 phase=2 -->
### p2-review · review · Independent whole review of phase 2: 45 in-scope findings over two issues of the review, all fixed and checked (phase 2)

First issue: ReviewerP2a and ReviewerP2b (p2a-r1 to r9, p2b-r1 to r11), one fix check by CheckerP2 (p2-r1 to r7); abandoned because a test repair in the fix belonged to no named finding. Second issue: ReviewerP2c reviewed the whole phase at 7e262bfbca, confirmed those 27 fixed and raised p2-r8 to r18. Fix checks: CheckerP2d (p2-r19 to r23), CheckerP2e (p2-r24, r25), CheckerP2f (none). The last round is beyond the limit; see the spec journal's review-limit-p2-answered-by-delegate for who allowed it.

<!-- fr:journal kind=finding scope=plan id=p2a-r1-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2a-r1 -->
### p2a-r1-resolved · finding [fixed] · resolves p2a-r1: A prerequisite in a repository with no clone raises typer.Exit out of the proof and stops the whole driver (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2a-r2-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2a-r2 -->
### p2a-r2-resolved · finding [fixed] · resolves p2a-r2: `batch dispatch` by hand launches past a held ops-post gate (waived or not) and past an unwaived partial prerequisite (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2a-r3-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2a-r3 -->
### p2a-r3-resolved · finding [fixed] · resolves p2a-r3: An unreadable workspace raises PermissionError out of `prove` and aborts every pass instead of holding one batch (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2a-r4-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2a-r4 -->
### p2a-r4-resolved · finding [fixed] · resolves p2a-r4: Following the printed recovery for a stale origin-only branch leads to the "already on origin" refusal, which stops the driver (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2a-r5-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2a-r5 -->
### p2a-r5-resolved · finding [fixed] · resolves p2a-r5: Every stale-start hold runs its own `git ls-remote` (up to 60 s), per batch, on each pass and each board render (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2a-r6-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2a-r6 -->
### p2a-r6-resolved · finding [fixed] · resolves p2a-r6: One live batch in an uncloned repository makes the idle restart skip every session (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2a-r7-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2a-r7 -->
### p2a-r7-resolved · finding [fixed] · resolves p2a-r7: A hand dispatch can never prove a cross-repository prerequisite, and its recovery names a next pass that does not exist (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2a-r8-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2a-r8 -->
### p2a-r8-resolved · finding [fixed] · resolves p2a-r8: After origin changes its default branch the hold uses the cached old name and prints advice that is wrong or never clears (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2a-r9-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2a-r9 -->
### p2a-r9-resolved · finding [fixed] · resolves p2a-r9: A waiver does not cover a landing already in the branch's record, so the batch launches into a worker refusal (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2b-r1-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2b-r1 -->
### p2b-r1-resolved · finding [fixed] · resolves p2b-r1: `batch adopt` and hand `batch dispatch` never ask the stage and gate rule: a prerequisite owing ops-post, or an unwaived partial one, is accepted and launched (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2b-r2-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2b-r2 -->
### p2b-r2-resolved · finding [fixed] · resolves p2b-r2: Forge and git text in a hold is printed uncleaned by `batch dispatch`, `batch adopt` and the driver: a token and control characters reach the terminal (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2b-r3-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2b-r3 -->
### p2b-r3-resolved · finding [fixed] · resolves p2b-r3: R14 and lost-proof wiring is untested: removing adopt's proof, the restart exclusion or the executor's hold catch leaves the tests I ran green (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2b-r4-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2b-r4 -->
### p2b-r4-resolved · finding [fixed] · resolves p2b-r4: The scenario never runs `batch drive`, the real stop after the launch (event not written) or the chain's second start; a loop test with a real proof is feasible and missing (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2b-r5-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2b-r5 -->
### p2b-r5-resolved · finding [fixed] · resolves p2b-r5: Pages and `queue list` read one merged PR once per dependent per render, and run a `git ls-remote` per stale start, on every driver pass too (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2b-r6-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2b-r6 -->
### p2b-r6-resolved · finding [fixed] · resolves p2b-r6: A waived left-scope prerequisite makes `board_proofs` skip the batch, so the pages say "not checked here" for a batch the driver would start (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2b-r7-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2b-r7 -->
### p2b-r7-resolved · finding [fixed] · resolves p2b-r7: `batch edit` keeps the waiver of a removed prerequisite, and it counts again when the prerequisite is added back or returns to the same stage (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2b-r8-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2b-r8 -->
### p2b-r8-resolved · finding [fixed] · resolves p2b-r8: The printed `fr triage batch waive` and `edit` recovery commands carry no scope arguments and exit 2 as printed (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2b-r9-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2b-r9 -->
### p2b-r9-resolved · finding [fixed] · resolves p2b-r9: Adopt with a prerequisite in another repository is always refused with "the next pass checks again", which is untrue for adopt, replace and hand dispatch (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2b-r10-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2b-r10 -->
### p2b-r10-resolved · finding [fixed] · resolves p2b-r10: The replay ends a waived dependent's waiting span at the prerequisite's end, not at the waiver (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2b-r11-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2b-r11 -->
### p2b-r11-resolved · finding [fixed] · resolves p2b-r11: The `--after` help still says obsolete meets it, and AGENTS.md:377 and herdr-control-sessions.md:550 still say writers stamp schema 20 (phase 2)

Fixed by 490a12bfc3..e62a32bf0a; confirmed by CheckerP2 and by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: On GitLab and Gitea the new typed-obligations read raises UnsupportedForgeOperation, which READ_ERRORS does not hold: read_board (the pages) and batch adopt crash where the board gave a proof before (phase 2)

Fixed by ea56c0e492..7e262bfbca; confirmed by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: batch adopt skips its record step when every prerequisite is waived, so a waived landing stays in the branch's record and isolation up, restart and replace still refuse (phase 2)

Fixed by ea56c0e492..7e262bfbca; confirmed by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: batch waive stamps the plain clock while a waiver older than the prerequisite's last event no longer counts: with clock skew it prints "waived" and the batch stays blocked (phase 2)

Fixed by ea56c0e492..7e262bfbca; confirmed by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: The gate reason (StartProof.gate) carries PR label text uncleaned, so batch dispatch, batch adopt and the driver's hold line can print control characters from a malformed gate label (phase 2)

Fixed by ea56c0e492..7e262bfbca; confirmed by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: The driver's pages read every merged prerequisite's PR comments again on each render, although the pass has just read the same typed obligations (phase 2)

Fixed by ea56c0e492..7e262bfbca; confirmed by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: The default-branch adopt test claims the record is written before the workspace is entered, but reversing the two steps leaves the tests green (phase 2)

Fixed by ea56c0e492..7e262bfbca; confirmed by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r7 -->
### p2-r7-resolved · finding [fixed] · resolves p2-r7: Phase 2's git init in the drive checkout fixture broke test_triage_default_checkout.py, whose clone into that directory failed at fd0054b66; already fixed at e62a32bf0 in tests/unit/test_triage_default_checkout.py (phase 2)

Fixed by e62a32bf0a; confirmed by ReviewerP2c's prior-findings.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r8 -->
### p2-r8-resolved · finding [fixed] · resolves p2-r8: The Batches card shows "queued" for a dependent whose proof the stage and ops-post gate holds (typed obligations owed or unread), naming no prerequisite or way out (phase 2)

Fixed by 3b9ba7bf03..14734ef675; confirmed by CheckerP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r9-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r9 -->
### p2-r9-resolved · finding [fixed] · resolves p2-r9: The printed `batch edit` way out is refused for a cancelled or abandoned dependent, which on GitLab and Gitea leaves it no way to be dispatched or adopted again (phase 2)

Fixed by 3b9ba7bf03..14734ef675; confirmed by CheckerP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r10-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r10 -->
### p2-r10-resolved · finding [fixed] · resolves p2-r10: A landing hold is not asked again on a quiet pass, so a failed read or a followed local recovery can wait 15 minutes or more although the text says the next pass checks again (phase 2)

Fixed by 3b9ba7bf03..14734ef675; confirmed by CheckerP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r11-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r11 -->
### p2-r11-resolved · finding [fixed] · resolves p2-r11: A forge answer that is not JSON raises ValueError past READ_ERRORS, ends the whole pass and stops unrelated batches, and makes read_board raise (phase 2)

Fixed by 3b9ba7bf03..14734ef675; confirmed by CheckerP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r12-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r12 -->
### p2-r12-resolved · finding [fixed] · resolves p2-r12: Removing a prerequisite with `batch edit` leaves its landing in the branch's record, so a stale branch is launched into a worker refusal (phase 2)

Fixed by 3b9ba7bf03..14734ef675; confirmed by CheckerP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r13-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r13 -->
### p2-r13-resolved · finding [fixed] · resolves p2-r13: Driver wiring is untested: mutants of the partial ops-post read, the cross-repository clones, the taken-branch hold, the page handovers, the unstarted count and queue list's proofs survive (phase 2)

Fixed by 3b9ba7bf03..14734ef675; confirmed by CheckerP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r14-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r14 -->
### p2-r14-resolved · finding [fixed] · resolves p2-r14: Hand dispatch of an already dispatched batch prints a stale-start hold with merge steps instead of saying it was already started (phase 2)

Fixed by 3b9ba7bf03..14734ef675; confirmed by CheckerP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r15-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r15 -->
### p2-r15-resolved · finding [fixed] · resolves p2-r15: The recovery commands on the pages carry no --dir or --workspace, so pasted elsewhere they read another state or none (phase 2)

Fixed by 3b9ba7bf03..14734ef675; confirmed by CheckerP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r16-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r16 -->
### p2-r16-resolved · finding [fixed] · resolves p2-r16: With origin/HEAD unset, read_board runs `git remote set-head` (contacting origin and writing the clone) and continuing runs ls-remote, against the plan and the docs (phase 2)

Fixed by 3b9ba7bf03..14734ef675; confirmed by CheckerP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r17-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r17 -->
### p2-r17-resolved · finding [fixed] · resolves p2-r17: A failed merged-PR read is not kept, so it is repeated once per dependent in each render and pass (phase 2)

Fixed by 3b9ba7bf03..14734ef675; confirmed by CheckerP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r18-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r18 -->
### p2-r18-resolved · finding [fixed] · resolves p2-r18: fr-triage.md:72 still shows `schema: 20` for a new file, and the model.py:2236 comment names the removed meets_dependency (phase 2)

Fixed by 3b9ba7bf03..14734ef675; confirmed by CheckerP2d.

<!-- fr:journal kind=finding scope=plan id=p2-r19-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r19 -->
### p2-r19-resolved · finding [fixed] · resolves p2-r19: The 10-pass retry limit restarts only when the queue's records change and is shared by every hold and the queue of a repo, so passes with forge or judgement changes use it up and a later landing waits for the next pass that reads the repo, against the printed text (phase 2)

Fixed by 47f7e569ef..da7d3b7652; confirmed by CheckerP2e.

<!-- fr:journal kind=finding scope=plan id=p2-r20-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r20 -->
### p2-r20-resolved · finding [fixed] · resolves p2-r20: A failed read of a merged prerequisite's typed obligations gives a gate wait, not a hold, so the next pass stays quiet and does not ask again although the text says they are read again each time (phase 2)

Fixed by 47f7e569ef..da7d3b7652; confirmed by CheckerP2e.

<!-- fr:journal kind=finding scope=plan id=p2-r21-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r21 -->
### p2-r21-resolved · finding [fixed] · resolves p2-r21: board_proofs reads the clone's default branch outside any guard, so a clone it cannot enter makes read_board raise PermissionError where it gave a hold before (phase 2)

Fixed by 47f7e569ef..da7d3b7652; confirmed by CheckerP2e.

<!-- fr:journal kind=finding scope=plan id=p2-r22-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r22 -->
### p2-r22-resolved · finding [fixed] · resolves p2-r22: The card of a gated dependent in Waiting says it waits for the queue and shows the prerequisite as satisfied, against its own hint (phase 2)

Fixed by 47f7e569ef..da7d3b7652; confirmed by CheckerP2e.

<!-- fr:journal kind=finding scope=plan id=p2-r23-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r23 -->
### p2-r23-resolved · finding [fixed] · resolves p2-r23: The page scope arguments' wiring (driver backlog, write_board, write_backlog, backlog command) and the recheck after a hold found at dispatch are untested: all five mutants survive 642 tests (phase 2)

Fixed by 47f7e569ef..da7d3b7652; confirmed by CheckerP2e.

<!-- fr:journal kind=finding scope=plan id=p2-r24-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r24 -->
### p2-r24-resolved · finding [fixed] · resolves p2-r24: The page snapshot's new dep_lifecycle makes pass_gate answer waiting for a dependent the page has no proof of (no readable clone or no origin/HEAD), so its Batches card says "queued" in Proposed with the prerequisite satisfied, where it said its landings were not checked here (phase 2)

Fixed by 91ea0f2118..9657748fea; confirmed by CheckerP2f.

<!-- fr:journal kind=finding scope=plan id=p2-r25-resolved created=2026-12-31T00:11:35+00:00 phase=2 state=fixed resolves=p2-r25 -->
### p2-r25-resolved · finding [fixed] · resolves p2-r25: _proofs records an unread-obligations retry for every chosen batch whatever its stage, so one already dispatched forces up to 10 planned passes that can start nothing (11 collects in 14 passes against 4 before) (phase 2)

Fixed by 91ea0f2118..9657748fea; confirmed by CheckerP2f.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-triage.md:291-293 still says an obsolete batch does not hold up a batch that waits on it; the code now blocks that dependent

Returned by LensDocs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · fr-wave-driver.md:70 says a batch dispatched before the rule is left alone, but its cloud re-home is held when a prerequisite is obsolete (prove asks for a PR that never existed)

Returned by LensDocs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · fr-wave-driver.md:152-192, the general wave/after text, now sits under "Waiving a prerequisite", so "You set them with batch create/edit" reads as waivers

Returned by LensDocs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · fr-wave-driver.md:131-133 says the Waiting card names owed post-merge ops; with a held gate:ops-post label the card only says "waits on pre"

Returned by LensDocs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · fr-wave-driver.md:493-520 "What wakes the driver" omits the 10-pass recheck of held dependents and contradicts line 116 on a judgements change

Returned by LensDocs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r6 · finding [open] (reviewer: in scope) · fr-triage.md:378-380 lists the fr triage batch verbs without the new waive

Returned by LensDocs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r7 · finding [open] (reviewer: in scope) · fr-wave-driver.md:119-120 says a failed merged-PR read is asked once per pass; each re-home builds its own view and asks again

Returned by LensDocs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r8 · finding [open] (reviewer: in scope) · fr-wave-driver.md:89-91 says a manual command's no-clone hold says "run the same command again"; it says to let the driver start the batch with --checkout, or waive or edit

Returned by LensDocs.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r9 · finding [open] (reviewer: in scope) · fr-triage.md:420-421 and the fr-triage skill say every landing must be in the worker's branch; one in another repository or a waived one is never checked there

Returned by LensDocs.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · A re-home proves only origin's default branch, never origin/<branch>: a batch whose branch lacks a landing is re-homed, its new worker is refused by `up --requires` and ends its turn, and the ledger blocks another re-home

Returned by LensErrors.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · A batch dispatched after an obsolete prerequisite (accepted by R15) is held from re-homing with "no PR of it in the facts" and a recheck that can never succeed, until someone waives it

Returned by LensErrors.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · A re-home held by unread typed obligations says the next pass reads them again, but `_rehome_entry` schedules a recheck only for a hold, not a gate, so none is recorded

Returned by LensErrors.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · A failed typed-obligations read drops its cause (a 403 shows only as "cannot be read"), the driver prints nothing about the waiting batch, and hand-run commands promise a "next pass"

Returned by LensErrors.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · `_continuing` treats a git failure on the working-directory clone as "not this repository" and lets the restart or fresh start through silently; `_proof_clone` reports the same failure as a missing `--checkout`

Returned by LensErrors.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · A malformed `fr-requires` value is answered with "run again once git can read it", which never helps, and `continuing` gives no recovery step for it or for a record with no branch or workspace

Returned by LensErrors.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · The re-home brief enters isolation, which holds the branch in a worktree, and then says to check out that branch, which git refuses with exit 128

Returned by LensErrors.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · A cloud batch dispatched before this ships, after an obsolete prerequisite, is never re-homed: prove asks for a merged PR that cannot exist (R15); no test covers it

Returned by LensTests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · A re-home is requested although the batch's branch on origin lacks the landing, so a working session is replaced by one told to stop; the test covers only the default branch

Returned by LensTests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · An owed typed ops-post obligation is untested for hand dispatch, adopt and the pages: obligations_of always answering "nothing owed" survives 775 tests

Returned by LensTests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · A waived partial prerequisite owing gate:ops-post is tested only in the pure rule: limiting merged_labels to merged launches the dependent and survives 775 tests

Returned by LensTests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · The adopt command tests mock adopt_proof and ignore its arguments: no longer checking the session's own worktree HEAD (at=None) survives 775 tests

Returned by LensTests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · The cross-repository dispatch test replaces dispatch_batch and rebuilds its reads, so wrong or dropped driver clones and scope in the real function survive

Returned by LensTests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · No test runs the driver's pass for a cloud dependent: treating every runner as local in _proofs survives 775 tests, against R3

Returned by LensTests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-tests-r8 · finding [open] (reviewer: in scope) · The re-home test covers one not-landed hold only: removing the retry, the gate, the typed obligations or the said-once report each survives, and a gate hold records no retry

Returned by LensTests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-tests-r9 · finding [open] (reviewer: in scope) · Three fail-closed record paths are untested: landings already recorded, the start read back after the record, and a clone that cannot be read

Returned by LensTests.

<!-- fr:journal kind=finding scope=plan id=l-tests-r10 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-tests-r10 · finding [open] (reviewer: in scope) · batch edit --after could drop the waivers of prerequisites that stay, and no test would fail

Returned by LensTests.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · A working directory in a git repository with no origin remote is now a git failure, not "no clone here": the proof's hold drops the `--checkout` recovery and only says to wait, and `_continuing` refuses the restart or fresh start

Returned by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-errors-r9 · finding [open] (reviewer: in scope) · `continuing` collapses whitespace inside the printed `git config --unset-all` command, so for a malformed record value with two spaces or a tab it exits 5 and removes nothing

Returned by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r10 · finding [open] (reviewer: in scope) · fr-wave-driver.md:709-712 says only a batch whose prerequisite is not finished goes unreported; one whose merged prerequisite owes `gate:ops-post` is also only counted as pending, with no line

Returned by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r11 · finding [open] (reviewer: in scope) · The fr-triage skill (line 102) and the printed hold text say a hold is checked after 10 passes by the next pass that reads the repository; the explainer and the code say the next pass that plans

Returned by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r12 · finding [open] (reviewer: in scope) · batch.py:459-473 separates `LANDED_STAGES` from its docstring, which now sits under `Obligations` and describes the wrong name

Returned by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r13 · finding [open] (reviewer: in scope) · fr-wave-driver.md:709-713 lists which batches with an unmet `after` go unreported but omits one whose merged prerequisite's PR labels could not be read; the driver only counts it as pending, with no line

Returned by LensChecker3.

<!-- fr:journal kind=finding scope=plan id=l-errors-r10 created=2026-12-31T05:15:12+00:00 state=open review_scope=in -->
### l-errors-r10 · finding [open] (reviewer: in scope) · requires.py:81-94 `_word` escapes U+0080-U+00FF non-printables as one raw byte (and others as `\u`, unknown to macOS bash 3.2), so the printed command for a value or clone path with a non-breaking space now fails and removes nothing; it worked before this fix

Returned by LensChecker4.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11 created=2026-12-31T05:15:12+00:00 state=open review_scope=out -->
### l-errors-r11 · finding [open] (reviewer: out of scope) · requires.py:172 `_read_all` splits a record value on its newline, so the printed `--unset-all` command names only the first line, exits 5 and removes nothing; the same before this fix

Returned by LensChecker4.

<!-- fr:journal kind=review scope=plan id=lens-review created=2026-12-31T05:15:12+00:00 -->
### lens-review · review · Lens review: docs-accuracy, errors and tests over the whole feature after the merge of v11.16.0

Reviewers LensDocs, LensErrors and LensTests at 450c63daed: 26 findings. Fix checks: LensChecker (all 26 fixed, five new), LensChecker3 (four fixed, one new), LensChecker4 (both fixed; l-errors-r10 and the out-of-scope l-errors-r11 new). The fourth round is beyond the limit; the spec journal entry review-limit-lens-answered-by-delegate says who allowed it. Nine findings were settled by taking the re-home prerequisite check out again: a re-homed batch passed the gate when it was dispatched (R15).

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-triage.md:291-293 still says an obsolete batch does not hold up a batch that waits on it; the code now blocks that dependent

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: fr-wave-driver.md:70 says a batch dispatched before the rule is left alone, but its cloud re-home is held when a prerequisite is obsolete (prove asks for a PR that never existed)

Settled by reverting the re-home check (87270bb45d), confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: fr-wave-driver.md:152-192, the general wave/after text, now sits under "Waiving a prerequisite", so "You set them with batch create/edit" reads as waivers

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: fr-wave-driver.md:131-133 says the Waiting card names owed post-merge ops; with a held gate:ops-post label the card only says "waits on pre"

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: fr-wave-driver.md:493-520 "What wakes the driver" omits the 10-pass recheck of held dependents and contradicts line 116 on a judgements change

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r6-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r6 -->
### l-docs-accuracy-r6-resolved · finding [fixed] · resolves l-docs-accuracy-r6: fr-triage.md:378-380 lists the fr triage batch verbs without the new waive

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r7-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r7 -->
### l-docs-accuracy-r7-resolved · finding [fixed] · resolves l-docs-accuracy-r7: fr-wave-driver.md:119-120 says a failed merged-PR read is asked once per pass; each re-home builds its own view and asks again

Settled by reverting the re-home check (87270bb45d), confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r8-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r8 -->
### l-docs-accuracy-r8-resolved · finding [fixed] · resolves l-docs-accuracy-r8: fr-wave-driver.md:89-91 says a manual command's no-clone hold says "run the same command again"; it says to let the driver start the batch with --checkout, or waive or edit

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r9-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r9 -->
### l-docs-accuracy-r9-resolved · finding [fixed] · resolves l-docs-accuracy-r9: fr-triage.md:420-421 and the fr-triage skill say every landing must be in the worker's branch; one in another repository or a waived one is never checked there

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: A re-home proves only origin's default branch, never origin/<branch>: a batch whose branch lacks a landing is re-homed, its new worker is refused by `up --requires` and ends its turn, and the ledger blocks another re-home

Settled by reverting the re-home check (87270bb45d), confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: A batch dispatched after an obsolete prerequisite (accepted by R15) is held from re-homing with "no PR of it in the facts" and a recheck that can never succeed, until someone waives it

Settled by reverting the re-home check (87270bb45d), confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: A re-home held by unread typed obligations says the next pass reads them again, but `_rehome_entry` schedules a recheck only for a hold, not a gate, so none is recorded

Settled by reverting the re-home check (87270bb45d), confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: A failed typed-obligations read drops its cause (a 403 shows only as "cannot be read"), the driver prints nothing about the waiting batch, and hand-run commands promise a "next pass"

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: `_continuing` treats a git failure on the working-directory clone as "not this repository" and lets the restart or fresh start through silently; `_proof_clone` reports the same failure as a missing `--checkout`

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: A malformed `fr-requires` value is answered with "run again once git can read it", which never helps, and `continuing` gives no recovery step for it or for a record with no branch or workspace

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: The re-home brief enters isolation, which holds the branch in a worktree, and then says to check out that branch, which git refuses with exit 128

Settled by reverting the re-home check (87270bb45d), confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: A cloud batch dispatched before this ships, after an obsolete prerequisite, is never re-homed: prove asks for a merged PR that cannot exist (R15); no test covers it

Settled by reverting the re-home check (87270bb45d), confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: A re-home is requested although the batch's branch on origin lacks the landing, so a working session is replaced by one told to stop; the test covers only the default branch

Settled by reverting the re-home check (87270bb45d), confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: An owed typed ops-post obligation is untested for hand dispatch, adopt and the pages: obligations_of always answering "nothing owed" survives 775 tests

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: A waived partial prerequisite owing gate:ops-post is tested only in the pure rule: limiting merged_labels to merged launches the dependent and survives 775 tests

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: The adopt command tests mock adopt_proof and ignore its arguments: no longer checking the session's own worktree HEAD (at=None) survives 775 tests

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: The cross-repository dispatch test replaces dispatch_batch and rebuilds its reads, so wrong or dropped driver clones and scope in the real function survive

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: No test runs the driver's pass for a cloud dependent: treating every runner as local in _proofs survives 775 tests, against R3

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-tests-r8 -->
### l-tests-r8-resolved · finding [fixed] · resolves l-tests-r8: The re-home test covers one not-landed hold only: removing the retry, the gate, the typed obligations or the said-once report each survives, and a gate hold records no retry

Settled by reverting the re-home check (87270bb45d), confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-tests-r9 -->
### l-tests-r9-resolved · finding [fixed] · resolves l-tests-r9: Three fail-closed record paths are untested: landings already recorded, the start read back after the record, and a clone that cannot be read

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-tests-r10-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-tests-r10 -->
### l-tests-r10-resolved · finding [fixed] · resolves l-tests-r10: batch edit --after could drop the waivers of prerequisites that stay, and no test would fail

Fixed by bea0a98d62, confirmed by LensChecker.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: A working directory in a git repository with no origin remote is now a git failure, not "no clone here": the proof's hold drops the `--checkout` recovery and only says to wait, and `_continuing` refuses the restart or fresh start

Fixed by 8c2fc39d92, confirmed by LensChecker3.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-errors-r9 -->
### l-errors-r9-resolved · finding [fixed] · resolves l-errors-r9: `continuing` collapses whitespace inside the printed `git config --unset-all` command, so for a malformed record value with two spaces or a tab it exits 5 and removes nothing

Fixed by 9a8c7f621e, confirmed by LensChecker4.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r10-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r10 -->
### l-docs-accuracy-r10-resolved · finding [fixed] · resolves l-docs-accuracy-r10: fr-wave-driver.md:709-712 says only a batch whose prerequisite is not finished goes unreported; one whose merged prerequisite owes `gate:ops-post` is also only counted as pending, with no line

Fixed by 8c2fc39d92, confirmed by LensChecker3.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r11-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r11 -->
### l-docs-accuracy-r11-resolved · finding [fixed] · resolves l-docs-accuracy-r11: The fr-triage skill (line 102) and the printed hold text say a hold is checked after 10 passes by the next pass that reads the repository; the explainer and the code say the next pass that plans

Fixed by 8c2fc39d92, confirmed by LensChecker3.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r12-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r12 -->
### l-docs-accuracy-r12-resolved · finding [fixed] · resolves l-docs-accuracy-r12: batch.py:459-473 separates `LANDED_STAGES` from its docstring, which now sits under `Obligations` and describes the wrong name

Fixed by 8c2fc39d92, confirmed by LensChecker3.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r13-resolved created=2026-12-31T05:15:12+00:00 state=fixed resolves=l-docs-accuracy-r13 -->
### l-docs-accuracy-r13-resolved · finding [fixed] · resolves l-docs-accuracy-r13: fr-wave-driver.md:709-713 lists which batches with an unmet `after` go unreported but omits one whose merged prerequisite's PR labels could not be read; the driver only counts it as pending, with no line

Fixed by 9c858b2d05, confirmed by LensChecker4.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11-resolved created=2026-12-31T05:15:12+00:00 state=open resolves=l-errors-r11 out_of_scope=true -->
### l-errors-r11-resolved · finding [out-of-scope] · resolves l-errors-r11: requires.py:172 `_read_all` splits a record value on its newline, so the printed `--unset-all` command names only the first line, exits 5 and removes nothing; the same before this fix

A record value with a newline, which only a hand edit makes, was split the same way before the checked fix; the command then removes nothing. Follow-up: read the values with git config -z.

<!-- fr:journal kind=decision scope=plan id=review-rounds-feat-batch-prerequisite-ancestry-3883372441c5 created=2026-12-31T05:15:15+00:00 decided_by=operator -->
### review-rounds-feat-batch-prerequisite-ancestry-3883372441c5 · decision · the operator marks 1 open finding(s) as follow-ups

Open after 4 rounds of review, known open defects, for close-out to file where fr files issues:

- l-errors-r10

<!-- fr:journal kind=finding scope=plan id=l-errors-r10-resolved created=2026-12-31T05:15:15+00:00 state=open resolves=l-errors-r10 out_of_scope=true answered_by=operator -->
### l-errors-r10-resolved · finding [out-of-scope] · resolves l-errors-r10: requires.py:81-94 `_word` escapes U+0080-U+00FF non-printables as one raw byte (and others as `\u`, unknown to macOS bash 3.2), so the printed command for a value or clone path with a non-breaking space now fails and removes nothing; it worked before this fix

A known open defect: the operator's answer to review-rounds-feat-batch-prerequisite-ancestry-3883372441c5.

<!-- fr:journal kind=finding scope=plan id=l-errors-r11-resolved-2 created=2026-12-31T07:33:26+00:00 state=open resolves=l-errors-r11 tracked_by=https://github.com/derio-net/super-fr/issues/2374 -->
### l-errors-r11-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2374] · resolves l-errors-r11: requires.py:172 `_read_all` splits a record value on its newline, so the printed `--unset-all` command names only the first line, exits 5 and removes nothing; the same before this fix

Filed at deliver as https://github.com/derio-net/super-fr/issues/2374.
