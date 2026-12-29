<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-epic-write-isolation

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-28T17:58:01+00:00 input=true -->
### operator-brief · discovery · Batch epic-write-isolation: record epic decisions without publishing other sessions' work (#2285)

Batch `epic-write-isolation` of derio-net/super-fr: 1 issue, delivered as ONE pull request.
Batch title: Record epic decisions without publishing other sessions' work.

super-fr#2285: Epic writes stall behind unrelated sessions' unpublished commits on the shared fr branch.

Impact: During wayfinding on quiet placement, a wave running on the same host repeatedly prevented us from recording operator decisions. There was no competing edit to the epic. As one batch published its work, another could leave a new local commit, so waiting for a quiet moment is unreliable. A delayed answer risks losing its verifiable session context.

Reproduction: 1. In a disposable quiet repo with an existing epic, let session A record an unrelated feature step locally on the shared `fr` branch, before publication. 2. In a different isolated workspace on the same host, let session B append a discovery with `fr journal add --scope epic ...` or save an edit to a different epic with `fr epic save <slug>`. 3. The command refuses before writing: "the epic root is shared, so fr writes it only on the remote's tip". The proposed remedies require publishing or dropping someone else's work.

Expected: An unrelated, unpublished feature commit must not block an independent epic write, require the operator to push it, or cause the epic command to publish, lose or overwrite another session's pending work. The original session must still be able to publish normally afterward. Keep the epic writer's atomicity and validation guarantees: check against the published tip, protect against stale same-epic saves, handle remote races without duplicate journal entries, and leave no pending epic change on refusal. Preserve unrelated working tree and index contents and normal placement push checks. Cover concurrent local writers, remote movement, and rejected pushes in disposable repos. Review the shared writer's stealth behaviour too; the observed case is quiet.

Batch note: Urgent operator priority: multiple epics are blocked, including fr Operations. Never publish, discard, rewrite or disturb unrelated pending work, including index and working files. Preserve validation, atomicity and ordinary publication afterward. Exercise local concurrency, stale edits, remote races and rejected pushes in disposable repos, and check stealth. Do not manipulate live pending work to unblock it. Leave PR draft; do not approve or merge.

<!-- fr:journal kind=decision scope=spec id=d-same-epic created=2026-12-28T17:58:01+00:00 decided_by=operator -->
### d-same-epic · decision · Unpublished work refuses an epic write only when it is the same epic

Question 1 (same_epic): what an epic write does when someone's unpublished work touches an epic too. Answer: refuse only when it is the same epic, naming the commit or file; pending work on other epics or features never blocks.

<!-- fr:journal kind=decision scope=spec id=d-reads created=2026-12-28T17:58:01+00:00 decided_by=operator -->
### d-reads · decision · Epic reads show the published epics while the shared worktree is behind

Question 2 (reads): what check, status, publish and journal render show while others' commits are unpublished. Answer: the published tip, so a decision just recorded is visible at once; pending features still read locally.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-28T17:58:01+00:00 decided_by=operator -->
### d-verification · decision · Verified by a candidate walk; no post-merge gate

Question 3 (verify): candidate, a walk of the installed branch over a quiet and a stealth scenario in disposable repos; no post-merge gate.

<!-- fr:journal kind=discovery scope=spec id=boundary-guard created=2026-12-28T17:58:01+00:00 -->
### boundary-guard · discovery · A second guard blocks too: a run's unpublished step boundary

`quiet.fr_worktree_lock` refuses every writer while the tip is a pending boundary (`fr.git_policy.boundaries.protect`). An epic write that appends nothing to the local branch does not need it, so it takes the lock alone.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-28T18:27:41+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · Under stealth, merged.pushed_ref still asks the detached private checkout for its branch

check: codebase
target: spec
evidence: spec "Where build reads" (only `own.pushed_name` takes the tracking ref from the moved space); packages/fr/src/fr/placement/merged.py:679-697; packages/fr/src/fr/artifacts/clean_layout.py:1559-1561
scope: the spec creates the detached checkout, so whatever cannot read it is caused by this change. I did not trace every path from close_plan or check_epic into frozen commits, so the reach is unconfirmed.
`fr.placement.merged.pushed_ref` has its own copy of "the pushed ref of this checkout". Under stealth it asks for `@{upstream}`, then `symbolic-ref HEAD`. In the detached private checkout both are empty, so it returns None. `CleanLayout._commit` falls back to it whenever `pushed` is None, which is true of a layout over the moved root. It then raises `ViewUnreachable("git names no pushed ref …")`. The callers are `frozen_commits`, `records_alone`, `versions`, `recorded` and `files_at_each` (merged.py:775 and :826). So inside a stealth write, any builder read of a merged feature's history fails or comes back "none of its fragments count as merged". The fix is to name `merged.pushed_ref` (and `pushed_refs`) beside `own.pushed_name`, so both answer the moved space's tracking ref, or to fold the two into one helper. The Design shape should list merged.py.

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-28T18:27:41+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · R10 is broken before the block: writer space_for(create=True) syncs the stealth clone

check: consistency
target: spec
evidence: R10; Design "The write" step 1 (only `home` skips the sync); packages/fr/src/fr/placement/stealth.py:458-464 (`stealth_space(create=True)` runs `sync`, which runs `rebase --autostash` at :316); packages/fr/src/fr/commands/epic_cmd.py:407 (`_close_off_repo` calls `layout_for(root)` before `close --yes` writes); packages/fr/src/fr/commands/journal_cmd.py:368 (`journal_write_path` runs before the write)
scope: R10 is a new requirement of this spec, and the design meets it only for `home`.
R10 says an epic write or read under stealth "does not replay, rebase or push the clone's unpublished commits". But any writer-layout lookup outside the moved block reaches `paths.space_for`, then `stealth_space(create=True)`. The first time in a process, that calls `sync`, which rebases those commits with `--autostash`. `fr epic close` (preview and `--yes`) does this in `_close_off_repo` before the write. `fr journal add --scope epic` also does it at line 368 unless that lookup moves too. After every epic write the clone is diverged, so the next epic command would always rebase. The spec should either list every pre-block writer lookup on the epic verbs' paths and move it into the block or the reader layout, or give `space_for` an epic-command mode with no sync. The Design shape should then list epic_cmd's `_close_off_repo`.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-28T18:27:41+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · R4 is extended to stealth by R10, but stealth's publication path is not designed

check: consistency
target: spec
evidence: R4; R10 ("R1 to R9 hold for the tracking clone"); Design changes only `fr.git_policy.push.replay` (quiet); packages/fr/src/fr/placement/stealth.py:312-347 (`_replay` runs `rebase --autostash`, `sync`), :1311-1327 (`push_pending`)
scope: the spec makes a diverged tracking clone a normal state and claims R4 for it.
Under stealth, the owner's commits reach the remote through `sync`, a `git rebase --autostash` that rewrites them, and then `push_pending`. With an uncommitted change to a file the new tip changes, autostash reapplies it with conflicts and the rebase exits 0. It does not "refuse and name the file". `push_pending` on a diverged clone, with no sync before it, is a non-fast-forward push. Only quiet's `replay` and `vouch.move` are adjusted, and only those meet R4's wording. The spec should either say how stealth meets R4 (for example, a refusal naming the overlapping uncommitted files before `sync` rebases) or limit R4's uncommitted-change clause to quiet. The candidate stealth walk should cover whichever it chooses.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-28T18:27:41+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · The second epic root is skipped by the migration walk, and migrate_cmd's use of epic_read_root breaks

check: codebase
target: spec
evidence: spec "What a read shows" (`paths.epic_read_root` is the reader layout's `epic_root`; CleanLayout answers epic kinds from the second root in `epic_root`/`path`/`held`/`emitted`/`links`); packages/fr/src/fr/artifacts/registry.py:1163-1195 (`_on_the_placement` globs `layout.root` with `globs_of`, never `held`); packages/fr/src/fr/artifacts/clean_layout.py:153-154 (`epics/*/…` globs); packages/fr/src/fr/commands/migrate_cmd.py:239-252, :315-321, :359-371
scope: the second root and the new meaning of `epic_read_root` are introduced by this spec.
`fr migrate artifacts` without `--yes` previews the epic root with `run_migrations(dry_run=True, owned=owned_below(_epic_root()))`. `_epic_root` is `epic_read_root`, which becomes the temporary second root whenever the shared worktree is behind. But `iter_paths_of` → `_on_the_placement` globs `epics/*/…` under `layout.root`, the shared worktree. So no path is under `owned`, and the preview reports nothing to migrate in the epic root. The main run's `report.elsewhere` check (`is_relative_to(shared)`, :242-252) misses the shared worktree's epic files the same way. It reports them as "another feature's" and sets `elsewhere`. The spec should say what the migration preview reads (the moved block, like `--yes`, or the second root through `_on_the_placement`). It should also say whether `_epic_root` and the classification keep naming the shared worktree's `epics/`. registry.py and migrate_cmd's preview belong in the Design shape.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-28T18:27:41+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · worktree_held (bare _exclusive) cannot be re-entered: a nested quiet_writer blocks on its own lock

check: codebase
target: spec
evidence: Design "The write" step 3 and step 5 (R7 move forward); packages/fr/src/fr/placement/quiet.py:1363-1388 (`_exclusive` re-enters only under `_RUN_LOCK`), :1391-1415 (`fr_worktree_lock` sets `_WRITER`), :1418-1428 (`quiet_writer` borrows only `_WRITER`), :1106-1124 (`fast_forward` → `quiet_writer`)
scope: unsure whether the build will nest a writer; tagged in because the spec picks the lock primitive. The hazard is new: today the write holds `fr_worktree_lock`, which sets `_WRITER`.
Today commit_epic holds `fr_worktree_lock`, so `_WRITER` is set and any `quiet_writer` underneath, `fast_forward` included, borrows the lock. The bare `_exclusive` sets neither `_WRITER` nor `_RUN_LOCK`. Inside it, `quiet_writer` → `fr_worktree_lock` → `_exclusive` opens the lock file again. The flock then conflicts with this process's own lock, waits `LOCK_WAIT_SECONDS` (10 s) and raises "another fr command holds". If R7's move forward is built on `fast_forward`, as its wording suggests, that refusal comes after the push landed, against R7's "still counts as landed". The spec should say that `worktree_held` marks the holder so nested writers borrow it (minus the boundary guard), or that the R7 move uses git directly under the held lock and never calls `quiet_writer`.

<!-- fr:journal kind=finding scope=spec id=s14 created=2026-12-28T18:27:41+00:00 state=open review_scope=in -->
### s14 · finding [open] (reviewer: in scope) · R11 swaps the private path for the shared one, so a message can name a file the shared worktree lacks

check: consistency
target: spec
evidence: R7 (the shared worktree stays where it is when it holds unpublished commits); Design "Messages (R11)" ("A path a builder returns … given the same way"); packages/fr/src/fr/commands/epic_cmd.py:85-86 (`fr epic: wrote <epic> and <journal>`)
scope: the swap is this spec's design, and R1's typical case leaves the shared worktree behind.
When the write lands beside unpublished commits, R7 leaves the shared worktree behind. `fr epic create` then prints "wrote <shared>/epics/<slug>/epic.md", a file that is not there. The same goes for the migration report and any returned path. Builder-returned paths and the migration report should be given by their name on the branch (`name_of`, as publish already does). The private-to-shared swap should be kept for exception text only.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-28T18:27:41+00:00 -->
### spec-review · review · independent spec review: 6 findings

verified:
- packages/fr/src/fr/epic/root.py:62 — home (space_for → quiet Home / stealth tracking_root + check_privacy)
- packages/fr/src/fr/epic/root.py:127 — _to_tip refuses commits the remote does not hold (the quoted refusal)
- packages/fr/src/fr/epic/root.py:166 — _put_back; :246 to_tip; :258 commit_epic(repo_root, build, message, *, retry)
- packages/fr/src/fr/epic/root.py:334 — closed (view_for + reader layout held("epic-closed"))
- packages/fr/src/fr/epic/root.py (pending_change; save compares _blob(base) with _blob(h.worktree "HEAD"))
- packages/fr/src/fr/epic/close.py:48-51 — close_plan uses pending_change
- packages/fr/src/fr/epic/publish.py:182, :262-286 (can_save: ancestor + epic root status checks), :291-305 (save build writes self.path)
- packages/fr/src/fr/artifacts/paths.py:650 space_for, :748 one_reader_layout, :770 read_space, :792 live_space, :847 epic_read_root
- packages/fr/src/fr/artifacts/layout.py:905-929 — layout_for reader → reader_layout, writer → space_for/writer_layout
- packages/fr/src/fr/placement/own.py:42 pushed_name (stealth uses head_branch), :170 writer_layout
- packages/fr/src/fr/placement/unconverted.py:442 _is_clean, :456 reader_layout, :468 _reader_layout (CI heads, live_space, held answers)
- packages/fr/src/fr/artifacts/clean_layout.py:178 unlinked, :849 epic_root, :1016 path, :1096 emitted, :1150 name_of, :1168 id_of, :1197 held, :1286 links
- packages/fr/src/fr/placement/quiet.py:1363 _exclusive, :1391 fr_worktree_lock (boundary protect), :1431 fr_worktree_problem
- packages/fr/src/fr/git_policy/push.py:439-468 — replay calls fr_worktree_problem(dirty=True), then vouch.rebuild/move
- packages/fr/src/fr/git_policy/push.py:744-768 — _atomic_push sees a branch that moved ("beside") and replays
- packages/fr/src/fr/git_policy/vouch.py:381-406 — move refuses uncommitted files the move would overwrite, by name (_dirty)
- packages/fr/src/fr/git_policy/boundaries.py:71 verify_replay, :127 protect
- packages/fr/src/fr/placement/stealth.py:322 sync, :437 stealth_space (sync on create), :507 tracking_root
- packages/fr/src/fr/archive_preview.py:213 SCRATCH_GIT_CONFIG (hooksPath off), :280 prune_stale, :333 scratch_checkout
- packages/fr/src/fr/triage/gitseam.py:493-505 — push_ref_cas pushes with --no-verify
- packages/fr/src/fr/record/apply.py:2308-2346 — _apply_epic clears ctx.journal_file, so _journal_writes finds the path inside build
- packages/fr/src/fr/commands/journal_cmd.py:368, :411, :673 — epic journal path computed before the write today
- packages/fr/src/fr/commands/migrate_cmd.py:324-388 — _migrate_epic_root: to_tip, link scan, commit_epic(retry=False)
- packages/fr/src/fr/commands/epic_cmd.py:343-346 — close preview calls to_tip
- packages/fr/src/fr/placement/view.py:611-618 — placement_view reads by ref, not by space_for (closed() is safe in the block)
- docs/epics.md:9-12 — covers packages/fr/src/fr/epic/** and commands/epic_cmd.py (R12 via fr docs check)

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-28T18:27:41+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · the guarantees are concurrency and remote-race properties that only real-git fixtures can show

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-28T18:27:41+00:00 lens=errors step=spec-review -->
### lens-errors-1 · lens · every refusal and interrupt path must leave the shared worktree and the remote untouched

<!-- fr:journal kind=discovery scope=spec id=first-spec-review created=2026-12-28T18:27:41+00:00 -->
### first-spec-review · discovery · A first spec review raised s1-s8, all in scope and all corrected before the counted review

Its ticket could not be resolved because the change fragment was committed to the product meanwhile, so the review was issued again on the corrected spec. s1: save's stale check asked the shared HEAD. s2: the journal path was found before the write. s3: readers do not go through space_for. s4: stealth's root and pushed ref. s5: the second epic root's names and link guard. s6: pending_change became vacuous. s7: replay refused any uncommitted file. s8: no mechanism for refusals that name the private path.

<!-- fr:journal kind=decision scope=spec id=d-own-lock created=2026-12-28T18:27:41+00:00 -->
### d-own-lock · decision · Epic writes take a lock of their own, not the shared worktree's

Seen while this review was being recorded: another session's resolve held the shared worktree's lock for more than a minute, and every other fr command gave up after ten seconds. An epic write that builds in a private checkout needs that lock only to move the shared worktree forward, so it tries it once there and otherwise uses the epic writers' own. This settles s13: nothing nests the shared lock.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-28T18:27:41+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: Under stealth, merged.pushed_ref still asks the detached private checkout for its branch

Design: merged.pushed_ref takes the tracking ref from the moved space too; merged.py is in the Design shape.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-28T18:27:41+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: R10 is broken before the block: writer space_for(create=True) syncs the stealth clone

Design names the two writer lookups before the block and moves both to the reader's layout; R10 names the commands it covers.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-28T18:27:41+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: R4 is extended to stealth by R10, but stealth's publication path is not designed

R4's clause on uncommitted changes is limited to quiet; the Design says stealth publishes as today and is not touched.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-28T18:27:41+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: The second epic root is skipped by the migration walk, and migrate_cmd's use of epic_read_root breaks

Design: epic_read_root and the migration walk stay on the shared worktree; at_tip has no second root.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-28T18:27:41+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: worktree_held (bare _exclusive) cannot be re-entered: a nested quiet_writer blocks on its own lock

Design: the shared lock is not held during the write; it is tried once for the move forward, which runs git itself, so nothing nests it (d-own-lock).

<!-- fr:journal kind=finding scope=spec id=s14-resolved created=2026-12-28T18:27:41+00:00 state=fixed resolves=s14 -->
### s14-resolved · finding [fixed] · resolves s14: R11 swaps the private path for the shared one, so a message can name a file the shared worktree lacks

R11 and Design: paths are given as names on the branch, never as shared-worktree paths.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-28T18:28:28+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  epic-read-published: none
  epic-write-beside-pending: none
  epic-write-races: none
row_kinds:
  epic-read-published: candidate
  epic-write-beside-pending: candidate
  epic-write-races: none
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=tier-2026-12-batch-epic-write-isolation--epic-write-isolation-p1 created=2026-12-28T18:30:49+00:00 -->
### tier-2026-12-batch-epic-write-isolation--epic-write-isolation-p1 · decision · hard: it replaces the one writer of a directory every session of a host shares, and changes the push replay

Concurrency, git worktree state of other sessions and the reader layout are all touched; a wrong step can lose somebody else's unpublished work.

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-29T00:29:26+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: n/a

Step: Nothing to walk: every behaviour shows on disposable repositories before the merge.

Reason: the step declares nothing to walk (recorded at deliver, R10)
