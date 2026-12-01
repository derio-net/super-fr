<!-- fr:journal-schema=4 -->
# Journal: 2026-11-30-batch-driver-resilience

<!-- fr:journal kind=discovery scope=spec id=brief-batch-driver-resilience created=2026-11-30T20:09:28+00:00 input=true -->
### brief-batch-driver-resilience · discovery · Operator brief: batch driver-resilience (super-fr#1835, super-fr#1837)

Batch `driver-resilience` of derio-net/super-fr, 2 issues, one PR, branch
`feat/batch-driver-resilience`. Batch title: Driver restarts on new code and re-runs
cancelled CI.

super-fr#1835 — triage: the host driver keeps stale code after post_merge installs main,
and loops on a newer judgements schema. `post_merge: install.sh --version main` moves the
installed code without moving the version, so the host driver keeps its start-up code
(`drift.plan_self_update` covers only the cloud driver on a release). A newer
`JUDGEMENTS_SCHEMA` on main (15, #1825) then fails every pass with `unsupported schema`,
and the lease cannot be released. Expected: after a post_merge that changed the installed
code (compare the installed package's tree or `fr --identity` before and after) the
driver re-executes itself; or a pass that reads a newer state schema exits with a distinct
code instead of retrying every interval. Releasing the lease should not depend on parsing
the judgements.

super-fr#1837 — triage: re-run a ci-ok that failed only on cancelled jobs once before
handing red CI back. `ci-ok` concludes failure when a needed job was cancelled (timeout,
lost runner); the driver reads that head as red and hands it back. Re-run the run's failed
jobs once per head first (`gh run rerun --failed` on the run that produced the head's
ci-ok, not a new push); only a second failure on the same head is red and handed back; a
real `failure` conclusion is handed back as today.

Delivery rules: draft PR once the spec is committed, with `Closes derio-net/super-fr#1835`
and `Closes derio-net/super-fr#1837`; no member issue as a phase tracking_issue; the wave
driver owns mergeability and CI (no `fr pr settle` loop); never add `approved-fr`.

<!-- fr:journal kind=decision scope=spec id=q1-code-change-detection created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q1-code-change-detection · decision · Restart trigger: content fingerprint of the installed fr package

Operator chose: hash the installed fr package's files (path + bytes) at driver start and after each post_merge; restart when the version, the package directory or the hash differs (spec R1-R3).

<!-- fr:journal kind=decision scope=spec id=q2-newer-state-schema created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q2-newer-state-schema · decision · Newer state schema: restart on new code, else stop as a refusal

Operator chose: a distinct NewerStateSchema error; restart when the installed code differs from the running code, else stop the loop as a refusal (exit 2) naming the upgrade (spec R4-R6).

<!-- fr:journal kind=decision scope=spec id=q3-lease-release created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q3-lease-release · decision · Lease release pushes only the lease removal

Operator chose: release pushes the last-pushed state tree minus lease.yaml as the same compare-and-swap; it carries no new bytes, so no privacy scan and no judgements parse; unpushed local state stays local (spec R7, R8).

<!-- fr:journal kind=decision scope=spec id=q4-rerun-scope created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q4-rerun-scope · decision · CI re-run scope: batch PRs and collected close-out PRs

Operator chose: every PR head the driver hands back red (batch PRs and collected close-out PRs); queue combination builds keep today's eject (spec R11, R14).

<!-- fr:journal kind=decision scope=spec id=q5-once-per-head created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q5-once-per-head · decision · Once per head: the forge's run_attempt

Operator chose: re-run only a run at attempt 1; the re-run makes it attempt 2, so the forge records it. No judgements event, no schema bump (spec R12).

<!-- fr:journal kind=decision scope=spec id=q6-verification created=2026-11-30T20:09:28+00:00 decided_by=operator -->
### q6-verification · decision · Verification: CI tests, no gate

Operator chose: every row proven by CI unit/integration tests; no Test Plan row, no tester gate (`strategy: none`, `gate: developer`).

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-11-30T20:09:28+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · The lease release pushes to a possibly public state repo without the privacy scan, by construction; the re-run is a new forge write

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-11-30T20:09:28+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Driver failure classification, restart and fallback paths change: every failure must end in a restart, a refusal or a said hand-back, never a silent loop

<!-- fr:journal kind=finding scope=spec id=sr-1 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-1 · finding [open] (reviewer: in scope) · NewerStateSchema is wrapped into a transient forge-read before classify sees it, so R5/R6 never fire on the main path

Each pass's collect wraps every TriageError into ForgeReadError (commands/triage_batch_cmd.py:2461-2464; save_queues :519-520); the loop turns it into TransientPassFailure(forge-read) (triage_drive_loop.py:302-313), which classify returns unchanged (drive_errors.py:138-139); `fail` sites become DriverRefusal(exit:<raiser>) (triage_cmd.py:110-115). The design's detection point misses the path the change exists for.

<!-- fr:journal kind=finding scope=spec id=sr-2 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-2 · finding [open] (reviewer: in scope) · The loop's restart check reads failure.original, but classify builds REFUSALS without an original

classify builds DriverRefusal(named, message, resume) with no original (drive_errors.py:146), so failure.original is None and the restart branch is never taken; the `once or not driver.yes` branch (triage_drive_loop.py:348-355) returns before refusal handling.

<!-- fr:journal kind=finding scope=spec id=sr-3 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-3 · finding [open] (reviewer: in scope) · triage/code_identity.py would import subprocess, which the declared-commands tripwire refuses outside gitseam.py

tests/unit/test_tripwire_declared_commands.py:37 fails any fr/triage module but gitseam.py importing subprocess.

<!-- fr:journal kind=finding scope=spec id=sr-4 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-4 · finding [open] (reviewer: in scope) · R8's no-scan safety holds only for a compare-and-swap onto the live tip; copying push_state's recreate fallback breaks it, and the pushed lease may not be ours

push_state recreates a missing ref (state_ref.py:381-388); lease.release checks only the local lease (lease.py:238-239), while expected_old may be a tip whose lease is another holder's; a base without lease.yaml would allow an identical-tree commit.

<!-- fr:journal kind=finding scope=spec id=sr-5 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-5 · finding [open] (reviewer: in scope) · A SIGTERM mid-pass now leaves that pass's events local while the remote shows the scope free, and nothing says so

Release no longer pushes the local state (q3); a stop mid-pass leaves the pass's events unpushed (triage_drive_loop.py:585-592).

<!-- fr:journal kind=finding scope=spec id=sr-6 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-6 · finding [open] (reviewer: in scope) · R7 says no state file but the lease is parsed, but release_now (mirroring push_now) parses scope-durable.yaml

push_now reads load_durable (triage_cmd.py:346), which validates scope-durable.yaml and raises on a newer key (scope_config.py:126-130).

<!-- fr:journal kind=finding scope=spec id=sr-7 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-7 · finding [open] (reviewer: in scope) · The pass after a re-run can hand the head back before attempt 2 finishes, and R13 re-reads commit_checks every pass for a waiting head

After rerun-failed-jobs the run is attempt 2 and unfinished, so the rule returns nothing and a stale rollup reads red; the read was bounded only by 'not handed back'; UnsupportedForgeOperation is a REFUSAL class (drive_errors.py:118).

<!-- fr:journal kind=finding scope=spec id=sr-8 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-8 · finding [open] (reviewer: in scope) · R10 re-runs any pull_request workflow, while fr's existing re-run rule admits only ci.yml's pull_request runs

fr.ci_request._rerunnable admits only a pull_request run of .github/workflows/ci.yml (ci_request.py:173-175, review p3-r5).

<!-- fr:journal kind=finding scope=spec id=sr-9 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-9 · finding [open] (reviewer: in scope) · The Design shape and code references miss several touched names, and the restart wording breaks for R5 and labels

ActionKind/Action.runs and kanban's phrase map (batch_drive_types.py, kanban.py:142-143) were missing; release_now and ci_request reuse absent from the shape; the exec lives in _run_driver (triage_drive_loop.py:560-620); the restart line was wrong for an R5 restart; start_code was set only by one builder; the Background said 'for ever' though current code stops after MAX_FAILED_PASSES.

<!-- fr:journal kind=finding scope=spec id=sr-10 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-10 · finding [open] (reviewer: in scope) · Several touched modules are at their line caps; the spec does not say where the new code goes

triage_batch_cmd.py 20 lines under its budget; wave_driver_execute.py 943/1000 (tests/unit/test_tripwire_module_budget.py, test_triage_driver_layering.py).

<!-- fr:journal kind=finding scope=spec id=sr-11 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-11 · finding [open] (reviewer: in scope) · R4 covers 'a triage state file', but only _check_schema (facts, judgements) changes

Origins and export records have their own refusals (origins.py:312, state_sync.py:403, batch.py:570).

<!-- fr:journal kind=finding scope=spec id=sr-12 created=2026-11-30T20:21:05+00:00 state=open review_scope=in -->
### sr-12 · finding [open] (reviewer: in scope) · No docs page update is planned, but covered pages describe the changed driver behaviour

docs/explainers/fr-wave-driver.md covers wave_driver*.py and batch_drive*.py; fr-triage.md covers triage/**.

<!-- fr:journal kind=review scope=spec id=spec-review-1 created=2026-11-30T20:21:05+00:00 -->
### spec-review-1 · review · independent spec review: 12 findings

fr-spec-reviewer checked the spec against q1-q6 (each honoured) and the code (file:line per name). Findings sr-1..sr-12, all in scope; each fixed in the spec.

<!-- fr:journal kind=finding scope=spec id=sr-1-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-1 -->
### sr-1-resolved · finding [fixed] · resolves sr-1: NewerStateSchema is wrapped into a transient forge-read before classify sees it, so R5/R6 never fire on the main path

R5 now finds the error wherever it ends a pass (cause/context chain, a classified failure's original); design adds drive_errors.newer_schema(exc), called FIRST in classify; the verification row tests a pass whose collect raises it.

<!-- fr:journal kind=finding scope=spec id=sr-2-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-2 -->
### sr-2-resolved · finding [fixed] · resolves sr-2: The loop's restart check reads failure.original, but classify builds REFUSALS without an original

The loop keys on failure.cause == 'state:newer-schema'; DriverRefusal gains an optional original; the check sits in the looping branch only, before the `_stop` at triage_drive_loop.py:365.

<!-- fr:journal kind=finding scope=spec id=sr-3-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-3 -->
### sr-3-resolved · finding [fixed] · resolves sr-3: triage/code_identity.py would import subprocess, which the declared-commands tripwire refuses outside gitseam.py

code_identity.py stays pure (fingerprint, running, parse_identity, changed); the child process lives in binary_identity.installed_identity with safe_fr_env(), a 30 s timeout, and None on a non-zero exit, timeout, OSError or unparseable output (R2).

<!-- fr:journal kind=finding scope=spec id=sr-4-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-4 -->
### sr-4-resolved · finding [fixed] · resolves sr-4: R8's no-scan safety holds only for a compare-and-swap onto the live tip; copying push_state's recreate fallback breaks it, and the pushed lease may not be ours

R8 now: CAS once onto the base, never recreate; remove lease.yaml only when the base's blob names this holder; no base lease or another holder's → push nothing.

<!-- fr:journal kind=finding scope=spec id=sr-5-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-5 -->
### sr-5-resolved · finding [fixed] · resolves sr-5: A SIGTERM mid-pass now leaves that pass's events local while the remote shows the scope free, and nothing says so

Kept q3's design; new R9: when the state directory holds changes its last push did not carry, the stop says local state was not pushed and names `fr triage state push`.

<!-- fr:journal kind=finding scope=spec id=sr-6-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-6 -->
### sr-6-resolved · finding [fixed] · resolves sr-6: R7 says no state file but the lease is parsed, but release_now (mirroring push_now) parses scope-durable.yaml

R7 now names scope-durable.yaml as read, and says a failure there removes only the local lease and the stop says the remote lease was left to expire.

<!-- fr:journal kind=finding scope=spec id=sr-7-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-7 -->
### sr-7-resolved · finding [fixed] · resolves sr-7: The pass after a re-run can hand the head back before attempt 2 finishes, and R13 re-reads commit_checks every pass for a waiting head

R13 adds a wait verdict (attempt > 1, unfinished: no hand-back, said once); R14 reads once per head and run attempt while finished (a per-process memo); the read and the executor catch UnsupportedForgeOperation locally and fall back to red.

<!-- fr:journal kind=finding scope=spec id=sr-8-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-8 -->
### sr-8-resolved · finding [fixed] · resolves sr-8: R10 re-runs any pull_request workflow, while fr's existing re-run rule admits only ci.yml's pull_request runs

R11 reuses fr.ci_request's rule (_rerunnable); _gates becomes public as gate_names.

<!-- fr:journal kind=finding scope=spec id=sr-9-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-9 -->
### sr-9-resolved · finding [fixed] · resolves sr-9: The Design shape and code references miss several touched names, and the restart wording breaks for R5 and labels

Shape lists every touched name; Background and Design name _run_driver; R3 gives each cause its own line via RestartCause; start_code is Optional (None never restarts, R1); Background states the 10-failure stop.

<!-- fr:journal kind=finding scope=spec id=sr-10-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-10 -->
### sr-10-resolved · finding [fixed] · resolves sr-10: Several touched modules are at their line caps; the spec does not say where the new code goes

New 'Where the code goes' section: implementations in binary_identity.py, triage_cmd.py, code_identity.py, ci_rerun.py (incl. the executor helper); triage_batch_cmd.py gets two port lines, wave_driver_execute.py one dispatch line; no new wave_driver_* module.

<!-- fr:journal kind=finding scope=spec id=sr-11-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-11 -->
### sr-11-resolved · finding [fixed] · resolves sr-11: R4 covers 'a triage state file', but only _check_schema (facts, judgements) changes

R4 narrowed to facts.json and judgements.yaml, the files _check_schema reads.

<!-- fr:journal kind=finding scope=spec id=sr-12-resolved created=2026-11-30T20:21:05+00:00 state=fixed resolves=sr-12 -->
### sr-12-resolved · finding [fixed] · resolves sr-12: No docs page update is planned, but covered pages describe the changed driver behaviour

New R16 and a Docs section: the wave-driver explainer gets the three behaviours; other covered pages get stamps or edits as fr docs check names.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-30T20:21:07+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  driver-lease-release-without-state: none
  driver-newer-state-stops-or-restarts: none
  driver-reruns-cancelled-ci-once: none
  driver-restarts-on-new-code: none
row_kinds:
  driver-lease-release-without-state: none
  driver-newer-state-stops-or-restarts: none
  driver-reruns-cancelled-ci-once: none
  driver-restarts-on-new-code: none
run_gate: developer
run_kind: none
```

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-batch-driver-resilience-p2 created=2026-11-30T20:24:28+00:00 -->
### phase-split-2026-11-30-batch-driver-resilience-p2 · decision · ask: lease release without reading the state (R7-R9), its own reviewable change to the state ref push path

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-30-batch-driver-resilience-p3 created=2026-11-30T20:24:31+00:00 -->
### phase-split-2026-11-30-batch-driver-resilience-p3 · decision · ask: re-run cancelled-only CI once before a red hand-back (R10-R16), super-fr#1837's own ask
