<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-queue-delivery-evidence--queue-delivery-evidence

<!-- fr:journal kind=decision scope=plan id=d-queue-evidence-default created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-queue-evidence-default · decision · CursorPosition.queue_evidence defaults False in code; a facts file below schema 28 reads it True (phase 1)

The spec says an older facts file reads `queue_evidence` as True, "as pre_ops does". A field
default of True would also make every CursorPosition built in code (dozens of test fixtures
and any future constructor) rely on the queue. Instead the field defaults False, `cursor_position`
always sets it, and `Facts._queue_evidence_before_28` (a before-validator) sets True on every
cursor of a file whose schema is below `QUEUE_EVIDENCE_SCHEMA` (28). File-level behaviour is
the spec's; FACTS_SCHEMA moves 27 -> 28.

<!-- fr:journal kind=decision scope=plan id=d-forge-type-before-rules created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-forge-type-before-rules · decision · queue_rule asks `fr services` for the forge type before any rules read (phase 1)

So a GitLab or Gitea run with a local log makes no forge call at all (not even one that raises
UnsupportedForgeOperation): the forge type is a reason ("the forge is gitlab, whose rules fr
does not read"), read after the `queue:` block and before `git ls-remote --symref origin HEAD`.

<!-- fr:journal kind=decision scope=plan id=d-ruleset-404-is-a-reason created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-ruleset-404-is-a-reason · decision · a 404 on `GET rulesets/{id}` is a reason, not a failed read (phase 1)

A ruleset the token cannot read stays unreadable on every retry, so treating it as a failed
read would hold a worker pending forever; `unenforced` names it ("cannot be read with this
token (HTTP 404)"). Every other forge error propagates.

<!-- fr:journal kind=decision scope=plan id=d-every-supplying-ruleset created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-every-supplying-ruleset · decision · every ruleset that supplies a counted rule must be active with an empty bypass list (phase 1)

R1 is read literally: each ruleset supplying the force-push block or a strict rule naming a
gate is read, even when another ruleset supplies the same rule. A non-strict rule naming a
gate supplies nothing counted, so its ruleset is not read.

<!-- fr:journal kind=decision scope=plan id=d-recheck-param created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-recheck-param · decision · verify_ci gains `recheck=` for a reuse, beside `recovery=` (phase 1)

A `tests: reuse` of a CI witness passes the recorded witness as `recheck`: it chooses the rule
and offers its merge commit to `_tested_merge`, without recovery's semantics (a receipt commit
one ahead of the remote, the lost-acknowledgement branch).

<!-- fr:journal kind=decision scope=plan id=d-log-base created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-log-base · decision · one `ci_evidence.log_base` binds a local log under either rule (phase 1)

Fresh logs (tests_witness), log reuse and log recovery all go through `log_base`: a fresh log on
a batch branch asks R1 (branch, block, forge type, forge); under the queue rule it records
`merge-base(HEAD, tip fetched now)`. A recorded witness keeps its recorded rule.

<!-- fr:journal kind=discovery scope=plan id=x-required-names-keeps-cause created=2026-12-30T02:36:45+00:00 phase=1 -->
### x-required-names-keeps-cause · discovery · required_names already keeps the cause of a failed read (phase 1)

`queue_exec.required_names` raises `TriageError(...) from exc`, so `__cause__` already carries
the ProtectionReadError / UncheckedTipError; `read_enforcement` reads it there and queue_exec
needed no change for it.

<!-- fr:journal kind=finding scope=plan id=f-repo-enforced-today created=2026-12-30T02:36:45+00:00 phase=1 state=open review_scope=out -->
### f-repo-enforced-today · finding [open] (reviewer: out of scope) · this repo already satisfies R1's forge facts (phase 1)

Captured 2026-12-30: main's rulesets 17365086 (force-push block) and 27838472 (strict ci-ok)
are active with empty bypass lists, so batch PRs here take the queue rule as soon as this ships.

<!-- fr:journal kind=decision scope=plan id=d-held-why-in-readiness created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-held-why-in-readiness · decision · the pass's held reason moved to readiness.held_why instead of raising batch_drive's budget (phase 1)

The draft raised the batch_drive.py line budget to 1440 for the queue-unproven branch of `_member_reports`. Instead every held reason of an approved batch (not delivered, gated, queue-unproven) is one function, `readiness.held_why`, and batch_drive.py is 1428 lines under its unchanged 1430 budget. A queue-unproven held action carries the verdict and the next move, which `merge_refusal` (`fr triage batch merge`) repeats.

<!-- fr:journal kind=decision scope=plan id=d-config-before-clone created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-config-before-clone · decision · R1's configuration facts are judged before any clone, fetch or forge read (phase 1)

The draft read the default branch (and, on the board, opened the clone) before judging the `queue:` block, so a repo with no queue cost a clone read and a board test caught it. `queue_enforcement.block_refusal` (split out of `configuration_refusal`) and `config_lapse` answer `lapsed` from the collected config first, in `read_enforcement`, the board's `_enforcement` and the driver's `_enforcement_reads`.

<!-- fr:journal kind=decision scope=plan id=d-fixtures-state-no-queue created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-fixtures-state-no-queue · decision · delivered cursors in older-schema test fixtures state queue_evidence false (phase 1)

The 34 triage failures of the draft were facts built at schemas below 28 (DELIVERED in triage_board_fixtures, test_triage_board_lanes, the schema-18 cursor-read test and the triage-board-truth scenario facts) whose cursors now read True, plus the facts-schema pin and the generated claim/settle/config-skew/cancelled fixtures (regenerated). None relied on the queue, so each cursor says `queue_evidence: false` and the assertions are unchanged; the gated-window KeyErrors were the same cause (a held batch is not on the gated waiting list).

<!-- fr:journal kind=decision scope=plan id=d-scenario-verify-ci created=2026-12-30T02:36:45+00:00 phase=1 -->
### d-scenario-verify-ci · decision · the scenario walks the installed build's verify_ci, not a whole schema-2 run (phase 1)

tests/scenarios/queue-delivery-evidence.sh drives the installed candidate's own interpreter into `fr.run.ci_evidence.verify_ci` (what deliver, a reuse and a publication recovery ask) with the real REST client behind a fake `gh` and real git, instead of a ticketed schema-2 run through `fr run resolve`: the three rows are about the proof, and an interrupted publication cannot be staged through the CLI without a crash hook. The fake serves captures derived per request (its README names each field).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-30T02:36:45+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

one added notice line and its title constant in an existing function; nothing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-30T02:36:45+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

one shared sentence beside MANAGED_SENTENCE, words in a skill and four pages, and a scenario; no code to clean

<!-- fr:journal kind=finding scope=plan id=p1a-r1 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1a-r1 · finding [open] (reviewer: in scope) · log_base gets "" when the run has no explicit base_branch (the normal case), so R10 never applies and local logs still fall when main moves (phase 1)

**p1a-r1 (high, in scope): R10 never applies to a normal run, because an unset base is read as "not the default branch".**
- **Where:** `run/ci_evidence.py`, `log_base`; callers `run/evidence/suite.py:366` and `:490`, and `run/proof_recovery.py:41`.
- **What fails:** the callers pass `state.base_branch or ""`. `RunState.base_branch` is `None` unless someone ran `fr run target --base`; its docstring says "absent keeps the remote default". `log_base` hands `""` to `queue_rule`, and `configuration_refusal("" != "main")` answers "the PR targets , not the default branch main".
- **Probe:** in a fully enforced world, `log_base(root, client, "feat/batch-…", "")` returned `(<main's tip>, False)`. It should return `(<merge base>, True)`. `verify_ci(expected_base="")` works, because it takes the base from the PR.
- **Why it matters:** every ordinary batch run that uses a local suite log is bound to the present tip and refused once `main` moves. That is the bug in the issue. The tests miss it because they all pass `"main"`.
- **Fix:** resolve an empty base to the default branch before asking R1, as `_proof_target` does. Test with `base_branch=None` through `tests_witness` and `reuse_tests_witness`.

<!-- fr:journal kind=finding scope=plan id=p1a-r2 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1a-r2 · finding [open] (reviewer: in scope) · Under repo placement the queue rule reads gate_checks and the queue block from a stale origin/main before fetching, so a changed gate set or land: merge is accepted (phase 1)

**p1a-r2 (high, in scope): under `repo` placement, the queue rule reads the gate set and the `queue:` block from a stale `origin/main`.**
- **Where:** `run/ci_evidence.py`, `verify_ci`, `queue_rule`, `_queue_config`, `log_base`.
- **What fails:** the old path called `proof_base` first, which refuses a stale fetch, and only then read the gates. The new path reads `.fr/triage.yaml` and `.fr/ci.yaml` from the local tracking ref, and `queue_base` fetches afterwards. `read_checked` fetches nothing under `repo`.
- **Probes**, with `main` changed on origin and not fetched locally:
  - `main` adds the gate `security`, also required by the ruleset: the first `verify_ci` returned a `landing=queue` witness without it. The identical second call refused with "security absent", because the first call had fetched.
  - The same change during recovery: the old witness was accepted.
  - `main` changes to `land: merge`: still accepted as queue-verified.
- **Why it matters:** this breaks R1 ("read now") and R5 (a changed gate set must drop the evidence). `test_recovery_is_refused_after_the_gate_set_changes` hides it by running `git fetch` by hand first.
- **Fix:** fetch the target tip before any configuration or gate read on a batch branch. Drop the manual fetch from that test, and add a stale `queue:` case.

<!-- fr:journal kind=finding scope=plan id=p1a-r3 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1a-r3 · finding [open] (reviewer: in scope) · Lost-acknowledgement recovery is refused after main advances and the merge ref is rebuilt when the receipt's gate has no notice, though the recorded proof stands (phase 1)

**p1a-r3 (medium, in scope): a lost acknowledgement is still refused after `main` advances when the gate prints no notice.**
- **Where:** `run/ci_evidence.py`, the `_tested_merge` call in `verify_ci`, before `_confirmed_proof`.
- **What fails:** when the receipt commit is already on the PR, `verify_ci` first runs `_tested_merge` on the receipt head. The recorded merge has the receipt's parent as its second parent, so it cannot match, and only the live merge ref is left. If that was rebuilt, the result is a refusal: "carries no fr-tested-merge notice … re-run CI".
- **Probe:** `_published`, notices cleared, `_rebuilt`, then recovery: refused.
- **Why it matters:** R4 says a forward move never refuses recovery. The value computed there is then thrown away (`return recovery`). The existing test adds a notice to the receipt's check run, so it misses this.
- **Fix:** under the queue rule, when `recorded.tested != ci_sha`, require the receipt head's gates to be green and go straight to `_confirmed_proof`.

<!-- fr:journal kind=finding scope=plan id=p1a-r4 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1a-r4 · finding [open] (reviewer: in scope) · A failed read of the gate configuration becomes "no gate check is named" for logs, or an exit 2 refusal for CI, instead of pending exit 75 (phase 1)

**p1a-r4 (medium, in scope): a failed read of the gate configuration is taken as a disproved fact, or as a refusal, instead of pending.**
- **Where:** `run/ci_evidence.py`, `gates()` inside `log_base` (`except CiEvidenceRefused: return []`), and `_at_tip`, which wraps `UncheckedTipError` and `ProtectionReadError` in `CiEvidenceRefused`.
- **Probe:** I made the gate read raise `UncheckedTipError("cannot fetch fr-config from origin")`.
  - `log_base` fell back to the current-base rule, saying "no gate check is named, so no rule can require one".
  - `verify_ci` refused (exit 2) instead of returning pending (exit 75).
- **When it happens:** mainly quiet repos with an owner grant, because `trust.verified` asks the forge again on every read. Otherwise the first read's success is cached.
- **Why it matters:** R1 and §A require these two errors to stay pending. The tests only fail the `triage.yaml` read. A malformed `ci.yaml` is also misreported as "no gate check is named".
- **Fix:** turn those two causes into `EnforcementUnread` inside the gate read, and return `[]` only when no gate is really declared or required.

<!-- fr:journal kind=finding scope=plan id=p1a-r5 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1a-r5 · finding [open] (reviewer: in scope) · HostRefusedError from the new enforcement read escapes tests_witness and reuse_tests_witness on the local-log paths as a traceback (phase 1)

**p1a-r5 (medium, in scope): a refused forge host escapes as a traceback on the local-log paths.**
- **Where:** `run/evidence/suite.py`, `tests_witness` and `reuse_tests_witness`.
- **What fails:** `queue_rule` deliberately re-raises `HostRefusedError`. The CI path and `proof_recovery` catch it. The two log paths catch only `EnforcementUnread`, `CiEvidenceRefused` and, for a fresh log, `GitUnavailableError`.
- **Probe:** `reuse_tests_witness` with a client that raises `HostRefusedError` let it escape. I found no handler for it in `run_cmd.py` or `run_lock.py`.
- **Why it matters:** a local log needed no forge read before this change, so a batch worker whose `gh` is not logged in to the host now crashes when it offers one.
- **Fix:** return the same refusal verdict `ci_tests_witness` gives, on both log paths, with a test.

<!-- fr:journal kind=finding scope=plan id=p1a-r6 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1a-r6 · finding [open] (reviewer: in scope) · unenforced judges "no merge_queue rule" from the first page of branch rules only, so a rule on a later page is missed (phase 1)

**p1a-r6 (low, in scope): R1's "no rule requires a forge merge queue" is judged from the first page of rules only.**
- **Where:** `real_ghrestclient.py:1175`, `branch_rules`, used by `queue_enforcement.unenforced`.
- **What fails:** `branch_rules` makes one unpaged call. The live route is paged: with `per_page=1` it returned a `Link` header with `rel="next"` and three pages. [INFERENCE] GitHub's default page is 30 rules.
- **Why it matters:** with more rules than one page (stacked organisation rulesets), a `merge_queue` rule on page 2 is missed and `unenforced` answers proven. A strict or force-push rule on page 2 gives a false lapse. The method is older, but this change is the first to rely on a rule being absent.
- **Fix:** read every page, keeping the malformed-reply check, and add a two-page test.

<!-- fr:journal kind=finding scope=plan id=p1b-r1 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1b-r1 · finding [open] (reviewer: in scope) · The scenario only calls verify_ci: no deliver resolve, publication recovery, admission, lapse of a relying witness, failed read or R10 log, so two of the three acceptance rows are not walked (phase 1)

**p1b-r1 (in, major): the scenario does not walk its three acceptance rows.** `tests/scenarios/queue-delivery-evidence.sh` only calls `verify_ci`. The journal says so openly, but the rows promise more. In scope because this change adds the scenario as those rows' evidence.
- **Main advances:** the row says a batch "delivers, recovers an interrupted delivery and is admitted… and its record names the base".
  - No `deliver` resolve runs, no PR body is checked, `proof_recovery.revalidate` is never called, and nothing is admitted.
  - "Recovery" is just `verify_ci(recovery=…)`.
- **Lapse:** the row covers a PR "that relied on it", and a fact that "cannot be read".
  - Every lapse case asks for a fresh proof with no recorded witness, so it exercises the ordinary current-base refusal.
  - It never weakens a fact under a recorded `landing=queue` witness, never makes a read fail (exit 75), and never shows the driver's hold.
- **Standalone:** this row is walked adequately at proof level.
- **R10:** the header claims it, but there is no suite-log step.
- **Fix:**
  - Add a `fr run resolve` delivery and recovery. `solo-ci.sh` already drives resolves.
  - Recheck a recorded witness under each lapse and under a 502.
  - Add a `fr triage batch merge` or `drive` pass that holds and then admits. `batch-merge-skip-held.sh` has the harness.
  - Otherwise, narrow the rows.

<!-- fr:journal kind=finding scope=plan id=p1b-r2 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1b-r2 · finding [open] (reviewer: in scope) · No test runs a real driver pass for R7; the snapshot wiring of _enforcement_reads and a hold-then-land sequence are untested (phase 1)

**p1b-r2 (in, medium): no test runs a real driver pass for R7.** `_enforcement_reads` is only called unbound on a fake `_Driver`. Every planner test hands `enforcement=` in directly.
- Nothing covers `wave_driver_snapshot.py:288`, which carries the answer into the snapshot, or a build, lapse and landing through the executor.
- If that wiring broke, every relying batch would be held forever and the tests would stay green.
- **Fix:** add the sequence in the table above to `tests/integration/test_queue_drive_cmd.py`. It took about 40 lines.

<!-- fr:journal kind=finding scope=plan id=p1b-r3 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1b-r3 · finding [open] (reviewer: in scope) · The unread-train test cannot detect a landing: no green slots, and it excludes a non-existent action kind "queue-end" (phase 1)

**p1b-r3 (in, medium): the "open train is left as it is" test cannot detect a landing.** `test_queue_evidence_admission.py:182` excludes `queue-land`, `queue-rebuild` and `queue-end`.
- `queue-end` is not an action kind; the real one is `queue-train-end`. This line is its only use in the repo.
- `_train_qs` supplies no slot results, so every slot is pending and `queue-land` could never be planned.
- With green slots the code does behave correctly.
- **Fix:** pass green slots for `s1` and `s2`, and assert that the only action is the warning.

<!-- fr:journal kind=finding scope=plan id=p1b-r4 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1b-r4 · finding [open] (reviewer: in scope) · An unparseable deliver witness containing landing=queue reads as queue_evidence=False, so the batch is admitted unproven (phase 1)

**p1b-r4 (in, medium): an unparseable witness that says `landing=queue` is treated as not relying on the queue.** `cursor.py:113` returns False when `parse_witness` returns None.
- I ran `ci:…;landing=queue;proof=….d;runs=3;tree=t` and got `deliver-done`, `queue_evidence=False`. That batch would be admitted with no enforcement check.
- This module's own docstring says a cursor may come from a newer fr, and R7 covers a batch that relies on the queue "or may". This version cannot write such a witness, so it needs a newer worker or a hand edit.
- **Fix:** when the text does not parse, return True, or at least when it contains `landing=queue`.

<!-- fr:journal kind=finding scope=plan id=p1b-r5 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1b-r5 · finding [open] (reviewer: in scope) · read_enforcement reports a GitError as lapsed (ending the train) and lets UnsupportedForgeOperation escape (phase 1)

**p1b-r5 (in, minor): a failed git read is reported as a disproved fact.** `GitError` is a `TriageError`, so `read_enforcement` (`queue_exec.py:1471`) returns `lapsed` for one raised inside `required_names`.
- I injected `GitError("git show failed…")` and got `lapsed`. That ends an open train instead of making it wait, against the function's docstring: "A failed read is never a disproved fact".
- `UnsupportedForgeOperation` from the same call is not caught at all and would escape the pass. I found no live route to that today.
- **Fix:** treat `GitError` as `unread` before the generic branch, and `UnsupportedForgeOperation` as `lapsed`.

<!-- fr:journal kind=finding scope=plan id=p1b-r6 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1b-r6 · finding [open] (reviewer: in scope) · A train waiting on an unreadable enforcement answer warns once and never becomes a Need, so a lasting failure blocks the queue silently (phase 1)

**p1b-r6 (in, minor): a train waiting on an unreadable answer never becomes a Need.** `_unread_warns` (`wave_queue.py:990`) escalates an unread approval to a `queue-need` after `stall_hours`. The new enforcement branch only warns once.
- I advanced the clock 30 days with the warning already said, and the plan had no actions.
- A lasting cause, such as a refused credential, blocks the whole repo's queue. That includes batches that do not rely on it, after one log line.
- The spec asks for "said once", but also for "the existing rule", which escalates.
- **Fix:** raise the same Need after `stall_hours`, naming the cause.

<!-- fr:journal kind=finding scope=plan id=p1b-r7 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1b-r7 · finding [open] (reviewer: in scope) · The merge-target guidance claims the queue tests the landing even under queue.ci none, and gives no route to fresh proof under the current-base rule (phase 1)

**p1b-r7 (in, minor): the merge guidance is wrong where the queue rule does not apply.** `MERGE_TARGET_SENTENCE` goes into every batch brief and states "the merge queue tests the combination that lands". That is false under `queue.ci: none`.
- `fr-goal` §8 also says never to merge because the base metadata is stale. Under the current-base rule a moved base is refused with "fetch and recheck", and a re-run keeps the old merge commit.
- `LAPSED_ACTION` tells the session to "deliver again on the current base" without saying how. A worker is left with no stated route.
- **Fix:** make the queue claim conditional. For the current-base rule, name the route: a fresh full-suite log, or a new pull-request run.

<!-- fr:journal kind=finding scope=plan id=p1b-r8 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1b-r8 · finding [open] (reviewer: in scope) · The queue line drops the "relies on the merge queue" context, and the board colours an operator-owned lapse as only waiting (phase 1)

**p1b-r8 (in, minor): two displays were not adapted to the new verdict.**
- The queue line drops the context. I saw `b1 waiting: whether the forge enforces it is unknown (…)`, where "it" refers to nothing, and `b1 waiting: ruleset 17365086 (protect main) lets 1 actor(s) bypass it`. The cause is `_verdict_state`, `wave_queue.py:1662`.
- On the board, a lapsed hold is the operator's move but gets `tone-wait`, the colour for "only waits". `kanban_render._MOVE` and `_BAD` do not list it.
- **Fix:** prefix the state with "its evidence relies on the merge queue, and". Give the lapsed case the operator tone.

<!-- fr:journal kind=finding scope=plan id=p1b-r9 created=2026-12-30T03:49:28+00:00 phase=1 state=open review_scope=in -->
### p1b-r9 · finding [open] (reviewer: in scope) · test_commit_checks compares check_run_id with itself, so a wrong id would pass (phase 1)

**p1b-r9 (in, minor): one edited assertion compares a value with itself.** `test_commit_checks.py:111` expects `"check_run_id": records["ci-ok"]["check_run_id"]`, inside a test whose purpose is exact equality.
- A wrong or zero id would pass, and the notice lookup depends on that id.
- **Fix:** pin the captured id, `113374481054`.

<!-- fr:journal kind=review scope=plan id=review-phase-1 created=2026-12-30T03:49:28+00:00 phase=1 -->
### review-phase-1 · review · Two fresh reviewers raised 15 findings, all in scope; all fixed and checked (phase 1)

Reviewers ReviewWorkerProof (p1a-r1 to r6, the worker's proof) and ReviewDriverHold (p1b-r1 to r9, the driver's hold, scenario and docs) read ebbf5e5f4a..8260b399b0. Fixes are 4ab15928d4, fd006c0302, fa472b0a9b and 754c80cf6e. FixCheck1 read 8260b399b0..754c80cf6e: every finding fixed, nothing new. The checker ran no tests.

<!-- fr:journal kind=finding scope=plan id=p1a-r1-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1a-r1 -->
### p1a-r1-resolved · finding [fixed] · resolves p1a-r1: log_base gets "" when the run has no explicit base_branch (the normal case), so R10 never applies and local logs still fall when main moves (phase 1)

fa472b0a9b. Fix check round 1: `log_base` now resolves an empty base to the remote default before asking the queue rule. Tests cover both a fresh log and a reuse with `base_branch=None`.

<!-- fr:journal kind=finding scope=plan id=p1a-r2-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1a-r2 -->
### p1a-r2-resolved · finding [fixed] · resolves p1a-r2: Under repo placement the queue rule reads gate_checks and the queue block from a stale origin/main before fetching, so a changed gate set or land: merge is accepted (phase 1)

fa472b0a9b. Fix check round 1: `queue_rule` fetches the target tip before reading the `queue:` block and the gate set. The current-base answer is taken before that fetch, so a stale fetch is still refused. The test's manual fetch is gone, and a `land: merge` case was added.

<!-- fr:journal kind=finding scope=plan id=p1a-r3-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1a-r3 -->
### p1a-r3-resolved · finding [fixed] · resolves p1a-r3: Lost-acknowledgement recovery is refused after main advances and the merge ref is rebuilt when the receipt's gate has no notice, though the recorded proof stands (phase 1)

fa472b0a9b. Fix check round 1: A receipt commit no longer goes through `_tested_merge`. Its own gates must be green, then `_confirmed_proof` checks the recorded proof.

<!-- fr:journal kind=finding scope=plan id=p1a-r4-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1a-r4 -->
### p1a-r4-resolved · finding [fixed] · resolves p1a-r4: A failed read of the gate configuration becomes "no gate check is named" for logs, or an exit 2 refusal for CI, instead of pending exit 75 (phase 1)

fa472b0a9b. Fix check round 1: Failed protection, tip and git reads of the gate set now raise `EnforcementUnread` (exit 75). A malformed gate file is named as malformed.

<!-- fr:journal kind=finding scope=plan id=p1a-r5-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1a-r5 -->
### p1a-r5-resolved · finding [fixed] · resolves p1a-r5: HostRefusedError from the new enforcement read escapes tests_witness and reuse_tests_witness on the local-log paths as a traceback (phase 1)

fa472b0a9b. Fix check round 1: Both local-log paths return the shared `host_refused` verdict with exit 2.

<!-- fr:journal kind=finding scope=plan id=p1a-r6-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1a-r6 -->
### p1a-r6-resolved · finding [fixed] · resolves p1a-r6: unenforced judges "no merge_queue rule" from the first page of branch rules only, so a rule on a later page is missed (phase 1)

fa472b0a9b. Fix check round 1: `branch_rules` reads every page. A malformed later page makes the whole answer malformed.

<!-- fr:journal kind=finding scope=plan id=p1b-r1-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1b-r1 -->
### p1b-r1-resolved · finding [fixed] · resolves p1b-r1: The scenario only calls verify_ci: no deliver resolve, publication recovery, admission, lapse of a relying witness, failed read or R10 log, so two of the three acceptance rows are not walked (phase 1)

754c80cf6e. Fix check round 1: The scenario now walks: - `deliver` resolves, an interrupted publication and its recovery; - each weakened fact, and an outage, against the recorded witness; - the driver holding, building and landing the batch; - the R10 log and the standalone case.

<!-- fr:journal kind=finding scope=plan id=p1b-r2-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1b-r2 -->
### p1b-r2-resolved · finding [fixed] · resolves p1b-r2: No test runs a real driver pass for R7; the snapshot wiring of _enforcement_reads and a hold-then-land sequence are untested (phase 1)

4ab15928d4. Fix check round 1: A real drive pass is tested through held, built, unread, lapsed and landed. A second test shows that non-relying batches never trigger a rules read.

<!-- fr:journal kind=finding scope=plan id=p1b-r3-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1b-r3 -->
### p1b-r3-resolved · finding [fixed] · resolves p1b-r3: The unread-train test cannot detect a landing: no green slots, and it excludes a non-existent action kind "queue-end" (phase 1)

4ab15928d4. Fix check round 1: The test uses green slots and asserts that the warning is the only action. The same snapshot does land when enforcement is proven.

<!-- fr:journal kind=finding scope=plan id=p1b-r4-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1b-r4 -->
### p1b-r4-resolved · finding [fixed] · resolves p1b-r4: An unparseable deliver witness containing landing=queue reads as queue_evidence=False, so the batch is admitted unproven (phase 1)

4ab15928d4. Fix check round 1: A witness this fr cannot parse now counts as relying on the queue.

<!-- fr:journal kind=finding scope=plan id=p1b-r5-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1b-r5 -->
### p1b-r5-resolved · finding [fixed] · resolves p1b-r5: read_enforcement reports a GitError as lapsed (ending the train) and lets UnsupportedForgeOperation escape (phase 1)

4ab15928d4. Fix check round 1: A git failure anywhere in the cause chain is `unread`. An unsupported forge operation is `lapsed`.

<!-- fr:journal kind=finding scope=plan id=p1b-r6-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1b-r6 -->
### p1b-r6-resolved · finding [fixed] · resolves p1b-r6: A train waiting on an unreadable enforcement answer warns once and never becomes a Need, so a lasting failure blocks the queue silently (phase 1)

4ab15928d4. Fix check round 1: The driver remembers when the answer first became unreadable, and raises a Need after `stall_hours`. The driver's own board gets the same time.

<!-- fr:journal kind=finding scope=plan id=p1b-r7-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1b-r7 -->
### p1b-r7-resolved · finding [fixed] · resolves p1b-r7: The merge-target guidance claims the queue tests the landing even under queue.ci none, and gives no route to fresh proof under the current-base rule (phase 1)

fd006c0302. Fix check round 1: The brief no longer promises queue proof. The guidance names the route to fresh proof and how to reopen `deliver`.

<!-- fr:journal kind=finding scope=plan id=p1b-r8-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1b-r8 -->
### p1b-r8-resolved · finding [fixed] · resolves p1b-r8: The queue line drops the "relies on the merge queue" context, and the board colours an operator-owned lapse as only waiting (phase 1)

4ab15928d4. Fix check round 1: The queue line says the evidence relies on the merge queue. A lapse gets the operator's colour, and an unread answer keeps the waiting one.

<!-- fr:journal kind=finding scope=plan id=p1b-r9-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=fixed resolves=p1b-r9 -->
### p1b-r9-resolved · finding [fixed] · resolves p1b-r9: test_commit_checks compares check_run_id with itself, so a wrong id would pass (phase 1)

fa472b0a9b. Fix check round 1: The test pins `113374481054`, which matches the captured `ci-ok` check run.

<!-- fr:journal kind=finding scope=plan id=f-repo-enforced-today-resolved created=2026-12-30T03:49:28+00:00 phase=1 state=refuted resolves=f-repo-enforced-today -->
### f-repo-enforced-today-resolved · finding [refuted] · resolves f-repo-enforced-today: this repo already satisfies R1's forge facts (phase 1)

An observation, not a defect: this repo's rulesets already meet R1. Nothing is owed.

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · A recorded witness's merge field reaches `git fetch` unvalidated (`_commit_of`, ci_evidence.py:869), so a crafted run cursor can overwrite local refs or, with a local-path origin, run a command

## l-security-r1 (high, in): a recorded witness's merge field reaches `git fetch` unvalidated

**Where**
- The sink is `_commit_of` in `packages/fr/src/fr/run/ci_evidence.py:869-887`. It runs `git fetch --quiet --no-tags --no-write-fetch-head origin <sha>`, then `git show … <sha>`.
- `base_stands` (`:837`) calls it with `recorded.merge`. `_tested_merge` does the same through `_ran_on`.
- `parse_witness` (`run/witness.py`) accepts any text for `proof=`. Only the notice path checks `_FULL_SHA` (`:1249`).

**Failing input**

I put a crafted `;landing=queue;proof=<X>.abc` witness, with a correct head, base and tree, in a phase unit. I then called `reuse_tests_witness("deliver", …)`, which is the ordinary `tests: reuse` path:

| `<X>` | Result |
|---|---|
| `+refs/heads/feat/batch-2026-12-x:refs/heads/main` | Local `main` was force-moved to the feature head. |
| `+refs/heads/feat/batch-2026-12-x:refs/remotes/origin/main` | `origin/main` was overwritten. |
| `+refs/heads/feat/batch-2026-12-x:refs/tags/v9` | A tag was created. |
| `--prune` | A remote-tracking ref was deleted. |
| `--upload-pack=touch${IFS}PWNED #` | The command ran on this machine and created `PWNED`. |

fr refuses the witness each time, but only after the side effect.

**Why it matters**
- The witness comes from the committed run cursor, on the `fr` branch or the PR branch. Anyone who can push there can write it.
- Another operator who resumes or recovers that run triggers the effect. Publication recovery reaches the same sink through `proof_recovery._check` and `verify_ci(recovery=…)`; I read that path but did not run it.
- The ref overwrites use an ordinary refspec, so they do not depend on the remote type. [INFERENCE] The local command execution needs a local-path origin: over ssh the command goes to the server, and https ignores the option.
- Before this change the field was only compared as text.

**Fix**
- Refuse anything that fails `_FULL_SHA.fullmatch` at the top of `_commit_of`, before any git call. That one check covers every caller.
- Add a test for a refspec and an option value that asserts refs are unchanged. Rejecting a non-SHA merge in `parse_witness` is a sensible second layer.

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · `board_reads._enforcement` stores `read_enforcement`'s raw error text and `clone.why` without `clean`, so home paths, control characters or a credential in a forge error can reach a published board

## l-security-r2 (low, in): the enforcement reason reaches the board uncleaned

**Where**
- `_enforcement` in `packages/fr/src/fr/triage/board_reads.py:232-260`. It cleans only an exception that escapes.
- `read_enforcement` catches the expected failures itself and returns raw `str(exc)`, which is stored as it is. `clone.why` is also stored uncleaned.

**Failing input**
- A missing clone gave `why="its default branch could not be read: cannot tell /Users/idermitzakis/no-such-clone's default branch …"`.
- A synthetic `GhError` containing an escape sequence and `https://u:ghp_…@github.com/o/r` came back unchanged. `clean()` masks the token, the home path and the escape sequence.

**Why it matters**
- `BoardReads` promises "Every text is clean", and `clean` exists so text is "safe to print and to publish".
- This reason goes into the card's verdict. The verdict is HTML-escaped but not redacted, so a published board can show local paths and, if a forge error repeats one, a credential.
- git's own stderr already has URL credentials masked, which limits the credential case.

**Fix**
- Pass every `why` through `clean` in `_enforcement`.
- Use `safe_reason` on the exception text in `read_enforcement`, which also covers the driver's `held` and `queue-need` lines.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · enforcement_since is wiped by any pass that carries or skips the repo, so in a paced driver a train stuck on an unreadable enforcement answer never raises its Need

**l-errors-r1 (medium-high): the Need for a train stuck on an unreadable enforcement answer is lost in a paced driver.**
- **Where:** `triage/wave_driver_queue.py:621`. `_told.enforcement_since` is rebuilt from this pass's answers only.
- **What fails:** `snapshot` leaves carried and skipped repos out of `queue` (`wave_driver_snapshot.py:155-158`). A pass that carries the repo, or whose collect failed on it, therefore wipes the start time.
- **Why it is routine:** the pacer retries a repo for only `QUEUE_TRIES = 10` passes, then carries it until the full pass. The default `stall_hours` is 4.
- **Probe:** unread at 0 h, a pass without the repo at 1 h, unread at 5 h. `since` came back as 5 h, not 0 h.
- **Why it matters:** the fix for p1b-r6 does not hold here. The operator gets one warning, then the repo's queue stays blocked in silence. The approval reads avoid this: `_tell` keeps the memory of repos the pass did not read.
- **Fix:** keep the old entry for every repo in `skip`. The "collect did not read it this pass" branch cannot be reached from `snapshot` for the same reason. Test the unread, carried, unread sequence.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · The worker takes a git timeout while reading the queue or gate configuration as a disproved fact and falls back to the current-base refusal, instead of staying pending (exit 75) as the driver does

**l-errors-r2 (medium): a git timeout while the worker reads the configuration counts as a disproved fact.**
- **Where:** `run/ci_evidence.py:1015` (`_queue_config`) and `:931` (`queue_rule`).
- **What fails:** `read_at_default` wraps `GitUnavailableError` in a plain `SettingsError`, which `_queue_config` returns as a reason. The gate-set check looks only one cause deep, so the same wrapping gets past it too.
- **Probe:** with `main` advanced and `git show` timing out, `verify_ci` refused: "base origin/main changed or disappeared; fetch and recheck (… `.fr/triage.yaml` cannot be trusted: cannot read the settings: git show timed out after 30s)".
- **Why it matters:** R1 says a read that failed for now decides nothing and stays pending (exit 75). The driver already treats this case as `unread`, because `read_enforcement` walks the whole cause chain. §A of the spec calls "any other `SettingsError`" a reason, so its wording needs the same exception.
- **Fix:** use one shared cause-chain test in both worker places.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · The refusal for a gate with no notice always blames a later merge ref and advises re-running CI, which keeps the run's created_at and so is refused again

**l-errors-r3 (medium): the refusal for a gate with no notice names the wrong cause and a remedy that cannot work.**
- **Where:** `run/ci_evidence.py:1196-1205`.
- **What fails:** every failure to match gets the text "PR #7's merge ref was written after it ran … or re-run CI".
- **Probes:** I got that same text with no merge ref at all, with a `push` run, and with a run listing two PRs.
- **Why it matters:** the check uses the Actions run's `created_at`, which a re-run keeps. A worker who re-runs CI is refused again each time. This feature's own docs say re-running the old run does not help.
- **Fix:** name the condition that failed: no merge ref, not this PR's `pull_request` run, a commit status, or a ref written later. Replace "re-run CI" with "start a new pull-request run".

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · A non-JSON reply to the branch rules or ruleset read escapes as JSONDecodeError: a worker traceback and a failed driver pass, not R1's named malformed reason

**l-errors-r4 (medium-low): a reply that is not JSON escapes as a traceback, and in the driver it fails the whole pass.**
- **Where:** `queue_enforcement.py:62-72` and `:167-174`; callers `run/ci_evidence.py:936` and `triage/queue_exec.py`, `read_enforcement`.
- **What fails:** `_api` calls `json.loads`, and nothing here catches `ValueError`.
- **Probe:** a `JSONDecodeError` from `ruleset` or `branch_rules` escaped both `verify_ci` and `read_enforcement`.
- **Why it matters:** R1 lists a malformed answer as a named reason. `config/protection.py:361` already handles this exact failure for the same rules route.
- **Fix:** catch `ValueError` on both reads and return the malformed-answer text.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · A failed enforcement read during publication recovery exits 75 without naming the pending boundary or the command to retry, and revalidate's docstring still says an outage is never pending

**l-errors-r5 (low): a failed enforcement read during publication recovery says neither what is pending nor what to run.**
- **Where:** `run/ci_evidence.py:99-101`, reached through `run/proof_recovery.py:46`.
- **What fails:** `reconcile` does not catch `CiPending`, so `run_lock.py:76` prints only "cannot tell now whether the merge queue is enforced: …" and exits 75. A refusal on the same path names the boundary and says `fr run advance <run>` publishes it. `CiPending` itself at least says "resolve again".
- **Also:** `revalidate`'s docstring still says an outage is never pending.
- **Fix:** on this path, add the boundary and the `fr run advance` command, and correct the docstring.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · Log-proof recovery discards the specific reason base_stands returns and prints one generic refusal for a rewritten target, a changed merge base and a malformed log

**l-errors-r6 (low): log recovery discards the reason it just worked out.**
- **Where:** `run/proof_recovery.py:42`.
- **What fails:** `base_stands` returns a specific reason, such as "base X is no longer in the target's history at Y". It is used only as true or false, and the message is always "the returned suite proof is invalid or its base changed". A rewritten `main`, a different merge base and a malformed log all read the same.
- **Why it matters:** the CI path and log reuse both print the reason.
- **Fix:** check the log form separately, and put the `base_stands` text in the refusal.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · A quiet repo whose fr-config lost its protection is held with "no queue: block", so the operator is sent to the wrong fix

**l-errors-r7 (low): a quiet repo whose configuration branch lost its protection is told it has no `queue:` block.**
- **Where:** `queue_enforcement.py:99-100`, through `config_lapse`.
- **What fails:** collect drops the guarded `queue` key when `fr-config` is not protected (`collect.py`, `_guarded`). The driver then holds the batch with "the repo's .fr/triage.yaml has no `queue:` block" and tells the operator to "restore the rule the reason names".
- **Why it matters:** the block is in the file, and the rule to restore is the protection on `fr-config`. The worker's own read names that correctly.
- **Fix:** have the driver's reason cover both cases: absent, or ignored because the configuration branch is not protected.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · _is_ancestor reads a git error (exit 128) as "not an ancestor", so the refusal claims the target was rewritten and drops git's error

**l-errors-r8 (low): a git error in the ancestry check is reported as a rewritten target.**
- **Where:** `run/ci_evidence.py:862-866`, `_is_ancestor`.
- **What fails:** any non-zero exit counts as "not an ancestor". Git uses 1 for that answer and 128 for an error.
- **Probe:** an injected exit 128 gave "the target was rewritten, or the merge is not onto it", and git's own error text was lost.
- **Fix:** treat only 1 as "no", and refuse with git's stderr otherwise, as `isolation/landing.py:633-641` does.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · No test or scenario serves ci-ok's real pair of notices, so dropping the fr-tested-merge title or level filter passes though it would refuse every batch PR here

**l-tests-r1 (in): no test serves the two notices `ci-ok` really prints.**
- **Where:** `run/ci_evidence.py:1240`, the title filter in `_notice_of`.
- **Gap:** `ci_lane.py record` always prints `ci-lane` beside `fr-tested-merge`. `World.notice` (`test_queue_ci_evidence.py:87`) and the scenario's fake (`bin/gh:64`) serve only the second.
- **Survived:** removing the title filter, and separately the `notice` level filter.
- **Why it matters:** without the title filter, every batch PR here would be refused with "2 fr-tested-merge notices", and nothing in the suite would catch it.
- **Fix:** have both fakes serve the captured `ci-lane` annotation as well, and add a same-title annotation at another level that must be ignored.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · Under the queue rule no test refuses a gate run of another PR, event or base, or a notice whose run predates its merge commit; removing the binding check passes

**l-tests-r2 (in): nothing tests that the gate's run belongs to this PR under the queue rule.**
- **Where:** `run/ci_evidence.py:1186` (notice) and `:1272` (live or recorded merge).
- **Gap:** the cases for a `push` run, another PR's run, two PRs or another base exist only for the current-base rule, in `test_solo_ci.py`. For a notice, a run older than its merge commit is untested too.
- **Survived:** dropping the whole check on the notice path, and reducing it to a time comparison on the other path.
- **Why it matters:** R3 and R5 depend on this binding. Another PR's green run could pass as proof.
- **Fix:** repeat that parametrized list under the queue rule, with and without a notice.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · The driver's failed-read routes are untested: answering proven when the clone cannot be fetched, ignoring skipped repos, or never re-reading an unread repo all pass

**l-tests-r3 (in): the driver's failed-read routes are untested where the driver decides.**
- **Where:** `triage/wave_driver_queue.py:614` and `:619`, and `wave_driver_snapshot.py:288`.
- **Survived:**
  - Answering `proven` when the clone cannot be fetched. That admits a relying batch without proof, against R7.
  - Passing no skipped repos from the snapshot.
  - Not queuing an unread repo for another read.
- **Gap:** the fake `_Driver` has `_queue_again`, but no test asserts on it, and its `_fetched_reader` never fails.
- **Fix:** add a case where `_fetched_reader` raises `GitError`, assert on `_queue_again`, and add a drive pass where collect skipped the repo.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · The old-facts tests only use batch_prs; not marking cursors under issues[].prs, which the queue reads first, passes and would admit an unproven batch

**l-tests-r4 (in): the old-facts test misses the place a batch PR is usually found.**
- **Where:** `triage/model.py:1180`; the tests are at `test_queue_evidence_admission.py:111` and `:529`.
- **Gap:** both tests put the PR only in `batch_prs`. `_branch_prs` looks at the member issues' `prs` first, and the first match wins.
- **Survived:** skipping the issues' `prs`.
- **Why it matters:** a schema-27 file with a PR linked to its issue would then read `queue_evidence` as False, and the batch would be admitted unproven.
- **Fix:** put the PR under `issues[].prs` as well, and assert the hold through `pr_open_queue`.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · No test has two strict rulesets for a gate, so ignoring a bypass actor on the second supplying ruleset passes

**l-tests-r5 (in): no test shows a bypass on a second strict ruleset being caught.**
- **Where:** `queue_enforcement.py:154`.
- **Gap:** the journal decides that every supplying ruleset must have an empty bypass list. The only test with two rules for one gate (`test_queue_enforcement.py:267`) makes the second one non-strict.
- **Survived:** counting only the first strict ruleset per gate.
- **Fix:** add a second strict ruleset for `ci-ok` with a bypass actor, and expect a lapse that names it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · No test shows the board a proven or forge-lapsed answer; making every live board read unread, or dropping the answer in drive_snapshot, passes

**l-tests-r6 (in): the board is never shown a proven or forge-lapsed answer.**
- **Where:** `triage/board_reads.py:255` and `triage/views.py:302`.
- **Gap:** the board tests cover only "no clone" and "no `queue:` block".
- **Survived:** making every live board read `unread`, and dropping the answer in `drive_snapshot`.
- **Why it matters:** the board could show a mergeable batch as held forever while the driver lands it.
- **Fix:** read the board with a real clone and the captured rulesets. Assert `proven` gives `merges-next`, and a bypass gives `queue-unproven` on the card.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-tests-r7 · finding [open] (reviewer: in scope) · No test makes a recorded landing=queue log fall for a rewritten target or wrong base; base_stands accepting every queue log passes

**l-tests-r7 (in): no test makes a recorded queue log fall.**
- **Where:** `run/ci_evidence.py:837-855`, the log branch of `base_stands`.
- **Survived:** returning "still stands" for every queue log.
- **Gap:** the existing tests cover a log surviving an advance or falling on a lapse. None covers a rewritten target or a wrong recorded base (R5, R10).
- **Also seen:** a target rewritten to unrelated history is refused, but the message is only "`git merge-base HEAD …` failed: 1".
- **Fix:** test reuse and recovery of a log after a rewritten target and with a forged base, and assert the reason given.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-tests-r8 · finding [open] (reviewer: in scope) · A failed target fetch or default-branch ls-remote must be pending (75), but turning either into a refusal passes

**l-tests-r8 (in): two "pending" outcomes have no test.**
- **Where:** `run/ci_evidence.py:919` (target fetch) and `:1033` (`git ls-remote --symref`).
- **Survived:** turning either into a plain refusal.
- **Why it matters:** a network blip would then exit 2 instead of 75, which R1 forbids. The current tests fail only forge and configuration reads.
- **Fix:** make origin unreachable for each call in turn, and assert exit 75 with nothing recorded.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-tests-r9 · finding [open] (reviewer: in scope) · The PR body of a reused queue log is untested; dropping its tested base and the queue-proves-the-landing wording passes

**l-tests-r9 (in): the PR body for a reused queue log is untested.**
- **Where:** `record/pr_body.py:1654`.
- **Survived:** dropping the queue wording for reused witnesses.
- **Why it matters:** R6 requires the body to name the tested base and say the queue proves the landing. `tests: reuse` of a phase's log is an ordinary delivery.
- **Fix:** add a `reused:phase/1:<queue log>` case beside `test_the_pr_body_names_a_queue_logs_base`.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · The remedy "CI from a pull-request run started since the base moved" (workflow-shapes.md:236, AGENTS.md, 01-fr-goal, wave-driver, fr-goal skill, briefs, LAPSED_ACTION) is refused when GitHub still reports the old base, as in #2337, because _gate_proof (ci_evidence.py:1146) requires the reported base; workflow-shapes.md:209 wrongly says fr never reads it

**l-docs-accuracy-r1 (medium-high, `in`): the "CI since the base moved" remedy is not enough under the current-base rule, and one sentence about reported bases is false.**
- **Where the remedy appears:**
  - `docs/reference/workflow-shapes.md:236`
  - `AGENTS.md:933-934`
  - `docs/explainers/01-fr-goal.md:1370-1372`
  - `docs/explainers/fr-wave-driver.md:804-805`
  - `plugins/super-fr/skills/fr-goal/SKILL.md:114` and its Hermes and OpenCode mirrors
  - `MERGE_TARGET_SENTENCE` (`settle/managed.py:19-26`), which goes into the driver's briefs
  - `LAPSED_ACTION` (`triage/readiness.py:428-433`), which the board and `fr triage batch merge` print
- **What the page also says:** `workflow-shapes.md:209-210` states, for both contracts, that fr reads the tested base "never from the base the forge reports".
- **What the code does:** the current-base path refuses unless the forge-reported base equals the tip (`_gate_proof`, `run/ci_evidence.py:1146`). It never reads the `fr-tested-merge` notice.
- **Failing input:** issue #2337 itself.
  - Run 52591775556 started at 19:01, after `main` moved at 18:47. Its merge ref was on the new tip, but GitHub still reported the old base.
  - I ran a throwaway test of that shape: a new run, a correct merge parent and a stale `base_sha`. `verify_ci` raised `CiEvidenceRefused`.
- **Why it matters:** a worker who pushes a commit to get a newer run spends a full CI cycle and is refused again. The same text tells it not to merge `main`.
- **What does work:**
  - A full-suite log works, because it does not depend on the forge's reported base.
  - Closing and reopening the PR appears to work. PR #1038 was reopened with no new push, and its base became the tip of that moment. That is one observation, not a documented guarantee.
- **Fix:**
  - Say the run must also report the new base, and that a new push alone may not refresh it.
  - Lead with the full-suite log. In the short texts, name close-and-reopen instead of "a run started since".
  - Limit line 209 to queue-verified delivery.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · workflow-shapes.md:203-221 and merge-protection.md:71-73 say a false fact keeps the current-base rule and omit that a lapse refuses an already recorded landing=queue proof on reuse or recovery and holds a delivered batch

**l-docs-accuracy-r2 (medium, `in`): the reference page does not say what happens when enforcement lapses after the proof was recorded, and implies the wrong answer.**
- **Where:** `workflow-shapes.md:203-206` lists what makes the evidence fall, and a lapse is missing. Lines 220-221 say a false or hidden fact "keeps the current-base contract". `docs/merge-protection.md:71-73` says the same.
- **What the code does:** that holds only for fresh proof. A recorded `landing=queue` proof is refused on reuse or recovery (`ci_evidence.py:1385` for CI, `:991` for a log). A delivered batch is held.
- **Failing input:** someone adds a bypass actor after delivery. The page suggests a fallback to the other rule. In fact the proof is refused, even if `main` never moved.
- **Fix:** add "or the forge stops enforcing the queue" to the list. State that a recorded proof does not switch contracts and `deliver` must be redone. Add half a sentence to `merge-protection.md`.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · workflow-shapes.md:195-201 lists all conditions for queue-verified delivery but omits that under quiet and stealth the queue: block counts only from a protected (or, under quiet, owner-granted) configuration branch, and does not say where the block lives

**l-docs-accuracy-r3 (low-medium, `in`): the list of conditions omits the trust requirement on the configuration branch.**
- **Where:** `workflow-shapes.md:195-201` says fr "reads all of these as true now" and names "the repo's `queue:` block". It gives neither the file nor its location.
- **What the code does:** `_queue_config` uses `read_checked` (`config/protection.py:640-669`). Under quiet and stealth, that needs an enforced pull-request rule on the configuration branch. Quiet also accepts a current owner grant. Otherwise the current-base rule stays.
- **Failing input:** a quiet repo with perfect rulesets on `main` and an unprotected `fr-config` meets every listed condition, yet does not get queue-verified delivery.
- **Why it matters:** the driver serves only quiet and stealth repos, so this is the normal setup. It is also the placement gap your lens asks about.
- **Fix:** name `.fr/triage.yaml` in the configuration space, which is `fr-config` under quiet. Add the protection-or-grant condition and link to the grant section.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-docs-accuracy-r4 · finding [open] (reviewer: in scope) · fr-wave-driver.md:310-312 and AGENTS.md:484-486 still give the closed single admission rule without the new queue-unproven condition, contradicting fr-wave-driver.md:792 and readiness._admission

**l-docs-accuracy-r4 (low, `in`): two statements of the queue's single admission rule are now incomplete.**
- **Where:** `fr-wave-driver.md:310-312` says both kinds of entry enter "under one rule: open, approved at its head, its own checks green, no conflict, and no `gate:ops-pre` still open". `AGENTS.md:484-486` gives the same closed list.
- **What the code does:** `_admission` now also requires `not queue_unproven(...)` (`triage/readiness.py:221-225`). Line 792 of the same driver page says so too.
- **Failing input:** a delivered, approved, green batch with an unread ruleset meets the rule at line 310 but is held.
- **Fix:** add the condition for batches in both places, or point to the section "When does it merge, and what does it refuse?".

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5 created=2026-12-30T05:02:38+00:00 state=open review_scope=in -->
### l-docs-accuracy-r5 · finding [open] (reviewer: in scope) · workflow-shapes.md:240-242, fr-wave-driver.md:803-805 and LAPSED_ACTION say reshape --reopen-debug reopens deliver, but it resets the declaration and the independent review too, as workflow-shapes.md:134-136 says

**l-docs-accuracy-r5 (low, `in`): the debug command reopens more than `deliver`.**
- **Where:** `workflow-shapes.md:240-242` says a delivered run "needs its `deliver` step reopened first" and gives `fr run reshape <run-id> --reopen-debug --yes` for debug runs. `fr-wave-driver.md:803-805` and `LAPSED_ACTION` say the same.
- **What the code does:** `_transition` (`run/reshape.py`) resets all three steps to pending and puts the cursor on `debug`. Lines 134-136 of the reference page say this correctly, so the page contradicts itself.
- **Failing input:** a debug session runs the command, tries to resolve `deliver`, and finds the declaration and an independent review owed first.
- **Fix:** add "this also reopens the declaration and the review, so review it again before you deliver". `queue_handback.renewal` already uses similar words.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9 created=2026-12-30T05:02:38+00:00 state=open review_scope=out -->
### l-errors-r9 · finding [open] (reviewer: out of scope) · In a repo with no declared gate_checks and an unmoved base, a required-checks reply that is not JSON still ends `tests: ci` in a JSONDecodeError traceback: queue_rule names it, then verify_ci's second gate_set() reads it again unguarded (_gate_names, ci_evidence.py:621), as it did before this feature

**l-errors-r9 (low, `out`): a malformed required-checks reply can still end in a traceback for the worker.**
- **When:** the repo declares no `gate_checks`, its base has not moved, and the forge's reply is not JSON.
- **What happens:** `queue_rule` catches the error and names the reason. `verify_ci` then falls back to the current-base rule and calls `gate_set()` again, because the list is still empty. That second `required_check_names` read raises `JSONDecodeError`, which `ci_tests_witness` does not catch.
- **Why `out`:** the current-base rule made the same unguarded read before this feature (`ebbf5e5f4a`, `ci_evidence.py:942`).
- **Fix:** catch `ValueError` in `_gate_names` and raise `CiEvidenceRefused` with the malformed-answer text.

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-30T05:02:38+00:00 -->
### lens-review-1 · review · Four lens reviewers raised 24 findings, all in scope and fixed; the fix check raised one out of scope

Security, errors, tests and docs-accuracy, each by a fresh reviewer over ebbf5e5f4a..754c80cf6e. Fixes run to a9b0896e12. LensFixCheck1 answered every finding fixed and raised l-errors-r9, which predates this change. The checker ran no tests.

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: A recorded witness's merge field reaches `git fetch` unvalidated (`_commit_of`, ci_evidence.py:869), so a crafted run cursor can overwrite local refs or, with a local-path origin, run a command

Fixed in 74a50898bf; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: `board_reads._enforcement` stores `read_enforcement`'s raw error text and `clone.why` without `clean`, so home paths, control characters or a credential in a forge error can reach a published board

Fixed in 14d091918b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: enforcement_since is wiped by any pass that carries or skips the repo, so in a paced driver a train stuck on an unreadable enforcement answer never raises its Need

Fixed in 14d091918b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: The worker takes a git timeout while reading the queue or gate configuration as a disproved fact and falls back to the current-base refusal, instead of staying pending (exit 75) as the driver does

Fixed in b5e34b7c6b and 5673d87d69; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: The refusal for a gate with no notice always blames a later merge ref and advises re-running CI, which keeps the run's created_at and so is refused again

Fixed in b5e34b7c6b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: A non-JSON reply to the branch rules or ruleset read escapes as JSONDecodeError: a worker traceback and a failed driver pass, not R1's named malformed reason

Fixed in b5e34b7c6b, 5673d87d69 and a9b0896e12; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: A failed enforcement read during publication recovery exits 75 without naming the pending boundary or the command to retry, and revalidate's docstring still says an outage is never pending

Fixed in b5e34b7c6b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: Log-proof recovery discards the specific reason base_stands returns and prints one generic refusal for a rewritten target, a changed merge base and a malformed log

Fixed in b5e34b7c6b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: A quiet repo whose fr-config lost its protection is held with "no queue: block", so the operator is sent to the wrong fix

Fixed in 275c6bf62d; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: _is_ancestor reads a git error (exit 128) as "not an ancestor", so the refusal claims the target was rewritten and drops git's error

Fixed in b5e34b7c6b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: No test or scenario serves ci-ok's real pair of notices, so dropping the fr-tested-merge title or level filter passes though it would refuse every batch PR here

Fixed in b5e34b7c6b and ce5902f74e; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: Under the queue rule no test refuses a gate run of another PR, event or base, or a notice whose run predates its merge commit; removing the binding check passes

Fixed in b5e34b7c6b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: The driver's failed-read routes are untested: answering proven when the clone cannot be fetched, ignoring skipped repos, or never re-reading an unread repo all pass

Fixed in 14d091918b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: The old-facts tests only use batch_prs; not marking cursors under issues[].prs, which the queue reads first, passes and would admit an unproven batch

Fixed in 14d091918b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: No test has two strict rulesets for a gate, so ignoring a bypass actor on the second supplying ruleset passes

Fixed in b5e34b7c6b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: No test shows the board a proven or forge-lapsed answer; making every live board read unread, or dropping the answer in drive_snapshot, passes

Fixed in 14d091918b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r7-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-tests-r7 -->
### l-tests-r7-resolved · finding [fixed] · resolves l-tests-r7: No test makes a recorded landing=queue log fall for a rewritten target or wrong base; base_stands accepting every queue log passes

Fixed in b5e34b7c6b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r8-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-tests-r8 -->
### l-tests-r8-resolved · finding [fixed] · resolves l-tests-r8: A failed target fetch or default-branch ls-remote must be pending (75), but turning either into a refusal passes

Fixed in b5e34b7c6b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-tests-r9-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-tests-r9 -->
### l-tests-r9-resolved · finding [fixed] · resolves l-tests-r9: The PR body of a reused queue log is untested; dropping its tested base and the queue-proves-the-landing wording passes

Fixed in b5e34b7c6b; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: The remedy "CI from a pull-request run started since the base moved" (workflow-shapes.md:236, AGENTS.md, 01-fr-goal, wave-driver, fr-goal skill, briefs, LAPSED_ACTION) is refused when GitHub still reports the old base, as in #2337, because _gate_proof (ci_evidence.py:1146) requires the reported base; workflow-shapes.md:209 wrongly says fr never reads it

Fixed in 909fce8f5a; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: workflow-shapes.md:203-221 and merge-protection.md:71-73 say a false fact keeps the current-base rule and omit that a lapse refuses an already recorded landing=queue proof on reuse or recovery and holds a delivered batch

Fixed in 909fce8f5a; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: workflow-shapes.md:195-201 lists all conditions for queue-verified delivery but omits that under quiet and stealth the queue: block counts only from a protected (or, under quiet, owner-granted) configuration branch, and does not say where the block lives

Fixed in 909fce8f5a; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r4-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-docs-accuracy-r4 -->
### l-docs-accuracy-r4-resolved · finding [fixed] · resolves l-docs-accuracy-r4: fr-wave-driver.md:310-312 and AGENTS.md:484-486 still give the closed single admission rule without the new queue-unproven condition, contradicting fr-wave-driver.md:792 and readiness._admission

Fixed in 909fce8f5a; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r5-resolved created=2026-12-30T05:02:38+00:00 state=fixed resolves=l-docs-accuracy-r5 -->
### l-docs-accuracy-r5-resolved · finding [fixed] · resolves l-docs-accuracy-r5: workflow-shapes.md:240-242, fr-wave-driver.md:803-805 and LAPSED_ACTION say reshape --reopen-debug reopens deliver, but it resets the declaration and the independent review too, as workflow-shapes.md:134-136 says

Fixed in 909fce8f5a; fix check round 1 (LensFixCheck1) answered fixed.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved created=2026-12-30T05:02:38+00:00 state=open resolves=l-errors-r9 out_of_scope=true -->
### l-errors-r9-resolved · finding [out-of-scope] · resolves l-errors-r9: In a repo with no declared gate_checks and an unmoved base, a required-checks reply that is not JSON still ends `tests: ci` in a JSONDecodeError traceback: queue_rule names it, then verify_ci's second gate_set() reads it again unguarded (_gate_names, ci_evidence.py:621), as it did before this feature

This change did not cause it: the current-base rule read required_check_names unguarded at ebbf5e5f4a (ci_evidence.py:942) too.

<!-- fr:journal kind=finding scope=plan id=l-errors-r9-resolved-2 created=2026-12-30T05:09:08+00:00 state=open resolves=l-errors-r9 tracked_by=https://github.com/derio-net/super-fr/issues/2348 -->
### l-errors-r9-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2348] · resolves l-errors-r9: In a repo with no declared gate_checks and an unmoved base, a required-checks reply that is not JSON still ends `tests: ci` in a JSONDecodeError traceback: queue_rule names it, then verify_ci's second gate_set() reads it again unguarded (_gate_names, ci_evidence.py:621), as it did before this feature

Filed at deliver as https://github.com/derio-net/super-fr/issues/2348.
