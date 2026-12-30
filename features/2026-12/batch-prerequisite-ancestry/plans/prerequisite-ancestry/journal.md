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
