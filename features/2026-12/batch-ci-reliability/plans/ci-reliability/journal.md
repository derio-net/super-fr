<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-ci-reliability--ci-reliability

<!-- fr:journal kind=discovery scope=plan id=p1-test-durations-source created=2026-12-31T08:42:16+00:00 phase=1 -->
### p1-test-durations-source · discovery · The committed .test_durations was refreshed from queue run 52889289214 (phase 1)

For the pull request body (R5): `.test_durations` was rebuilt with
`scripts/split_check.py merge` from the ten `durations-shard-*` artifacts of green queue
run 52889289214 (`fr-queue/s-f7ea4061/slot-1`, commit 622cdfeb03, attempt 1), after
`split_check.py check` passed against its `collected` artifact: 37340 tests, about
23,181 worker-seconds. The file it replaced held 31177 tests (last committed Dec 24).
The unit and scenario fixtures (`tests/fixtures/shard_timings/`) are cut from the same run.

<!-- fr:journal kind=decision scope=plan id=p1-accept-writes-in-place created=2026-12-31T08:42:16+00:00 phase=1 -->
### p1-accept-writes-in-place · decision · accept writes the stored file in place, so every cache step uses one path (phase 1)

A cache entry is found only under the paths it was saved with. `plan`, split-check and
store-timings therefore restore and save `timings/suite-timings.json`, and `accept` is
called with `-o` equal to `--stored`: on a refusal nothing is written and no key is
printed, so the save step (`if: steps.accept.outputs.key != ''`) does not run. The unit
tests use a separate `-o` to show that a refusal writes no file.
`test_the_stored_file_is_one_path_wherever_it_is_cached` pins the one path.

<!-- fr:journal kind=decision scope=plan id=p1-store-steps-time-limits created=2026-12-31T08:42:16+00:00 phase=1 -->
### p1-store-steps-time-limits · decision · store-timings' steps carry their own 3-minute limits under a 20-minute job limit (phase 1)

`continue-on-error` covers a step's failure, and a step's own `timeout-minutes` is a
failure; the job's limit would cancel the job, and a cancelled job fails ci-ok, turning a
landing red (R3). Each step has `timeout-minutes: 3`, and the job's 20 exceeds their sum.
Split-check's seal and upload are `continue-on-error` too, so a failed seal never fails a
queue run; only the shards' check fails that job (spec §A).

<!-- fr:journal kind=discovery scope=plan id=p1-light-lane-skips-store-timings created=2026-12-31T08:42:16+00:00 phase=1 -->
### p1-light-lane-skips-store-timings · discovery · ci_lane.verdict needed store-timings in LIGHT_SKIPPABLE (phase 1)

The light lane allows only the jobs in `LIGHT_SKIPPABLE` to be skipped, so a light run
would have failed ci-ok once ci-ok needed `store-timings`. `test_ci_lane.py` now builds
its needs with `store-timings` (success in the landed lane, skipped elsewhere), and
failed or cancelled still fails every lane.

<!-- fr:journal kind=discovery scope=plan id=p1-ruff-except-syntax created=2026-12-31T08:42:16+00:00 phase=1 -->
### p1-ruff-except-syntax · discovery · ruff format rewrites `except (A, B):` to Python 3.14 syntax the runner's python3 cannot parse (phase 1)

With the repo's 3.14 target, `ruff format` turns `except (TypeError, ValueError):` into
`except TypeError, ValueError:`, which no Python before 3.14 parses. `shard_timings.py`
runs on the runner's own python3, so it uses one `except` per type, as `ci_lane.py`
does; `test_the_script_parses_on_the_runners_older_python` in `test_shard_timings.py`
parses it and `split_check.py` at 3.10.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-31T08:42:16+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

seal is split_check.merge plus an envelope of six fields; the module's one refactor (a shared validator) is T2.S3's

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-12-31T08:42:16+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

the change is declarative YAML plus one entry in ci_lane.LIGHT_SKIPPABLE; the rewritten pins share one helper (_assert_stores) for split-check's and store-timings' store steps, so nothing was left to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-31T08:42:16+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the scenario plays each action once (cache_restore/cache_save, upload/download, shard, split_check, store_timings, plan) and every case reuses them; the step reader is one helper, _ci_step.py

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-31T09:09:34+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · split-check's seal, publish, restore, accept and save steps have no step time limit (phase 1)

A stall hits the 5-minute job limit, the job is cancelled and ci-ok goes red after the shard check passed (ci.yml split-check).

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-31T09:09:34+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · A job-level failure or cancellation of store-timings still fails ci-ok (phase 1)

R3 says failing to store timings never turns a landing red.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-31T09:09:34+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · accept runs after a failed cache restore and treats it as nothing stored (phase 1)

Older timings could replace newer ones; the pinned action also swallows its errors.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-31T09:09:34+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · The validator crashes on a huge integer and on deeply nested JSON (phase 1)

plan would fail where R4 requires the fallback.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-31T09:09:34+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · The scenario claims to play each step's if, but does not read them (phase 1)

A changed condition would pass the scenario.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-31T09:09:34+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · No test pins continue-on-error on split-check's seal and publish steps (phase 1)

A failed upload could turn a green queue candidate red with every test passing.

<!-- fr:journal kind=decision scope=plan id=p1-one-storing-job created=2026-12-31T09:09:34+00:00 phase=1 -->
### p1-one-storing-job · decision · store-timings stores on a full main push too, instead of split-check (phase 1)

Spec A says split-check stores a full main run's own timings. A step time limit is a whole number of minutes, so five steps would use up split-check's 5-minute job limit, which R8 keeps. One job now stores in both cases, reading the run it trusts or its own. R1 to R4 are unchanged.

<!-- fr:journal kind=review scope=plan id=phase-1-review created=2026-12-31T09:09:34+00:00 phase=1 -->
### phase-1-review · review · Independent review of phase 1: six findings, all fixed (phase 1)

Reviewer Phase1Review raised p1-r1 to p1-r6. Fix check round 1 closed four and kept p1-r3 and p1-r4 open; round 2 closed both and raised nothing new. The suggested lens is covered by the errors lens.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-31T09:09:34+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: split-check's seal, publish, restore, accept and save steps have no step time limit (phase 1)

split-check only seals and publishes, one minute each; storing is store-timings' alone. e0174992d4.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-31T09:09:34+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: A job-level failure or cancellation of store-timings still fails ci-ok (phase 1)

verdict passes a bad store-timings in the landed and full lanes and names it. e0174992d4.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-31T09:09:34+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: accept runs after a failed cache restore and treats it as nothing stored (phase 1)

accept needs a matched key whose file is there, or a successful listing of main's caches that shows none. cf37b39a04.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-31T09:09:34+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: The validator crashes on a huge integer and on deeply nested JSON (phase 1)

Both are refused with a reason; an unchecked value is never formatted. cf37b39a04.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-31T09:09:34+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: The scenario claims to play each step's if, but does not read them (phase 1)

It reads and compares every condition before acting. e0174992d4.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-31T09:09:34+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: No test pins continue-on-error on split-check's seal and publish steps (phase 1)

Pinned with the time limits. e0174992d4.

<!-- fr:journal kind=discovery scope=plan id=p2-baseline created=2026-12-31T11:36:57+00:00 phase=2 -->
### p2-baseline · discovery · Baseline of the four scenarios on this host, per step and per fr command (R6) (phase 2)

macOS host, load averages 11 to 36 throughout (other sessions). Every pair below ran
before (CIREL/prefix-b, an install of the tree before this phase) and after (prefix-a3, an
install of 46c926d4c8) at the same time, so both carry the same load. The session's
harness variables were unset and a 3.14 python3 put first on PATH (CIREL/run2.sh).
Note: CIREL/prefix, named in the brief as the code before this phase, is an editable
install of this worktree, so it tracked every edit; it was not used for figures.

real-copy, before (928 s): newest old-layout commit 159 s (one ls-tree and two greps for
each of 5463 commits); bare copy and refs 20 s; released fr install 2 s; clones 4 s;
released `says` 160 s; `placement convert --yes` 326 s; byte check 4 s; candidate `says`
226 s; epic check, spec show, validate 25 s. An earlier run (08:29) took 1110 s with the
same shape.

quiet, before (370 s): 78 fr calls, 360 s of them; run resolve 190 s over 19 calls,
push 17 s/6, run advance 17 s/5, verification set 16 s/3, acceptance set-status 15 s/4.
cutover, before (458 s): 64 fr calls, 439 s; run resolve 197 s/8, push 26 s/6,
placement move 16 s/2, isolation up 14 s/5. stealth, before (764 s, load 19 to 36): 85
fr calls, 737 s; run resolve 310 s/18, push 59 s/11, run advance 57 s/6.

What each script checks (its fail, require_exit, expect_grep, refuse_grep, same, says and
fr commands, from the script and the helpers it sources) is listed in
CIREL/checks-before.txt: real-copy 83 lines, quiet 225, stealth 225, cutover 337.

<!-- fr:journal kind=discovery scope=plan id=p2-profiles created=2026-12-31T11:36:57+00:00 phase=2 -->
### p2-profiles · discovery · Where the conversion and the walk commands spend, above 5% (R6) (phase 2)

`fr placement convert --yes` on a copy of the old branch, cProfile (583 s profiled, 306 s
plain): pure-Python YAML composing 263 s (45%), from registry._yaml_read_key 72 s (the
stamps of text_version and migrate_text), run_model.parse_run_state 37 s, the cursor
guards check_source/refuse_unreadable_v12_cursor about 30 s each, old_layout._emitted_specs
27 s; migrate_text 189 s (32%), 3318 calls from view._as_current (old_layout.every 122 s,
clean_read.every 66 s) and 1219 from validate._in_memory; open_plan_branches 110 s (19%),
4 calls, twice per side (debt.compute and convert_check.open_branches); load_settings 882
calls 70 s (12%) from verification.exit._build 32 s, _promote 28 s, ops.holds 9 s;
merged._Git.lines 1279 git processes 42 s (7%); _safe_branch 780 git processes 17 s (3%).

placement-quiet walk, every fr process under cProfile (82 processes, 424 s): imports 96 s
(23%; fr.cli's module 79 s, the command modules it imported), git processes 297 s (70%):
settings loads 403 calls 41 s (10%), layout_for 2005 calls 33 s (8%), fold.effective 43 s
(10%). run resolve (8 profiles, 125 s): apply_record 62 s, writes.commit 53 s, the advance
chain 38 s, publication.reconcile 28 s, about 330 git processes per call spread over
~40 callers, load_settings 117 calls 13 s (11%), layout_for 10 s (8%), imports 11 s (9%).
push (6, 18 s): 84 git processes each, atomic_push 8 s (44%), imports 4 s (24%).
run advance (5, 19 s): 105 git processes each, commit_records 5 s (26%), tickets.decide
3 s (16%). closeout feature (2, 5.5 s): 117 git processes each, atomic_push 3 s (57%).
Profiles: CIREL/pc/before.prof, CIREL/prof-quiet-b/*.prof.

<!-- fr:journal kind=discovery scope=plan id=p2-says-proof created=2026-12-31T11:36:57+00:00 phase=2 -->
### p2-says-proof · discovery · The `says` helper gives byte-identical output inside fr's caches (P2.T2.S3) (phase 2)

Same paths, a fresh origin, clone and HOME each run (CIREL/proof-says.sh), the helper of
this phase against the unchanged one: released fr 9.2.8 on the old copy 192621 bytes
identical (171 s unchanged, 175 s now: it has git_cache.scope only and gains nothing);
candidate on the old copy 195812 bytes identical (283 s -> 112 s); candidate on the
converted copy 195812 bytes identical (395 s -> 190 s).

<!-- fr:journal kind=discovery scope=plan id=p2-released-read-breaks created=2026-12-31T11:36:57+00:00 phase=2 -->
### p2-released-read-breaks · discovery · A broken released read fails the real-copy script (P2.T2.S4) (phase 2)

A copy of the script with the released interpreter replaced by /usr/bin/false
(CIREL/break-tree) exited 1 after 233 s: the background read printed "SCENARIO FAIL: the
fr of /usr/bin/false cannot read the branch of .../old/copy", and after the conversion
`wait` failed the script with "the released fr's read of the branch before the
conversion".

<!-- fr:journal kind=decision scope=plan id=p2-dropped-branches-once created=2026-12-31T11:36:57+00:00 phase=2 -->
### p2-dropped-branches-once · decision · Each side's open plan branches are still read twice in the conversion check (R9) (phase 2)

Passing the branches debt.compute read to convert_check.open_branches would save the
second cursor reading, but _run_branches prints each skipped cursor on stderr
(say_skipped): read once, those lines would print once instead of twice, an output
change R9 forbids. The second reading is cheap now that each text is migrated once.

<!-- fr:journal kind=discovery scope=plan id=p2-results created=2026-12-31T11:36:57+00:00 phase=2 -->
### p2-results · discovery · Before and after on this host, per scenario and step (R6, R7) (phase 2)

Pairs run at once (load 7 to 36). Coverage: CIREL/checks-after.txt against
checks-before.txt lacks nothing; the real-copy script's two changed lines are the same
checks reworded (`|| fail "clones of the copy"`, `says "$RELEASED" ... &`), and it gains
three (the search's own failure, the wait, the released origin still at the old tip).

real-copy 928 s -> 384 s (-59%; target -50%): newest commit 159 -> 0.6 s; copy 20 -> 15;
clones 4 -> 2; released `says` 160 s -> off the critical path (beside the conversion,
done when `wait` ran); conversion 326 -> 211 s (with the released read beside it;
alone 516 -> 277 s, -46%, output, commit and every ref identical); candidate `says`
226 -> 122 s; the rest unchanged.
placement-quiet 370 s -> 307 s (-17%; target -25%): run resolve 190 -> 159 s, push 17 ->
14, run advance 17 -> 13. cutover-rehearsal 458 s -> 373 s (-18.5%; target -25%): run
resolve 197 -> 162 s, push 26 -> 20, isolation up 14 -> 11. placement-stealth 764 s ->
702 s (-8%; target -25%; load 19 to 36, the heaviest of the four pairs): push 59 -> 44 s,
run advance 57 -> 48, run resolve 310 -> 310.
An earlier quiet pair with the lazy command tree alone: 518 -> 473 s (-9%).

Per change: the lazy command tree: `fr --version` 1.10 -> 0.35 s, `fr run --help` 1.38
-> 0.67 s, `fr settings paths` 0.78 -> 0.25 s (6 alternating runs each, load 29). A
commit's settings file read from git once: one settings load 104 -> 61, 124 -> 83,
102 -> 100 ms (20 loads, three rounds, load 13 to 21), a walk does about 400. The
conversion check's memos: in the profile they were 32% (migrations), 12% (settings) and
3% (branch checks) of the command; together with the rest, 516 -> 277 s.

Host figures suggest real-copy meets its target; quiet, stealth and cutover do not on
this host (p2-walk-targets). Only the medians of three green CI runs settle any of them.

<!-- fr:journal kind=discovery scope=plan id=p2-git-repeats created=2026-12-31T11:36:57+00:00 phase=2 -->
### p2-git-repeats · discovery · Most of a walk's git processes were exact repeats inside one fr process; one cache answers them (phase 2)

Every git process of placement-quiet logged (a sitecustomize wrapper round subprocess:
fr argv, cwd, git argv, caller, seconds; CIREL/gittrace, analysed by CIREL/gtan.py), and
grouped by (cwd, argv) within one fr process. Before this phase: 13518 git processes in
113 fr processes, 7775 exact repeats (58%): 6450 ref/config/location reads (b), 787
reads by object id (a), 206 of the working tree or index (c), 332 writes, network and
other. After the earlier commits of this phase: 12829, 7134 repeats. In 7 `run resolve`
calls: 2305 git processes, 1428 repeats (1180 of class b: `rev-parse --verify --quiet
refs/remotes/origin/main^{commit}` 120, `--show-toplevel` 110, `--absolute-git-dir` 109,
`--verify HEAD` 105, `origin/fr^{commit}` 85, `for-each-ref` 113, `remote get-url` 32);
one `run advance` about 104 git processes, 35 repeats; one `push` about 80, 20 repeats.

Removed at the lowest shared function: `fr.git_cache.answer`, which `fr.git.git_answer`,
`fr.git._run_git`, `fr.artifacts.view._git` and `fr.git_policy.push.run_git` ask, so
every caller gains unedited. Inside the command's existing scope a listed read-only
question (location, a full ref or HEAD, symbolic-ref, remote, a config key,
for-each-ref, and ls-tree/cat-file/show/rev-list/merge-base/log of object ids or HEAD,
`cat-file --batch` of object ids) runs once and is answered again while a stamp of
what it read is unchanged: git_cache's fingerprint (configs, git env, HEAD,
packed-refs) plus the named loose ref files, every file below a for-each-ref prefix,
and for history the shallow file, grafts and replace refs. A commit, a moved or packed
ref, a new nested ref, a branch switch and a config edit mid-command are each seen by
the next question (tests/unit/test_git_cache_answers.py, 22 tests; two tests of
test_git_cache.py now check the stored keys, since the questions under a refusal are
answered from the new layer). Class c (status, diff, ls-files) is left alone.

Result, quiet walk with the cache (round v1, 106 of its 113 fr processes before the run
was stopped): 7421 git processes, 1996 exact repeats; that is about -43% git processes
against 12829. What repeats now is mostly `cat-file --batch` of names that are not
object ids and `rev-list --stdin` (input differs), writes and pushes, and the working
tree reads of class c. The scripts' own fixed cost was measured too: 87 helper Pythons
0.5 s and 4 `settings paths` 3.8 s per quiet walk, under 2%, so left alone.

<!-- fr:journal kind=discovery scope=plan id=p2-walk-targets created=2026-12-31T11:36:57+00:00 phase=2 -->
### p2-walk-targets · discovery · R7's targets for the three walks are settled by CI's medians at deliver, not on this host (phase 2)

Measured before the cache: quiet -17%, cutover -18.5%, stealth -8% (p2-results). With
it, the quiet walk starts about 43% fewer git processes (p2-git-repeats), and process
counts do not depend on load. The timed pairs with the cache (two rounds of quiet,
cutover, stealth) were started and stopped unfinished: the host's load reached 91
(other sessions), so no seconds from them are comparable. What is left after it is
not repetition: writes, pushes, fetches, working-tree reads and reads with differing
input. The pairs (CIREL/walks2.sh) or CI's medians settle the seconds; no check, step
or limit was changed.

Driver's note: recorded as a discovery because no phase work is left that this names. The row ci-slow-scenarios-halved stays not-implemented until three green CI runs give the medians; a missed target goes to the operator then, as R7 says.

<!-- fr:journal kind=finding scope=plan id=p2-own-artifacts-red created=2026-12-31T11:36:57+00:00 phase=2 state=open review_scope=out -->
### p2-own-artifacts-red · finding [open] (reviewer: out of scope) · test_this_repos_own_artifacts_are_structurally_valid fails on origin/fr, with or without this phase (phase 2)

It reads origin/fr: the plan of 2026-12-batch-archived-worker-slots (archived-slots)
misses step ids P1.T1.S3 and P1.T3.S7 in its state. It fails the same with this phase's
product changes stashed; it is that feature's artifact, not this change.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-31T11:36:57+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

measurement only: no code of the product or the scripts changed

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t2 created=2026-12-31T11:36:57+00:00 phase=2 -->
### no-refactor-p2-t2 · discovery · no-refactor-because P2.T2 (phase 2)

the search is one function beside the helper's other verbs, and the caches are opened by one context manager used by `of` alone; nothing was left duplicated

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-31T11:36:57+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

each memo is one scope beside the existing ones (one_reading, git_cache.scope) and one helper (_once, _safe_branches); a shared branches result was tried and dropped (p2-dropped-branches-once), so nothing was left to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t4 created=2026-12-31T11:36:57+00:00 phase=2 -->
### no-refactor-p2-t4 · discovery · no-refactor-because P2.T4 (phase 2)

the root entries are one table (_ENTRIES) read by one builder (_built); the walking tests share tests/cli_tree.py

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t5 created=2026-12-31T11:36:57+00:00 phase=2 -->
### no-refactor-p2-t5 · discovery · no-refactor-because P2.T5 (phase 2)

measurement and documentation only

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-31T12:47:53+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · git_cache.answer caches "object missing", so fr placement convert fails after it fetches a remote tip the clone lacked (phase 2)

Reproduced: exit 0 before the phase, exit 2 after it, whenever someone else pushed first.

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-31T12:47:53+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · rev-list --not --remotes is cached without watching remote refs (phase 2)

unpushed() could give push and squash a stale commit range.

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-31T12:47:53+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · The cache accepts questions whose inputs its stamp does not cover (phase 2)

Symbolic refs, ref globs, per-worktree refs and format atoms were reproduced stale.

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-31T12:47:53+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · Cached git answers are never evicted in the long-running drivers (phase 2)

About 443 KB per changed fr tip in one command scope that lives for days.

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-31T12:47:53+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · The real-copy script's EXIT trap does not stop the background released read (phase 2)

It leaves an orphan, files in a removed directory and a delayed failure.

<!-- fr:journal kind=decision scope=plan id=p2-no-git-answer-cache created=2026-12-31T12:47:53+00:00 phase=2 -->
### p2-no-git-answer-cache · decision · No per-command cache of git answers (phase 2)

Tried in 43e74962df (13518 to about 7421 git processes on the quiet walk) and removed after review p2-r1 to p2-r4: it gave stale answers. A narrowed version was not built or measured. The estimate that it would save under 10% rests on most repeats coming right after fr writes refs, where a stat stamp cannot be trusted. The quiet walk is back at about 12829 processes; the saving in p2-git-repeats no longer applies.

<!-- fr:journal kind=discovery scope=plan id=p2-walks-after-removal created=2026-12-31T12:47:53+00:00 phase=2 -->
### p2-walks-after-removal · discovery · The three walks miss -25% on this host; CI medians decide (phase 2)

Before -> after without the cache: quiet 370 -> 307 s (-17%), cutover 458 -> 373 s (-18.5%), stealth 764 -> 702 s (-8%, the noisiest pair); real-copy 928 -> 384 s (-59%). This replaces the cache figures in p2-walk-targets. The row ci-slow-scenarios-halved waits for three green CI runs; a missed target goes to the operator with those medians.

<!-- fr:journal kind=review scope=plan id=phase-2-review created=2026-12-31T12:47:53+00:00 phase=2 -->
### phase-2-review · review · Independent review of phase 2: five findings, all fixed (phase 2)

Reviewer Phase2Review raised p2-r1 to p2-r5. Fix check round 1 closed all five and raised nothing new.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-31T12:47:53+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: git_cache.answer caches "object missing", so fr placement convert fails after it fetches a remote tip the clone lacked (phase 2)

The git answer cache was removed whole in 56a1cfb725. A CLI test converts a tip the clone lacks (86764efe84).

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-31T12:47:53+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: rev-list --not --remotes is cached without watching remote refs (phase 2)

The git answer cache was removed whole in 56a1cfb725. The push path runs git itself again.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-31T12:47:53+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: The cache accepts questions whose inputs its stamp does not cover (phase 2)

The git answer cache was removed whole in 56a1cfb725.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-31T12:47:53+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: Cached git answers are never evicted in the long-running drivers (phase 2)

The git answer cache was removed whole in 56a1cfb725.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-31T12:47:53+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: The real-copy script's EXIT trap does not stop the background released read (phase 2)

The trap stops the read and its child, waits, then removes the directory; tested (86764efe84).

<!-- fr:journal kind=finding scope=plan id=p2-own-artifacts-red-resolved created=2026-12-31T12:47:53+00:00 phase=2 state=open resolves=p2-own-artifacts-red out_of_scope=true -->
### p2-own-artifacts-red-resolved · finding [out-of-scope] · resolves p2-own-artifacts-red: test_this_repos_own_artifacts_are_structurally_valid fails on origin/fr, with or without this phase (phase 2)

Not caused by this change: the test reads origin/fr, where another feature's plan (batch-archived-worker-slots) lacks two step ids. It fails the same without this phase.

<!-- fr:journal kind=decision scope=plan id=p3-schema-22 created=2026-12-31T14:09:34+00:00 phase=3 -->
### p3-schema-22 · decision · Merged origin/main (v11.19.0, 48b43fc77e); main keeps judgements schema 21 for waivers and queue_timeout takes 22 (phase 3)

Main had taken 21 for a batch's `waivers` (2026-12-batch-prerequisite-ancestry R9). In the merge
commit 48b43fc77e (an ordinary merge, no rebase), `queue_timeout` moved to 22: the constant, the `schema_`
Literal, `SCHEMA_22_EVENTS` and its `_EVENT_SCHEMAS` row, the comments, the fr-triage skill and both
mirrors, `docs/explainers/fr-triage.md`, `docs/herdr-control-sessions.md`, `AGENTS.md`, and the schema
in the scenario's world and in the operator tests. Main's own 21 tests stay; its "the current schema is
21" pins now read "21 and older are read" and "a write stamps the current schema"
(`test_triage_judgements_schema21.py`, `test_triage_waivers.py`). `test_triage_judgements_schema22.py`
pins 22, refuses a `queue_timeout` in a file stamped 21 or 20, and reads a 21 file without one. The
conflicts were the schema comment and pins, the skill's schema line and its driver line, `AGENTS.md`
and `fr-triage.md` (both sides kept); `ci.yml` and `.test_durations` did not conflict. Main's new
readers (`prerequisites.py`, the landing views in `wave_driver_reads`/`_slots`/`_snapshot`) read merged
PRs and batch waivers, never queue events or slots, so a held or retried slot is simply an unlanded
open PR to them; no main module reads `STATE_KINDS` beyond what this branch already checked.

<!-- fr:journal kind=discovery scope=plan id=p3-merge-moved-phase-2-pins created=2026-12-31T14:09:34+00:00 phase=3 -->
### p3-merge-moved-phase-2-pins · discovery · The merge changed two of phase 2's pins; main's new commands and its ops artifact 4 explain both (17dfe77a5a) (phase 3)

After the merge the fast tier failed in three tests of phase 2's own pins. `tests/fixtures/cli/command_tree.tsv`
now lists main's `triage batch waive` and `ops publish` (`test_cli_lazy_groups`, `test_cli_help_brackets`).
`test_convert_check_once` counts 10 stale artifacts, not 9, because main raised the ops artifact from version 3
to 4, so the fixture's `plans/a/ops.yaml` is stale too. A probe listed all ten. No other count moved.

<!-- fr:journal kind=discovery scope=plan id=p3-captured-fixtures created=2026-12-31T14:09:34+00:00 phase=3 -->
### p3-captured-fixtures · discovery · The timeout fixtures are the forge's own answers for runs 52734142137 and 52742169137, both attempts (phase 3)

`tests/fixtures/ci_timeout/run-<run>.json`: attempt 2 is `commit_checks`' answer, built by
`fr.real_ghrestclient._commit_check_records` from the raw check-runs, status and workflow-runs replies;
attempt 1 is the attempt's own jobs list (a job's id is its check run's), since `filter=latest` no
longer returns it. Annotations are `check-runs/<id>/annotations` of every cancelled or failed check:
a timed-out shard carries "The job has exceeded the maximum execution time of 20m0s" and "The operation
was canceled."; `ci-ok` carries "Process completed with exit code 1.". Run 52742169137's first attempt
cut off three shards (test (1), (3), (4)), each other attempt one.

<!-- fr:journal kind=decision scope=plan id=p3-hold-state-kind created=2026-12-31T14:09:34+00:00 phase=3 -->
### p3-hold-state-kind · decision · `infrastructure hold` joins STATE_KINDS, so the closed-set pin in test_triage_queue_states moved (phase 3)

Spec §C gives a held entry its own state, `infrastructure hold: …`, and R14 wants it on the line, the
board, `queue list` and the comment, which all read `wave_queue.states`. The closed set is pinned by
`test_the_closed_set_is_exactly_these_kinds`; that one assertion now lists the new kind. It is the one
existing queue test changed beside the schema-20 pins; the spec wins over the brief's "unchanged".
The refusal text of `fr triage queue retry` keeps "no halted merge queue" (`test_triage_batch_leave_wave`
pins it) and adds "and no infrastructure hold".

<!-- fr:journal kind=decision scope=plan id=p3-ask-again-and-wait created=2026-12-31T14:09:34+00:00 phase=3 -->
### p3-ask-again-and-wait · decision · A recorded retry the forge does not show is asked again without a new event, and held after check_wait_minutes from its record (phase 3)

Spec §C case 1. `queue_timeout.step` reads the record alone: every run and attempt of the read already
recorded is `ask` (the executor asks without writing; `already running` counts as started) until
`queue.check_wait_minutes` after the first record, then `hold`. So "never asked twice for one attempt"
holds in the sense R12 states: one event per attempt, and the forge never starts a second re-run of one
attempt, since a started re-run shows a new attempt (or a running run) on the next read. A refused ask
is said only (quiet), never recorded again.

<!-- fr:journal kind=decision scope=plan id=p3-unread-clock-durable created=2026-12-31T14:09:34+00:00 phase=3 -->
### p3-unread-clock-durable · decision · When a timeout's evidence became unreadable is a queue_wait in the record, so a driver of one process per pass asks too (phase 3)

R17's Need comes after `check_wait_minutes` of failed annotation reads, and the cloud driver runs one
process per pass, so the clock is the record's (5efcd77f01): `read_slots` owes a
`queue_wait` `timeout-unread:<tip>` when an unread spell begins and `timeout-read:<tip>` when a read of
a slot with an open spell is not unread; `queue_facts.check_waits` folds them (a train's end or the
slot's loss also ends a spell, a landing or a halt every wait), and `read_slots` gives the unread
slot's `Timeout.since` from it. The driver records the owed events after its reads, under `--yes` only,
as it records `queue_trusted`. The in-memory `_timeout_unread` is gone. Tests: a new process per pass
raises the Need at 30 min and not before, one failed read asks nobody, a later spell counts from its
own start, and a plan-mode pass writes nothing (`test_queue_timeouts.py`, and the driver's own pass in
`test_triage_batch_drive_cmd.py`).

<!-- fr:journal kind=decision scope=plan id=p3-hold-keeps-fault-streak created=2026-12-31T14:09:34+00:00 phase=3 -->
### p3-hold-keeps-fault-streak · decision · Any train that ends on an infrastructure hold keeps the release fault streak as it was (phase 3)

R19 says this of a release-only train; `replay` applies it to every train whose end follows a held
`queue_timeout` in it, a PR's too: a hold says nothing about the release either way, and R13 forbids
calling a release at fault on a timeout.

<!-- fr:journal kind=decision scope=plan id=p3-readers-checked created=2026-12-31T14:09:34+00:00 phase=3 -->
### p3-readers-checked · decision · Of the other queue-event readers only readiness and queue_comment changed; wave_report, move_blockers and operator_entries did not (phase 3)

`readiness._ejected` now names a hold as why an approved PR is `not-queued`, and the queue comment shows
the hold's state as it is (it names the next action). `wave_report` lists how a PR's queue ended; a hold
ends nothing (the PR returns on a retry or a new head), so it is not reported. `move_blockers` reads
train events (a hold ends with `train_end`) and `operator_entries` reads builds and replay, which a hold
leaves as they are. `replay` now folds `queue_retry`, but only into the timeout counts and holds; halts
are still lifted by `_last_halt`.

<!-- fr:journal kind=discovery scope=plan id=p3-change-fragment-pushed created=2026-12-31T14:09:34+00:00 phase=3 -->
### p3-change-fragment-pushed · discovery · `fr change add` committed and pushed the fragment on `fr` itself (388a372d41) (phase 3)

Under quiet the command writes `features/2026-12/batch-ci-reliability/change.yaml` on the shared `fr`
worktree and pushes it; that is the command's own write, not a push of the feature branch. Bump minor,
one line for the three parts (queue timings, faster `fr` start and conversion check, the timeout hold).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-31T14:09:34+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

ci_timeout.judge is one pure function over the records and an annotation reader; it reuses ci_request's and ci_evidence's record readers (_finished, _rerunnable, _attempt, _run_going, _unreplaced) instead of copies, so nothing was left to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-31T14:09:34+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

the fold is one small class (queue_timeout.TimeoutFold) that replay calls from two new branches; the schema change is one event class, one schema set and one row of _EVENT_SCHEMAS, the shape every earlier schema bump took

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-12-31T14:09:34+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

the planner, executor and driver each gained one call into queue_timeout (timeout_asks, hold_action/step, act, _slot_timeout); the hold reuses _decided's landing and train-end path rather than a second one

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t4 created=2026-12-31T14:09:34+00:00 phase=3 -->
### no-refactor-p3-t4 · discovery · no-refactor-because P3.T4 (phase 3)

the state text has one builder (queue_timeout.hold_text) that the state, the leaving state, the Need, the release line and the retry preview all call; the retry verb extends the halt preview in place

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t5 created=2026-12-31T14:09:34+00:00 phase=3 -->
### no-refactor-p3-t5 · discovery · no-refactor-because P3.T5 (phase 3)

the scenario's world lives in one helper (_queue_timeouts.py) the .sh drives step by step; the docs are prose edits and the mirrors and CLI tables are generated

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-31T15:44:06+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · An unread timeout slot can still land by the merge-ref proof (phase 3)

R17 says nothing lands while the evidence is unread; reproduced.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-31T15:44:06+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · A driver stopped longer than the wait holds the PR without asking for the re-run (phase 3)

The wait ran from the record, not from a request.

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-31T15:44:06+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · A paused release-only train records another hold on every pass (phase 3)

The record grows and each pass counts as having acted.

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-31T15:44:06+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · A hold in a PR train keeps the release fault streak (phase 3)

R19 asks this of a release-only train alone.

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-31T15:44:06+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · The hold text is wrong for a release and for a re-run that never started (phase 3)

R14 needs the right next action.

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-12-31T15:44:06+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · fr triage queue retry lists and lifts holds that no longer stand (phase 3)

Old release holds, moved heads and closed PRs stayed listed.

<!-- fr:journal kind=finding scope=plan id=p3-r7 created=2026-12-31T15:44:06+00:00 phase=3 state=open review_scope=in -->
### p3-r7 · finding [open] (reviewer: in scope) · The retry budget counts run/attempt pairs, not retries (phase 3)

One retry over two runs spent both.

<!-- fr:journal kind=finding scope=plan id=p3-r8 created=2026-12-31T15:44:06+00:00 phase=3 state=open review_scope=in -->
### p3-r8 · finding [open] (reviewer: in scope) · Only one wording of GitHub's timeout annotation matches (phase 3)

The other wording got a red hand-back.

<!-- fr:journal kind=finding scope=plan id=p3-r9 created=2026-12-31T15:44:06+00:00 phase=3 state=open review_scope=in -->
### p3-r9 · finding [open] (reviewer: in scope) · A hold after a rebuild says "in 1 attempt" when three CI runs timed out (phase 3)

R14 requires the number of attempts.

<!-- fr:journal kind=finding scope=plan id=p3-r10 created=2026-12-31T15:44:06+00:00 phase=3 state=open review_scope=in -->
### p3-r10 · finding [open] (reviewer: in scope) · replay keeps hold_ends across queue_retry (phase 3)

A later real fault was not counted, or a stale one was kept.

<!-- fr:journal kind=decision scope=plan id=p3-fault-streak-release-only created=2026-12-31T15:44:06+00:00 phase=3 -->
### p3-fault-streak-release-only · decision · Only a release-only train that ends on its hold keeps the release fault streak (phase 3)

Replaces p3-hold-keeps-fault-streak after review p3-r4: a PR train that lands a release clears the streak and a real fault counts, as before this change.

<!-- fr:journal kind=review scope=plan id=phase-3-review created=2026-12-31T15:44:06+00:00 phase=3 -->
### phase-3-review · review · Independent review of phase 3: ten findings, all fixed (phase 3)

Reviewer Phase3Review raised p3-r1 to p3-r8. Fix check round 1 closed seven, kept p3-r6 open and raised p3-r9 and p3-r10; round 2 closed the three and raised nothing new. The reviewer found no path that lands a tree no CI tested.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-31T15:44:06+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: An unread timeout slot can still land by the merge-ref proof (phase 3)

No proof is asked for while the evidence is unread; a confirmed timeout keeps it (R18). bbe6b13d0e.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-31T15:44:06+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: A driver stopped longer than the wait holds the PR without asking for the re-run (phase 3)

The wait runs from the first request made; a crash can repeat a request, never skip it. 404c0b3bfe.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-31T15:44:06+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: A paused release-only train records another hold on every pass (phase 3)

A release already held plans only its train end; run through executor and scenario. 404c0b3bfe, 935927b8a7.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-31T15:44:06+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: A hold in a PR train keeps the release fault streak (phase 3)

Only a train that ends on a held release keeps the streak. 404c0b3bfe.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-31T15:44:06+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: The hold text is wrong for a release and for a re-run that never started (phase 3)

The event names its cause and the forge's cleaned refusal; a release has its own ending. 404c0b3bfe.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-12-31T15:44:06+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: fr triage queue retry lists and lifts holds that no longer stand (phase 3)

Only standing holds are listed; the preview says every count starts again. 404c0b3bfe, f258503f15.

<!-- fr:journal kind=finding scope=plan id=p3-r7-resolved created=2026-12-31T15:44:06+00:00 phase=3 state=fixed resolves=p3-r7 -->
### p3-r7-resolved · finding [fixed] · resolves p3-r7: The retry budget counts run/attempt pairs, not retries (phase 3)

Retries are counted; the pairs only recognise a recorded attempt. 404c0b3bfe.

<!-- fr:journal kind=finding scope=plan id=p3-r8-resolved created=2026-12-31T15:44:06+00:00 phase=3 state=fixed resolves=p3-r8 -->
### p3-r8-resolved · finding [fixed] · resolves p3-r8: Only one wording of GitHub's timeout annotation matches (phase 3)

Both match as a whole. The second is GitHub's documented form, not captured here. deb7e37af9.

<!-- fr:journal kind=finding scope=plan id=p3-r9-resolved created=2026-12-31T15:44:06+00:00 phase=3 state=fixed resolves=p3-r9 -->
### p3-r9-resolved · finding [fixed] · resolves p3-r9: A hold after a rebuild says "in 1 attempt" when three CI runs timed out (phase 3)

Counted from the recorded retries, by one helper for every view. f258503f15.

<!-- fr:journal kind=finding scope=plan id=p3-r10-resolved created=2026-12-31T15:44:06+00:00 phase=3 state=fixed resolves=p3-r10 -->
### p3-r10-resolved · finding [fixed] · resolves p3-r10: replay keeps hold_ends across queue_retry (phase 3)

queue_retry resets it. f258503f15.

<!-- fr:journal kind=finding scope=plan id=p2-own-artifacts-red-resolved-2 created=2026-12-31T15:44:06+00:00 phase=3 state=refuted resolves=p2-own-artifacts-red -->
### p2-own-artifacts-red-resolved-2 · finding [refuted] · resolves p2-own-artifacts-red: test_this_repos_own_artifacts_are_structurally_valid fails on origin/fr, with or without this phase (phase 3)

No longer holds, and nothing was fixed here: the test read another feature's plan on origin/fr while that feature was being implemented. Its own session has since completed the plan's step state, and test_this_repos_own_artifacts_are_structurally_valid passes on this branch at f258503f15 against the origin/fr fetched on 2026-12-31 at 16:35.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-wave-driver.md says no PR train starts while a release ask stands and that drive waits for it, but a …

fr-wave-driver.md says no PR train starts while a release ask stands and that drive waits for it, but a release on an infrastructure hold lets PR trains start and stops an idle drive

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · The skill's one-state list, and the page's and skill's queue-comment lists, omit the new `infrastructure …

The skill's one-state list, and the page's and skill's queue-comment lists, omit the new `infrastructure hold` state

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · The cli.md review stamp says every command's help and the tree are unchanged, but this change rewrote the …

The cli.md review stamp says every command's help and the tree are unchanged, but this change rewrote the help of `fr triage queue retry`

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · fr-wave-driver.md documents the timeout rule but its `covers:` omits ci_timeout.py and queue_timeout.py

fr-wave-driver.md documents the timeout rule but its `covers:` omits ci_timeout.py and queue_timeout.py

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · The LIGHT_SKIPPABLE comment in ci_lane.py says store-timings runs only on the landed lane; it also runs on …

The LIGHT_SKIPPABLE comment in ci_lane.py says store-timings runs only on the landed lane; it also runs on a full push to main

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · While a timeout retry is running, one failed second read of the checks makes the slot red: it is rebuilt, …

While a timeout retry is running, one failed second read of the checks makes the slot red: it is rebuilt, the live re-run is dropped and a retry is spent

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · An infrastructure hold quotes only the first re-run refusal, so a transient 502 hides the later, real …

An infrastructure hold quotes only the first re-run refusal, so a transient 502 hides the later, real cause (a 403)

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · Unread timeout evidence is not said and its cause is not recorded until check_wait_minutes have passed

Unread timeout evidence is not said and its cause is not recorded until check_wait_minutes have passed

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · accept reports timings as "stored" before the cache save, whose failures the pinned action swallows

accept reports timings as "stored" before the cache save, whose failures the pinned action swallows

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · ci_timeout.judge excuses every failing required check as a gate, so a required ordinary job's real failure …

ci_timeout.judge excuses every failing required check as a gate, so a required ordinary job's real failure beside a timeout becomes an infrastructure hold that never names it (R16)

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test covers a timeout hold planned behind a landing that fails; removing the executor's guard passes …

No test covers a timeout hold planned behind a landing that fails; removing the executor's guard passes 558 tests

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · A retry over two runs is never tested where the forge is asked; asking only the first run, or stopping at …

A retry over two runs is never tested where the forge is asked; asking only the first run, or stopping at "already running", passes

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · The Need for unread timeout evidence is untested for a release-only train; removing it passes

The Need for unread timeout evidence is untested for a release-only train; removing it passes

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · Nothing tests that an unread slot is read again on the next paced pass; deleting the line that asks for it …

Nothing tests that an unread slot is read again on the next paced pass; deleting the line that asks for it passes

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · Untested: an unread clock ending with its train or lost slot, and a refused repeat request counting as quiet

Untested: an unread clock ending with its train or lost slot, and a refused repeat request counting as quiet

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · The migration memo's key (kind, root) and its rule not to keep an OSError are untested; breaking each passes

The migration memo's key (kind, root) and its rule not to keep an OSError are untested; breaking each passes

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · The commit-file cache ignores the root: a settings read from a subdirectory makes the later top-level read …

The commit-file cache ignores the root: a settings read from a subdirectory makes the later top-level read return defaults, and no test catches it

<!-- fr:journal kind=finding scope=plan id=l-tests-r8 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-tests-r8 · finding [open] (reviewer: in scope) · No test requires the timeout annotation to be a failure; a notice or warning with the same words would count

No test requires the timeout annotation to be a failure; a notice or warning with the same words would count

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · ci_timeout._aggregates excuses any failed required check that started after the cut-off jobs ended, so an …

P3: ci_timeout._aggregates excuses any failed required check that started after the cut-off jobs ended, so an ordinary required job that started late (queued for a runner) is still read as a timeout and never named in the hold, while the page and the skill say it keeps the normal recovery

<!-- fr:journal kind=finding scope=plan id=l-tests-r9 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-tests-r9 · finding [open] (reviewer: in scope) · test_one_migration dates both kinds as version 1, so dropping the kind from text_version's memo key passes …

P3: test_one_migration dates both kinds as version 1, so dropping the kind from text_version's memo key passes all 5 tests

<!-- fr:journal kind=finding scope=plan id=l-security-r3 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-security-r3 · finding [open] (reviewer: in scope) · docs/explainers/fr-wave-driver.md:501 still says a real test failure, beside a timeout or not, keeps the …

P3: docs/explainers/fr-wave-driver.md:501 still says a real test failure, beside a timeout or not, keeps the normal recovery, which contradicts the new text at lines 461-463 that a late-starting required job that failed is excused

<!-- fr:journal kind=finding scope=plan id=l-tests-r10 created=2026-12-31T18:11:12+00:00 state=open review_scope=in -->
### l-tests-r10 · finding [open] (reviewer: in scope) · no test gives an unstarted hold any excused checks, so dropping "also failed" and its log advice from …

P3: no test gives an unstarted hold any excused checks, so dropping "also failed" and its log advice from hold_text's unstarted branch (queue_timeout.py:296-300) passes the tests although the page says every hold names them

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-31T18:11:12+00:00 -->
### lens-review-1 · review · Lens review: docs-accuracy, errors, security, tests; 22 findings, all fixed

LensDocs raised 5, LensErrors 4, LensSecurity 1 and LensTests 8. Fix check round 1 closed the 18 and raised l-security-r2 and l-tests-r9; round 2 closed those and raised l-security-r3 and l-tests-r10; round 3 closed those and raised nothing. No reviewer found a path that lands untested code.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-wave-driver.md says no PR train starts while a release ask stands and that drive waits for it, but a …

The page, the skill and both mirrors are corrected. 4edc3a14c3.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: The skill's one-state list, and the page's and skill's queue-comment lists, omit the new `infrastructure …

The page, the skill and both mirrors are corrected. 4edc3a14c3.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: The cli.md review stamp says every command's help and the tree are unchanged, but this change rewrote the …

The false stamp is gone; the page is edited by this branch. 329b392084.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: fr-wave-driver.md documents the timeout rule but its `covers:` omits ci_timeout.py and queue_timeout.py

The page, the skill and both mirrors are corrected. 4edc3a14c3.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: The LIGHT_SKIPPABLE comment in ci_lane.py says store-timings runs only on the landed lane; it also runs on …

The comment names both cases. 329b392084.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: While a timeout retry is running, one failed second read of the checks makes the slot red: it is rebuilt, …

A run still going with a recorded retry is its own answer; nothing more is read. cefefc7fe0.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: An infrastructure hold quotes only the first re-run refusal, so a transient 502 hides the later, real …

A changed answer is recorded and the hold quotes the latest. cefefc7fe0.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: Unread timeout evidence is not said and its cause is not recorded until check_wait_minutes have passed

Said once per repo, commit and cause. cefefc7fe0.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: accept reports timings as "stored" before the cache save, whose failures the pinned action swallows

accept says accepted; a step after the save says stored or not stored. 27f3748912.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: ci_timeout.judge excuses every failing required check as a gate, so a required ordinary job's real failure …

A failed gate is excused only when it started after every cut-off job of its run had ended; commit_checks carries the times. cefefc7fe0.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test covers a timeout hold planned behind a landing that fails; removing the executor's guard passes …

The missing test is written and fails when the behaviour is broken. cefefc7fe0.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: A retry over two runs is never tested where the forge is asked; asking only the first run, or stopping at …

The missing test is written and fails when the behaviour is broken. cefefc7fe0.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: The Need for unread timeout evidence is untested for a release-only train; removing it passes

The missing test is written and fails when the behaviour is broken. cefefc7fe0.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: Nothing tests that an unread slot is read again on the next paced pass; deleting the line that asks for it …

The missing test is written and fails when the behaviour is broken. cefefc7fe0.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: Untested: an unread clock ending with its train or lost slot, and a refused repeat request counting as quiet

The missing test is written and fails when the behaviour is broken. cefefc7fe0.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: The migration memo's key (kind, root) and its rule not to keep an OSError are untested; breaking each passes

one_migration, read_once and the branch-name memo are tested by their keys. a3750f2e0c.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: The commit-file cache ignores the root: a settings read from a subdirectory makes the later top-level read …

The key holds the directory asked; four orders are tested. fca2e35465.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-tests-r8 -->
### l-tests-r8-resolved · finding [fixed] · resolves l-tests-r8: No test requires the timeout annotation to be a failure; a notice or warning with the same words would count

The missing test is written and fails when the behaviour is broken. cefefc7fe0.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: ci_timeout._aggregates excuses any failed required check that started after the cut-off jobs ended, so an …

Every hold names the failed checks it excused; the limit is documented. fce46e0128.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-tests-r9 -->
### l-tests-r9-resolved · finding [fixed] · resolves l-tests-r9: test_one_migration dates both kinds as version 1, so dropping the kind from text_version's memo key passes …

Two kinds with two stamps for one text. fce46e0128.

<!-- fr:journal kind=finding scope=plan id=l-security-r3-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-security-r3 -->
### l-security-r3-resolved · finding [fixed] · resolves l-security-r3: docs/explainers/fr-wave-driver.md:501 still says a real test failure, beside a timeout or not, keeps the …

The closing sentence carries the exception. 3a5488ab58.

<!-- fr:journal kind=finding scope=plan id=l-tests-r10-resolved created=2026-12-31T18:11:12+00:00 state=fixed resolves=l-tests-r10 -->
### l-tests-r10-resolved · finding [fixed] · resolves l-tests-r10: no test gives an unstarted hold any excused checks, so dropping "also failed" and its log advice from …

An unstarted hold with excused checks is tested. 3a5488ab58.
