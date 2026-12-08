<!-- fr:journal-schema=5 -->
# Journal: 2026-11-28-arch-triage-ports

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-11-28T19:05:57+00:00 input=true -->
### operator-brief · discovery · Batch arch-triage-ports: #1520, the triage driver takes every command-layer effect through one ports object, then moves into fr/triage as mixins

Batch `arch-triage-ports` of derio-net/super-fr, one PR. Member: derio-net/super-fr#1520,
"Triage driver takes every command-layer effect through one ports object, then moves into
fr/triage as mixins". Refactor slice (b) from the #1318 architecture review (section 6.2);
P3, no behaviour change. Steps the issue carries: (1) a frozen DriverPorts filled by
build_driver, nothing moves; (2) export mixin; (3) reads mixin; (4) executor mixin,
preserving one_pass's lease/pass/save_pass order, the --yes/plan split, pass_exit codes
0/1/3 and the claim holds; (5) dispatch_batch and its preflight to
fr/triage/batch_dispatch.py; (6) adopt_batch to fr/triage/batch_adopt.py. Replace and
recovery stay in the command module. Preservation contract: driver tests' output and
effect assertions pass unchanged; one new test builds a driver with explicit ports and
runs a pass with no monkeypatch. Guards: an AST check that moved modules import nothing
from fr.commands or fr_dispatch; _SOFT_POINTS unchanged; lower the budget at each move.
Delivery rules: branch feat/batch-arch-triage-ports, draft PR with `Closes
derio-net/super-fr#1520`, no member issue as a phase tracking_issue, the wave driver owns
mergeability and CI.

<!-- fr:journal kind=decision scope=spec id=scope-all-six-steps created=2026-11-28T19:05:57+00:00 decided_by=operator -->
### scope-all-six-steps · decision · This PR carries all six steps of

Operator chose all six steps in one PR (one phase per step), closing

<!-- fr:journal kind=decision scope=spec id=tests-composition-root created=2026-11-28T19:05:57+00:00 decided_by=operator -->
### tests-composition-root · decision · build_driver is the composition root; existing patches keep working

Operator chose the composition root - triage_batch_cmd.command_ports() fills each port from the command module's names (looked up at call time), so the ~250 existing patches keep working; the 30 direct _Driver constructions use a test helper; one new test runs a pass on explicit ports with no monkeypatch. Over migrating every driver test to explicit ports.

<!-- fr:journal kind=decision scope=spec id=split-by-section created=2026-11-28T19:05:57+00:00 decided_by=operator -->
### split-by-section · decision · Split the driver by section, each module at most about 1000 lines

Operator chose one mixin module per section group (reach+lease, snapshot in two halves, execute, recovery, wave queue, export), each at most 1000 lines, over the issue's three mixins (the executor would be ~2400 lines).

<!-- fr:journal kind=decision scope=spec id=verification-as-siblings created=2026-11-28T19:05:57+00:00 decided_by=operator -->
### verification-as-siblings · decision · Verification strategy none, gate developer, three rows with verify none

Operator accepted the sibling

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-11-28T19:05:57+00:00 lens=tests step=brainstorm -->
### lens-tests-1 · lens · A pure refactor's only proof is that the existing driver tests still exercise the moved code, unchanged

<!-- fr:journal kind=finding scope=spec id=sr-r1-1 created=2026-11-28T19:15:32+00:00 state=open review_scope=in -->
### sr-r1-1 · finding [open] (reviewer: in scope) · batch_driver*.py names match the batch_drive*.py purity tripwire globs, which ban gitseam/time/os/shutil and .now() the driver needs

test_triage_drive_purity.py:41 and test_triage_batch_drive.py:723 glob triage/batch_drive*.py; the spec's batch_driver*.py modules would all fall under them.

<!-- fr:journal kind=finding scope=spec id=sr-r1-2 created=2026-11-28T19:15:32+00:00 state=open review_scope=in -->
### sr-r1-2 · finding [open] (reviewer: in scope) · Test patches on triage_batch_cmd of names it only imports from fr.triage/fr.isolation go inert after the move

ensure_approval_label, settle_approvals, gated_rows_at, trial_conflicts, QueueExecutor, batch_pr, save_closeouts, derive_batch_stage, rename_branch, enter_workspace, triage_cmd.write_backlog; R2/R9 promised every patch keeps working; the other command modules' names must resolve in triage_batch_cmd's namespace.

<!-- fr:journal kind=finding scope=spec id=sr-r1-3 created=2026-11-28T19:15:32+00:00 state=open review_scope=in -->
### sr-r1-3 · finding [open] (reviewer: in scope) · test_tripwire_drive_pass_boundary and test_tripwire_forge_writes are keyed on triage_batch_cmd.py::_Driver and break or weaken

drive_pass_boundary :21/:42/:98-106 guards _Driver and sees only a bare _fail Name; forge_writes :65-77 keys sites by triage_batch_cmd.py::_Driver.<m> and ::adopt_batch.<fn>; class patches setattr(triage_batch_cmd._Driver, ...) must move.

<!-- fr:journal kind=finding scope=spec id=sr-r1-4 created=2026-11-28T19:15:32+00:00 state=open review_scope=in -->
### sr-r1-4 · finding [open] (reviewer: in scope) · Moved code types against fr_dispatch Runner/WorkItem, forbidden in fr/triage even under TYPE_CHECKING; R5 moved two WorkItem builders

triage_batch_cmd.py:407-409 TYPE_CHECKING imports; _closeout_item/_collected_item import fr_dispatch.work_item at :8056/:8113; test_import_direction counts TYPE_CHECKING imports.

<!-- fr:journal kind=finding scope=spec id=sr-r1-5 created=2026-11-28T19:15:32+00:00 state=open review_scope=in -->
### sr-r1-5 · finding [open] (reviewer: in scope) · R7 left _recovery with replace though only dispatch_batch uses it, and gave no home to preflight helpers dispatch shares with adopt/driver/verbs

_recovery :1812 only caller :2386; shared _tracking_gate, _reservation, _forge_writes, _probe, _refuse_rejected, _refuse_held; _run_adopt_steps checks isinstance(exc, typer.Exit).

<!-- fr:journal kind=finding scope=spec id=sr-r1-6 created=2026-11-28T19:15:32+00:00 state=open review_scope=in -->
### sr-r1-6 · finding [open] (reviewer: in scope) · batch_dispatch.py would exceed 1000 lines while the row promises the cap and R12 capped only new modules

batch_dispatch.py is 433 lines; dispatch_batch plus preflight adds about 650.

<!-- fr:journal kind=finding scope=spec id=sr-r1-7 created=2026-11-28T19:15:32+00:00 state=open review_scope=in -->
### sr-r1-7 · finding [open] (reviewer: in scope) · Docs page list misses docs/reference/cli.md (covers commands/*.py) and lists fr-audit.md and merge-protection.md, which cover nothing touched

cli.md:8 covers packages/fr/src/fr/commands/*.py; fr-audit.md:15 covers architecture.py; merge-protection.md:9 covers intake.py.

<!-- fr:journal kind=finding scope=spec id=sr-r1-8 created=2026-11-28T19:15:32+00:00 state=open review_scope=in -->
### sr-r1-8 · finding [open] (reviewer: in scope) · R6 omits event_writer from operator_entries.py's command-layer reads

operator_entries.py:391 cmd.event_writer.

<!-- fr:journal kind=finding scope=spec id=sr-r1-9 created=2026-11-28T19:15:32+00:00 state=open review_scope=in -->
### sr-r1-9 · finding [open] (reviewer: in scope) · The second reads module and mixin are named in the Design shape but deferred in R4

R4 'one further reads module' vs Design shape Reads2Mixin / batch_driver_reads_*.py.

<!-- fr:journal kind=finding scope=spec id=sr-r1-10 created=2026-11-28T19:15:32+00:00 state=open review_scope=in -->
### sr-r1-10 · finding [open] (reviewer: in scope) · No ## Test Plan although artifacts.test_plan is on

Siblings also carry only ## Verification; reviewer unsure.

<!-- fr:journal kind=lens scope=spec id=lens-simplicity-1 created=2026-11-28T19:15:32+00:00 lens=simplicity step=spec-review -->
### lens-simplicity-1 · lens · About 50 ports, a DriverState protocol and seven mixins: each port and mixin boundary must earn its keep

<!-- fr:journal kind=review scope=spec id=spec-review-r1 created=2026-11-28T19:15:32+00:00 -->
### spec-review-r1 · review · independent spec review: 10 findings

fr-spec-reviewer raised sr-r1-1..sr-r1-10, all tagged in scope; nine fixed in the spec, one refuted. Verified the Background's line numbers, sizes and counts against aae14647d.

<!-- fr:journal kind=finding scope=spec id=sr-r1-1-resolved created=2026-11-28T19:15:32+00:00 state=fixed resolves=sr-r1-1 -->
### sr-r1-1-resolved · finding [fixed] · resolves sr-r1-1: batch_driver*.py names match the batch_drive*.py purity tripwire globs, which ban gitseam/time/os/shutil and .now() the driver needs

Modules renamed wave_driver*.py and the class WaveDriver (R1, R3, R4); Background records why; R8 adds triage/wave_driver*.py to the forge-write ban's _BATCH_GLOBS so the moved driver stays under it.

<!-- fr:journal kind=finding scope=spec id=sr-r1-2-resolved created=2026-11-28T19:15:32+00:00 state=fixed resolves=sr-r1-2 -->
### sr-r1-2-resolved · finding [fixed] · resolves sr-r1-2: Test patches on triage_batch_cmd of names it only imports from fr.triage/fr.isolation go inert after the move

R2 now says every field resolves as an attribute of triage_batch_cmd, including names it imports from the other command modules and batch_drive. R9 requires patches of re-imported fr.triage/fr.isolation names to be set in each moved module that reads them, the plan listing each test; write_backlog is a port. The Design explains why those names are not ports.

<!-- fr:journal kind=finding scope=spec id=sr-r1-3-resolved created=2026-11-28T19:15:32+00:00 state=fixed resolves=sr-r1-3 -->
### sr-r1-3-resolved · finding [fixed] · resolves sr-r1-3: test_tripwire_drive_pass_boundary and test_tripwire_forge_writes are keyed on triage_batch_cmd.py::_Driver and break or weaken

New R12: the boundary tripwire reads WaveDriver and every mixin module and flags ports.fail(...); the forge-writes sites are re-keyed to module::qualname; R9 moves _Driver class patches to WaveDriver. Design shape lists all three test files.

<!-- fr:journal kind=finding scope=spec id=sr-r1-4-resolved created=2026-11-28T19:15:32+00:00 state=fixed resolves=sr-r1-4 -->
### sr-r1-4-resolved · finding [fixed] · resolves sr-r1-4: Moved code types against fr_dispatch Runner/WorkItem, forbidden in fr/triage even under TYPE_CHECKING; R5 moved two WorkItem builders

R1 adds RunnerLike and types work items as the object work_item returns; R8 bans fr_dispatch, fr.commands and typer under TYPE_CHECKING too; R5 has _closeout_item/_collected_item take a work_item callable.

<!-- fr:journal kind=finding scope=spec id=sr-r1-5-resolved created=2026-11-28T19:15:32+00:00 state=fixed resolves=sr-r1-5 -->
### sr-r1-5-resolved · finding [fixed] · resolves sr-r1-5: R7 left _recovery with replace though only dispatch_batch uses it, and gave no home to preflight helpers dispatch shares with adopt/driver/verbs

R7 moves _recovery with dispatch_batch, puts shared preflight in a new fr/triage/batch_preflight.py imported by dispatch, adopt, driver and verbs, and adds the is_refusal port for _run_adopt_steps.

<!-- fr:journal kind=finding scope=spec id=sr-r1-6-resolved created=2026-11-28T19:15:32+00:00 state=fixed resolves=sr-r1-6 -->
### sr-r1-6-resolved · finding [fixed] · resolves sr-r1-6: batch_dispatch.py would exceed 1000 lines while the row promises the cap and R12 capped only new modules

Shared preflight goes to batch_preflight.py, and R8's size check covers batch_dispatch.py, batch_adopt.py and batch_preflight.py, so the row's cap holds.

<!-- fr:journal kind=finding scope=spec id=sr-r1-7-resolved created=2026-11-28T19:15:32+00:00 state=fixed resolves=sr-r1-7 -->
### sr-r1-7-resolved · finding [fixed] · resolves sr-r1-7: Docs page list misses docs/reference/cli.md (covers commands/*.py) and lists fr-audit.md and merge-protection.md, which cover nothing touched

Background and R14 list fr-triage.md, fr-wave-driver.md, index.md, herdr-control-sessions.md and reference/cli.md; fr-audit.md and merge-protection.md dropped.

<!-- fr:journal kind=finding scope=spec id=sr-r1-8-resolved created=2026-11-28T19:15:32+00:00 state=fixed resolves=sr-r1-8 -->
### sr-r1-8-resolved · finding [fixed] · resolves sr-r1-8: R6 omits event_writer from operator_entries.py's command-layer reads

R6 names now, queue_writer, event_writer and say.

<!-- fr:journal kind=finding scope=spec id=sr-r1-9-resolved created=2026-11-28T19:15:32+00:00 state=fixed resolves=sr-r1-9 -->
### sr-r1-9-resolved · finding [fixed] · resolves sr-r1-9: The second reads module and mixin are named in the Design shape but deferred in R4

R4 names wave_driver_snapshot.py (SnapshotMixin) and wave_driver_reads.py (ReadsMixin); only the method boundary is left to the plan; the shape matches.

<!-- fr:journal kind=finding scope=spec id=sr-r1-10-resolved created=2026-11-28T19:15:32+00:00 state=refuted resolves=sr-r1-10 -->
### sr-r1-10-resolved · finding [refuted] · resolves sr-r1-10: No ## Test Plan although artifacts.test_plan is on

A Test Plan holds only post-merge rows no pre-merge strategy can exercise (fr-goal §1; asked only when the deliverable deploys). This refactor deploys nothing and has none: all three rows are verify none with CI unit tests, as the operator settled (decision verification-as-siblings) and as the merged #1318 siblings did. test_plan: on permits a Test Plan; it does not demand an empty one.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-11-28T19:15:34+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  triage-driver-behaviour-preserved: none
  triage-driver-in-fr-triage: none
  triage-driver-layering: none
row_kinds:
  triage-driver-behaviour-preserved: none
  triage-driver-in-fr-triage: none
  triage-driver-layering: none
run_gate: developer
run_kind: none
```

<!-- fr:journal kind=decision scope=spec id=tier-2026-11-28-arch-triage-ports-p1 created=2026-11-28T19:19:11+00:00 -->
### tier-2026-11-28-arch-triage-ports-p1 · decision · hard: phase 1 rewires every effect read of the 3,835-line driver that every wave pass relies on, and decides which names are ports

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-28-arch-triage-ports-p2 created=2026-11-28T19:19:14+00:00 -->
### phase-split-2026-11-28-arch-triage-ports-p2 · decision · review-size: the export mixin move is reviewed on its own (#1520 step 2)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-28-arch-triage-ports-p3 created=2026-11-28T19:19:16+00:00 -->
### phase-split-2026-11-28-arch-triage-ports-p3 · decision · review-size: the reach, lease and snapshot reads, about 1,300 lines moved (#1520 step 3)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-28-arch-triage-ports-p4 created=2026-11-28T19:19:19+00:00 -->
### phase-split-2026-11-28-arch-triage-ports-p4 · decision · review-size: the executor mixins and the class becoming WaveDriver, about 2,000 lines plus the tripwire re-keying (#1520 step 4)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-28-arch-triage-ports-p5 created=2026-11-28T19:19:23+00:00 -->
### phase-split-2026-11-28-arch-triage-ports-p5 · decision · ask: R7's dispatch_batch and shared preflight move, a separate function family (#1520 step 5)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-28-arch-triage-ports-p6 created=2026-11-28T19:19:26+00:00 -->
### phase-split-2026-11-28-arch-triage-ports-p6 · decision · ask: R7's adopt_batch move and R14's docs and fragment (#1520 step 6)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-28-arch-triage-ports-p1 created=2026-11-28T19:19:42+00:00 -->
### phase-split-2026-11-28-arch-triage-ports-p1 · decision · risk-first: the ports land before anything moves, so every later move only changes where a method lives and the suite stays green between moves (#1520 step 1)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-28-arch-triage-ports-p5-1 created=2026-11-28T19:19:45+00:00 -->
### phase-split-2026-11-28-arch-triage-ports-p5-1 · decision · review-size: dispatch_batch and the shared preflight, about 650 lines across two modules, reviewed apart from the driver (#1520 step 5)

<!-- fr:journal kind=decision scope=spec id=phase-split-2026-11-28-arch-triage-ports-p6-1 created=2026-11-28T19:19:48+00:00 -->
### phase-split-2026-11-28-arch-triage-ports-p6-1 · decision · review-size: adopt_batch plus docs and fragment, reviewed apart from dispatch (#1520 step 6)
