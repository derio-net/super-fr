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
