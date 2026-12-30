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
