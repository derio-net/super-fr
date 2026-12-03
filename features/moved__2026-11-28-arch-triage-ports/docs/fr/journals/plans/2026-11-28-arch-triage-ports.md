<!-- fr:journal-schema=5 -->
# Journal: 2026-11-28-arch-triage-ports

<!-- fr:journal kind=decision scope=plan id=p1-ports-47-fields created=2026-11-28T19:58:24+00:00 phase=1 -->
### p1-ports-47-fields · decision · DriverPorts holds the 47 effects the class body and operator_entries read; fail, warn and is_refusal wait for dispatch and adopt (phase 1)

The AST pass over `class _Driver` (and operator_entries' `cmd.*` reads) found 47 command-layer
reads: the 24 same-file effects the spec's Background lists, the triage_cmd / triage_drive_loop /
triage_drive_loose / triage_kanban_cmd names, `drive_pass`, the three page writers the pages
method imported from triage_{origins,architecture,history}_cmd at call time (`write_origins`,
`write_architecture`, `write_history`, wired through `_page`, which imports the module at call
time as the method did), `err_console.print` and `console.capture()` (`capture_console`), plus
`work_item` and `session_supports`. R1's `fail`, `warn` and `is_refusal` are not read by the
class or operator_entries, so per T6 ("delete any field nothing reads") they are not added
here: phases 5 and 6 (dispatch_batch, adopt_batch) add them. A field whose function takes
keywords is `Callable[..., <return>]`, since a Callable cannot spell keywords.

<!-- fr:journal kind=decision scope=plan id=p1-runnerlike-typeguard created=2026-11-28T19:58:24+00:00 phase=1 -->
### p1-runnerlike-typeguard · decision · The driver types its runners as RunnerLike, and session_supports is a TypeGuard (phase 1)

`load_runner` returns `RunnerLike` (name, preflight, existing_dispatches, can_dispatch,
dispatch), so `_Driver._runners`, `_probes`, `runner()` and `_try_runner()` are typed against
it; `triage_kanban_cmd.try_load`'s `loader` widened to `Callable[[str], Any]` for the cloud
pass, which hands it `driver.runner` (annotation only). `session_supports` is typed
`TypeGuard[Any]`, so the session methods a `Session*` isinstance used to narrow to stay
type-checked after the port's yes. A work item is `Any` at the port (`work_item`, `probe`,
`probe_item`), because the class's local lists still annotate `fr_dispatch`'s `WorkItem`
under TYPE_CHECKING; those annotations leave with the class in phase 4.

<!-- fr:journal kind=discovery scope=plan id=p1-unused-import-reexports created=2026-11-28T19:58:24+00:00 phase=1 -->
### p1-unused-import-reexports · discovery · Names only the class read became unused imports, and ruff --fix deleted them (phase 1)

Once the class read them through `self.ports`, `fetch_now`, `push_now`, `plan_paced_pass`,
`_emit`, `_log`, `act_loose`, `loose_ledgers`, `probe_item`, `try_load` and `drive_pass` were
unused imports of triage_batch_cmd, and `ruff check --fix` removed them: 445 driver tests then
failed on `module has no attribute`. They are back as explicit `X as X` re-exports with a
comment naming R2, because command_ports() and the tests' patches read them as this module's
attributes. A later phase that moves code must keep them (or move the patches with them).

<!-- fr:journal kind=discovery scope=plan id=p1-static-event-builders created=2026-11-28T19:58:24+00:00 phase=1 -->
### p1-static-event-builders · discovery · Three static event builders read the clock, so they became instance methods (phase 1)

`_red_event`, `_conflict_event` and `_archive_conflict_event` were `@staticmethod`s reading
`_now_after`. Reading it through `self.ports` needs `self`, so they are plain methods now;
every caller already called them through `self.` or `driver.` (operator_entries), so names,
order and behaviour are unchanged.

<!-- fr:journal kind=discovery scope=plan id=p1-test-fakes-need-ports created=2026-11-28T19:58:24+00:00 phase=1 -->
### p1-test-fakes-need-ports · discovery · Four test fakes built a driver without __init__ and now carry command_ports() (phase 1)

Besides the 28 direct constructions moved to `make_driver`, four tests reach driver code with
no constructor: test_operator_reads' fake `Driver`, test_triage_closeout_takeback's
`object.__new__(_Driver)`, and test_triage_kanban_cmd's SimpleNamespace passed to
`_Driver._write_board`. Each gets `ports=command_ports()` (setup only; no assertion changed).
test_triage_drive_loose's own fake class was also named `_Driver` (the plan's "2" there); it
is renamed `_LooseDriver`, since loose_ledgers reads no ports, so tests/ holds no `_Driver(`
but the helper's.

<!-- fr:journal kind=decision scope=plan id=p1-budget-rose created=2026-11-28T19:58:24+00:00 phase=1 -->
### p1-budget-rose · decision · The triage_batch_cmd.py budget rose 8320 -> 8460 for the composition root (phase 1)

The module grew 8318 -> 8450 lines: command_ports() and its call-time helpers (~105 lines),
the re-export aliases (~12) and line wraps from the longer `self.ports.` reads (~30). The
budget is a hard tripwire, so keeping it at 8320 would fail CI; it rises to 8460 (length +10)
with a comment naming #1520 phase 1 and R2. Phases 2-4 move the class out and lower it.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t3 created=2026-11-28T19:58:24+00:00 phase=1 -->
### no-refactor-p1-t3 · discovery · no-refactor-because P1.T3 (phase 1)

DriverPorts and command_ports() were written once from the S1 classification; T6 found no unused field (47 fields, each read through ports.<field>), so there was nothing to clean.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-11-28T19:58:24+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

The rewrite is mechanical (an AST-positioned replacement of each port read by self.ports.<field>); method names, order and bodies are otherwise unchanged, so there is no structure left to clean in this phase.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-11-28T19:58:24+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

Two new tests and one tripwire branch, each minimal; the explicit-ports test reuses test_triage_batch_drive_cmd's World and _state, so nothing is duplicated.

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-11-28T20:12:16+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · session_supports' TypeGuard[Any] narrowed runners to Any, so session-method calls lost their type check; the journal said they stayed checked (phase 1)

wave_driver_ports.py:75, triage_batch_cmd.py:8194,8206.

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-11-28T20:12:16+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · work_item is typed Callable[..., Any] though the docstring and R1 said it returns object (phase 1)

wave_driver_ports.py:73 vs its docstring lines 10-12 and spec R1.

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-11-28T20:12:16+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · Names command_ports reaches (_say, _load_state, err_console) are unprotected: once a later move leaves them unused, ruff deletes them and the port fails only mid-pass (phase 1)

triage_batch_cmd.py:71-81,99; the same failure as journal p1-unused-import-reexports.

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-11-28T20:12:16+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · Cosmetic: a parenthesised `with (self.ports.capture_console()):` from a trailing comment, and blank lines left after docstrings where imports were removed (phase 1)

triage_batch_cmd.py:~6153, ~4841, ~5306, ~5413, ~5463.

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-11-28T20:12:16+00:00 phase=1 state=open review_scope=out -->
### p1-r5 · finding [open] (reviewer: out of scope) · _find refuses through _fail and _config_fresh prints through err_console, but the spec called both pure; R5 must give them ports (phase 1)

triage_batch_cmd.py _find and _config_fresh; behaviour pre-existing, the spec's classification is the gap.

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-11-28T20:12:16+00:00 phase=1 state=open review_scope=out -->
### p1-r6 · finding [open] (reviewer: out of scope) · _post_merge's also-branch reads datetime.now(UTC) directly instead of the clock port (phase 1)

triage_batch_cmd.py:~6876. It was there before this change; preserving it keeps behaviour identical (R9).

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-11-28T20:12:16+00:00 phase=1 state=open review_scope=out -->
### p1-r7 · finding [open] (reviewer: out of scope) · operator_entries' driver functions are outside the drive-pass boundary tripwire, whose ports.fail check would not match driver.ports.fail (phase 1)

The tripwire's SOURCES never covered operator_entries.py (moved out by an earlier change); not caused by this one.

<!-- fr:journal kind=review scope=plan id=review-p1 created=2026-11-28T20:12:16+00:00 phase=1 -->
### review-p1 · review · phase 1 code review: 7 findings, 4 in scope (fixed), 3 out of scope (phase 1)

Independent reviewer: approve. It found behaviour preserved (call-time ports, unchanged arguments and markup, the same isinstance protocols, WorkItem built behind work_item, setup-only test changes), with p1-r1..r7 raised. p1-r1..r4 are fixed in this review's commit; p1-r5 (spec corrected all the same), p1-r6 and p1-r7 are out of scope.

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-11-28T20:12:16+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: session_supports' TypeGuard[Any] narrowed runners to Any, so session-method calls lost their type check; the journal said they stayed checked (phase 1)

wave_driver_ports.py gains structural CloserLike/InspectorLike/MessengerLike/RestarterLike and a SessionSupports protocol with an overloaded TypeIs __call__; triage_batch_cmd.session_supports carries the same overloads. A mypy probe shows `supports(r,'messenger') and supports(r,'inspector')` narrows to the intersection and a closer-narrowed runner calling message() is an error. The wrapper _supports is gone (the late lookup is a cast _late).

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-11-28T20:12:16+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: work_item is typed Callable[..., Any] though the docstring and R1 said it returns object (phase 1)

The docstring and spec R1 now say a work item is typed Any (its type is fr_dispatch's WorkItem, which fr/triage may not import).

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-11-28T20:12:16+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: Names command_ports reaches (_say, _load_state, err_console) are unprotected: once a later move leaves them unused, ruff deletes them and the port fails only mid-pass (phase 1)

tests/unit/test_triage_driver_ports.py::test_every_name_command_ports_wires_resolves_on_its_module reads every _late/_page path from command_ports' source and resolves it on its module now, with a planted case (delattr _say) proving it reports the missing name.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-11-28T20:12:16+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: Cosmetic: a parenthesised `with (self.ports.capture_console()):` from a trailing comment, and blank lines left after docstrings where imports were removed (phase 1)

The comment moved above the with; the ten blank lines left after docstrings by the removed in-method imports are gone.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-11-28T20:12:16+00:00 phase=1 state=open resolves=p1-r5 out_of_scope=true -->
### p1-r5-resolved · finding [out-of-scope] · resolves p1-r5: _find refuses through _fail and _config_fresh prints through err_console, but the spec called both pure; R5 must give them ports (phase 1)

The helpers' refusing and printing predate this change (the reviewer's tag). The spec text was corrected anyway, because the moves it governs are this PR's: R5 now says a moved helper that refuses or prints takes ports and goes through ports.fail / ports.err_console; the Background no longer calls _find and _config_fresh pure. Phases 3-4 move them under that rule.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-11-28T20:12:16+00:00 phase=1 state=open resolves=p1-r6 out_of_scope=true -->
### p1-r6-resolved · finding [out-of-scope] · resolves p1-r6: _post_merge's also-branch reads datetime.now(UTC) directly instead of the clock port (phase 1)

Pre-existing direct clock read; this refactor preserves behaviour and does not change which clock that branch reads.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-11-28T20:12:16+00:00 phase=1 state=open resolves=p1-r7 out_of_scope=true -->
### p1-r7-resolved · finding [out-of-scope] · resolves p1-r7: operator_entries' driver functions are outside the drive-pass boundary tripwire, whose ports.fail check would not match driver.ports.fail (phase 1)

operator_entries.py was never in the boundary tripwire's SOURCES; widening that guard to it is separate work this change did not cause.

<!-- fr:journal kind=discovery scope=plan id=p2-no-r9-patches created=2026-11-28T20:45:57+00:00 phase=2 -->
### p2-no-r9-patches · discovery · no test patched a name the moved export methods read from their own module (phase 2)

Checked every setattr/patch of the names the moved methods use (export_state, stop_on, clear_drift_stop, record_stop, archive_conflict_brief, closeout_event and the rest) on triage_batch_cmd and elsewhere. None reaches the moved code (the one closeout_event patch, test_triage_batch_drive_cmd.py, drives _closeout_hand_back, which did not move), so no test needed a second patch on fr.triage.wave_driver_export. Tests changed: test_tripwire_forge_writes (re-key _export), test_tripwire_drive_pass_boundary (reads wave_driver*.py, guards ExportMixin), test_triage_driver_layering (ExportMixin check), test_tripwire_module_budget (8460 to 8172).

<!-- fr:journal kind=discovery scope=plan id=p2-export-mixin-subclasses-driverstate created=2026-11-28T20:45:57+00:00 phase=2 -->
### p2-export-mixin-subclasses-driverstate · discovery · ExportMixin subclasses the DriverState protocol so mypy checks it alone (phase 2)

DriverState now declares ports, scope, target, scope_args, adapter, failed_write, reported, the two export counters and the nine _Driver methods the export section calls. The mixin inherits it explicitly; later mixins do the same. The helpers _ignored_note, _ignored_count and _covers moved too (no printing or refusing, so no port was added).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-11-28T20:45:57+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

the move is itself the refactor: the sections moved verbatim and the plan's REFACTOR task is P2.T2

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-11-28T20:49:24+00:00 phase=2 state=open review_scope=out -->
### p2-r1 · finding [open] (reviewer: out of scope) · _BATCH_GLOBS (tests/unit/test_forge_adapter_batch_ops.py:382) did not yet match wave_driver*.py; the plan deferred it to phase 4 (phase 2)

The module imported no forge CLI, so there was no violation, only an uncovered window until phase 4.

<!-- fr:journal kind=review scope=plan id=review-p2 created=2026-11-28T20:49:24+00:00 phase=2 -->
### review-p2 · review · phase 2 code review: 1 finding, out of scope (phase 2)

Independent reviewer: sound, no in-scope defect. All 13 moved functions are AST-identical to the old ones; ruff F821/F401 are clean; no test patch misses moved code; DriverState is complete for mypy; the tripwires were widened, none weakened. p2-r1 (out) is the forge-ban glob that the plan had in phase 4.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-11-28T20:49:24+00:00 phase=2 state=open resolves=p2-r1 out_of_scope=true -->
### p2-r1-resolved · finding [out-of-scope] · resolves p2-r1: _BATCH_GLOBS (tests/unit/test_forge_adapter_batch_ops.py:382) did not yet match wave_driver*.py; the plan deferred it to phase 4 (phase 2)

The gap is the plan's own sequencing (R8 is phase 4's step P4.T2.S2), not a defect of this phase's move. The glob was added in this review's commit anyway (packages/fr/src/fr/triage/wave_driver*.py in _BATCH_GLOBS, with wave_driver_export.py in the coverage assertion), so phase 3's mixins are covered as they land.

<!-- fr:journal kind=decision scope=plan id=p3-snapshot-boundary created=2026-11-28T21:21:58+00:00 phase=3 -->
### p3-snapshot-boundary · decision · The snapshot section splits before _default_branch (SnapshotMixin 587 lines, ReadsMixin 713) (phase 3)

SnapshotMixin holds snapshot, _ledgers, _gated_rows, _collected_reads and _claim_plan (the
section's first 476 lines). ReadsMixin starts at _default_branch and runs to _launch (the
export reads, fetches, patch ids, archive and close-out reads, sessions, launches). ReachMixin
holds the reaching-out and lease sections (393 lines). The command module is 6617 lines, so
its budget is 6637.

<!-- fr:journal kind=decision scope=plan id=p3-fail-port created=2026-11-28T21:21:58+00:00 phase=3 -->
### p3-fail-port · decision · DriverPorts gains `fail` (triage_cmd.fail), for the moved batch lookup (R5) (phase 3)

`_chosen` calls `_find`, which refuses through `_fail`. `_chosen` moved to the snapshot module
with a `ports` first argument and its own `_find(ports, ...)`, which calls `ports.fail`. The
command's `_find` stays (20 callers). `_config_fresh` moved to the reach module as
`_config_fresh(ports, checkout, facts, owner_repo, *, hold_unknown)` and prints through
`ports.err_console`; the command's `_fresh_config` passes `command_ports()`. This is the
p1-r5 rule applied; p1-r5 is the open finding it answers for these two helpers.

<!-- fr:journal kind=discovery scope=plan id=p3-moved-helpers created=2026-11-28T21:21:58+00:00 phase=3 -->
### p3-moved-helpers · discovery · Helpers, classes and constants moved with the sections (phase 3)

To the reach module: ForgeReadError, DefaultBranchUnknown, SinglePass, LeaseTerms, _host_of,
_config_fresh, _triage_on_origin. To the snapshot module: _chosen (and _find), _settled,
_op_repo. To the reads module: _closeout_head, _judge, _pinned, _viewed, _no_patch_id,
_orchestrator, _with_runner. The command imports back what its own body uses
(ForgeReadError, DefaultBranchUnknown, LeaseTerms, SinglePass, _host_of, _config_fresh,
_chosen, _closeout_head, _orchestrator, _with_runner). triage_drive_cmd and triage_drive_loop
now import ForgeReadError and LeaseTerms from the reach module (mypy refuses a
re-export through the command module). WorkItem annotations became Any (no fr_dispatch
import).

<!-- fr:journal kind=discovery scope=plan id=p3-mixin-attrs-declared-in-mixin created=2026-11-28T21:21:58+00:00 phase=3 -->
### p3-mixin-attrs-declared-in-mixin · discovery · A field a mixin assigns itself is declared in the mixin, not in DriverState (phase 3)

With an explicit DriverState base, mypy infers a field from the mixin's first assignment, not
from the protocol's declaration (`_claims`, `_queue_live`, `_queue_needs`,
`_single_pass_warned`). Those four are declared in the class body of the mixin that assigns
them; the driver's __init__ lost two annotations for the same reason. Every field the mixins
only read, and the methods they call across mixins, are in DriverState.

<!-- fr:journal kind=discovery scope=plan id=p3-err-console-import-protected created=2026-11-28T21:21:58+00:00 phase=3 -->
### p3-err-console-import-protected · discovery · ruff --fix deleted `err_console` from the command module, the p1-r3 hazard (phase 3)

command_ports() wires `err_console.print` by name, and the moved `_config_fresh` was its last
direct reader. `test_every_name_command_ports_wires_resolves_on_its_module` caught it; the
import is now the aliased `err_console as err_console` form, with a comment.

<!-- fr:journal kind=discovery scope=plan id=p3-r9-patches created=2026-11-28T21:21:58+00:00 phase=3 -->
### p3-r9-patches · discovery · Tests that patch a name the moved methods now read from their own module (phase 3)

Each also patches the new module (R9). test_triage_batch_drive_cmd.py
(`_config_fresh` on wave_driver_reach, in test_a_moved_config_holds_the_pass_without_promising_a_retry),
test_triage_batch_adopt.py (`derive_batch_stage`, two tests, on wave_driver_snapshot),
test_triage_pr_title_withheld.py (`batch_pr`), test_triage_batch_closeout_cmd.py
(`closeout_read`, two tests). test_triage_exit_gates_drive.py patched `gated_rows_at`, which
the command no longer imports at all, so those tests patch wave_driver_snapshot only (the old
patch would raise). test_triage_batch_drive_cmd.py's `_find` and `closeout_event` patches
drive `_closeout_hand_back`, which did not move, so they stay. Repointed imports:
`_viewed` (test_viewed_takes_head...), `_config_fresh` with `command_ports()` in
test_config_protection_executors.py. The `_Driver` class patches were left alone.

<!-- fr:journal kind=discovery scope=plan id=p3-docs-stamps-owed created=2026-11-28T21:21:58+00:00 phase=3 -->
### p3-docs-stamps-owed · discovery · `fr docs check` lists fr-triage.md, fr-wave-driver.md and another page as stale for this feature (phase 3)

Phases 1 and 2 already made them stale (the covered command module and ports changed); no
page text is untrue (behaviour is unchanged). The stamps are the feature's last phase's to move.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-11-28T21:21:58+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

the move is itself the refactor: the sections moved verbatim; the plan's REFACTOR task is P3.T3

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-11-28T21:21:58+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

the move is itself the refactor: both halves moved verbatim, and the cleanup is P3.T3's

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-11-28T21:32:28+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · The _reads fixture (tests/unit/test_triage_batch_closeout_cmd.py:48) patched closeout_read on triage_batch_cmd only, while the moved SnapshotMixin reads it at wave_driver_snapshot.py:465 (phase 3)

A silent R9 miss for any _reads test reaching merged-batch narrowing; none does today.

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-11-28T21:32:28+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · _find was duplicated: a _fail-based copy in triage_batch_cmd.py:712 beside the ports-based one in wave_driver_snapshot.py:69 (phase 3)

A later edit to one can drift from the other.

<!-- fr:journal kind=review scope=plan id=review-p3 created=2026-11-28T21:32:28+00:00 phase=3 -->
### review-p3 · review · phase 3 code review: 2 findings, both in scope, fixed (phase 3)

Independent reviewer: the move is faithful (AST-identical apart from the documented ports/fail plumbing and WorkItem annotations becoming Any); refusals keep text, stream and typer.Exit; every R9 second patch checked by AST; DriverState complete for mypy; tripwires widened. p3-r1 and p3-r2 are fixed.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-11-28T21:32:28+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: The _reads fixture (tests/unit/test_triage_batch_closeout_cmd.py:48) patched closeout_read on triage_batch_cmd only, while the moved SnapshotMixin reads it at wave_driver_snapshot.py:465 (phase 3)

_reads now patches closeout_read on both triage_batch_cmd and fr.triage.wave_driver_snapshot, as the inline sites at :226 and :343 already did.

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-11-28T21:32:28+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: _find was duplicated: a _fail-based copy in triage_batch_cmd.py:712 beside the ports-based one in wave_driver_snapshot.py:69 (phase 3)

The command module's _find is a two-line delegate to wave_driver_snapshot._find(command_ports(), ...): one body, the same refusal path (ports.fail is the late-bound _fail), and test_triage_batch_drive_cmd.py:2794's patch of triage_batch_cmd._find still works.

<!-- fr:journal kind=decision scope=plan id=p4-module-layout created=2026-11-28T22:47:09+00:00 phase=4 -->
### p4-module-layout · decision · Sections land as planned; the queue group sheds its builders to wave_driver_items.py (cap 1,000) (phase 4)

ExecuteMixin (wave_driver_execute.py, 897 lines) holds `execute`; RecoveryMixin
(wave_driver_recovery.py, 540) holds the conflict hand-back, conflict probe and red recovery;
QueueMixin (wave_driver_queue.py, 941) holds the wave merge queue and the close-out methods
that trail it (_queue_gate through _dispatch_failed). With `_cursors`, `_closeout_item`,
`collected_brief` and `_collected_item` inside, the queue module was 1,052 lines, so those
four moved to a fifth module, wave_driver_items.py (127 lines), split at a function boundary.
WaveDriver (wave_driver.py, 182 lines) keeps __init__ and _append. The command module is 4,087
lines, so its budget is 4,107.

<!-- fr:journal kind=decision scope=plan id=p4-builders-in-items created=2026-11-28T22:47:09+00:00 phase=4 -->
### p4-builders-in-items · decision · The closeout item builders live in wave_driver_items.py, not wave_driver.py, to avoid an import cycle (phase 4)

The plan puts `_closeout_item` / `_collected_item` in wave_driver.py. QueueMixin calls them and
wave_driver.py imports QueueMixin, so they could not live there without a cycle. They take
`work_item` as their first parameter (R5) and the mixin passes `self.ports.work_item`; no
fr_dispatch import remains. tests/unit/test_fr_herdr_closeout.py imports `_closeout_item` from
the items module and passes the command module's `work_item`.

<!-- fr:journal kind=decision scope=plan id=p4-moved-constants created=2026-11-28T22:47:09+00:00 phase=4 -->
### p4-moved-constants · decision · RunnerDispatchError, SINGLE_PASS_RESUME and _fresh_config(ports, ...) live in the reach module; the other constants beside their reader (phase 4)

The command module needs RunnerDispatchError (dispatch functions) and the driver needs it too,
so both it and SINGLE_PASS_RESUME sit in wave_driver_reach.py with SinglePass. `_fresh_config`
printed through the command's console, so by the p1-r5 rule it moved to the reach module as
`_fresh_config(ports, checkout, facts, owner_repo, *, hold_unknown)`; the command's
`_fresh_config` delegates through `command_ports()`. `_replace` joined `_find` in the snapshot
module (the command imports it back). `_GATE_WRITE_FAILURES`, `_LIVE_READ_ACTIONS` and
`_REPORTED_AS` moved into the execute module; the queue module imports the first.
Moved bodies call `_find(self.ports, ...)` and `_fresh_config(self.ports, ...)`: the one
textual change, forced by the `ports` parameter.

<!-- fr:journal kind=discovery scope=plan id=p4-protocol-defaults created=2026-11-28T22:47:09+00:00 phase=4 -->
### p4-protocol-defaults · discovery · A field a mixin assigns needs a default in DriverState, or mypy reports has-type (phase 4)

Phase 3 declared such fields in the assigning mixin. With seven mixins that clashed (two mixins
assigning one field, `_queue_live`). A default in the protocol (`_observed_last: bool = False`,
`_after_lines: list[str] = []`, and so on, eleven fields) makes mypy take the declared type;
the driver's __init__ sets every one, so the defaults are never read. A comment above them says
so. `_queue_live` left the snapshot mixin's class body for DriverState.

<!-- fr:journal kind=discovery scope=plan id=p4-r9-second-patches created=2026-11-28T22:47:09+00:00 phase=4 -->
### p4-r9-second-patches · discovery · Second patches added for names the command module still imports (R9), and patches repointed (phase 4)

Second patch (command module and moved module): `_fresh_config` on wave_driver_recovery
(test_config_protection_executors); `batch_pr` on wave_driver_queue (test_triage_pr_title_withheld);
`save_closeouts` on wave_driver_queue, twice (test_triage_closeout_takeback).
Repointed, because the command module no longer has the name: `QueueExecutor` to
wave_driver_queue (test_triage_batch_drive_cmd and test_triage_batch_merge, via the shared
RecordingQueue); `settle_approvals` and `ensure_approval_label` to wave_driver_execute
(test_triage_approval); `trial_conflicts` to wave_driver_recovery, `closeout_event` and `_find`
(now `(ports, batches, id)`) to wave_driver_queue, `DefaultBranchUnknown` to wave_driver_reach
and `_LIVE_READ_ACTIONS` to wave_driver_execute (test_triage_batch_drive_cmd); the dead
`_config_fresh` patch on the command module is gone. An AST pass over every test's patch targets
found no other. The tripwires: GUARDED_CLASSES is WaveDriver plus seven mixins, the two
`_Driver.` forge-write keys name their mixins, and the layering test asserts WaveDriver's bases.

<!-- fr:journal kind=discovery scope=plan id=p4-docs-and-fragment-owed created=2026-11-28T22:47:09+00:00 phase=4 -->
### p4-docs-and-fragment-owed · discovery · fr docs check lists five stale pages and the branch has no change fragment yet (phase 4)

The plan puts the five covering pages and `.changes/feat-batch-arch-triage-ports.yaml` in the
last phase; this phase touched neither.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t1 created=2026-11-28T22:47:09+00:00 phase=4 -->
### no-refactor-p4-t1 · discovery · no-refactor-because P4.T1 (phase 4)

the move is itself the refactor: the three section groups moved verbatim; the cleanup is P4.T3

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p4-t2 created=2026-11-28T22:47:09+00:00 phase=4 -->
### no-refactor-p4-t2 · discovery · no-refactor-because P4.T2 (phase 4)

the move is itself the refactor: __init__ and _append moved verbatim and the old name is gone; the cleanup is P4.T3

<!-- fr:journal kind=finding scope=plan id=p4-r1 created=2026-11-28T22:55:09+00:00 phase=4 state=open review_scope=in -->
### p4-r1 · finding [open] (reviewer: in scope) · DriverState gives class-level shared mutable defaults (_after_lines=[], _queue_live={}) that mask missing __init__ assignments (phase 4)

`wave_driver_ports.py` gave `_after_lines: list[str] = []` and `_queue_live: Mapping[str, LivePr] = {}`
class-level defaults (needed so mypy does not infer the type from a mixin's first assignment). A driver
built with `object.__new__(WaveDriver)` would share those objects across instances.

<!-- fr:journal kind=review scope=plan id=review-p4 created=2026-11-28T22:55:09+00:00 phase=4 -->
### review-p4 · review · Phase 4 review — move is AST-identical modulo ports; one in-scope finding (phase 4)

Reviewer compared every moved method by AST (only `ports.` / `_find(ports, …)` / builder-callable
differences), checked R9 second patches across tests/ and fixtures (no silent no-op), no `_Driver`
left, tripwires (GUARDED_CLASSES, forge-writes keys, budget 6637→4107) not weakened, layering clean,
modules ≤1000 lines, item-builder split avoids the import cycle. One finding, p4-r1, fixed.

<!-- fr:journal kind=finding scope=plan id=p4-r1-resolved created=2026-11-28T22:55:09+00:00 phase=4 state=fixed resolves=p4-r1 -->
### p4-r1-resolved · finding [fixed] · resolves p4-r1: DriverState gives class-level shared mutable defaults (_after_lines=[], _queue_live={}) that mask missing __init__ assignments (phase 4)

The two fields now default to immutable values: `_queue_live = MappingProxyType({})` and
`_after_lines: Sequence[str] = ()`. Both are only ever rebound, never mutated in place. A bare
annotation was tried first; mypy then reports has-type at wave_driver_execute.py:222 and :303.
mypy, ruff and test_triage_batch_drive_cmd.py (304 passed) are green.

<!-- fr:journal kind=decision scope=plan id=p5-preflight-placement created=2026-11-28T23:47:34+00:00 phase=5 -->
### p5-preflight-placement · decision · batch_preflight.py holds the helpers dispatch shares with adopt and the other verbs; batch_dispatch.py holds the rest (phase 5)

Reached by dispatch_batch, transitively, and shared: `_refuse_rejected` (create, edit), `_refuse_held`
(merge), `_tracking_gate` (cancel, adopt), `_probe` (adopt, the driver's `probe` port), `_with_event`
(adopt), `_find`, `_replace`, `_host_of`, `_orchestrator`, `_with_runner` (the driver's modules, adopt and
the command layer). All moved to triage/batch_preflight.py (205 lines) with `ports` first where they
refuse or print. Also there: `_withdraw_unowed` and `_claim_for_dispatch` (dispatch-only; moved there to
keep batch_dispatch.py under 1,000). `_reservation` and `_forge_writes` (shared with adopt) live in
batch_dispatch.py, not preflight (p5-import-cycles). Dispatch-only and in batch_dispatch.py:
`_work_item`, `_report_forge_writes`, `_repair`, `_record_missing`, `_recovery`, `dispatch_batch`
(952 lines). The command module keeps thin delegates (through `command_ports()`) for `_refuse_held`,
`_refuse_rejected`, `_tracking_gate`, `_reservation`, `_forge_writes`, `_probe` and `dispatch_batch`, whose
other callers (cancel, merge, create, edit, adopt, the replace verb, tests) stay in the command layer.

<!-- fr:journal kind=decision scope=plan id=p5-import-cycles created=2026-11-28T23:47:34+00:00 phase=5 -->
### p5-import-cycles · decision · Where a name lives was set by the import graph: errors and leaf helpers below batch_dispatch, `_reservation` and `_forge_writes` in it (phase 5)

reach, execute, recovery, export, batch_merge, batch_drive and queue_handback import batch_dispatch, so
batch_dispatch (which now holds the verb) may import none of them. Deviations from the plan's list:
(1) `_reservation` and `_forge_writes` are in batch_dispatch.py, because they read `live_reservations`,
`dispatch_comment` and `dispatched_already`, which live there; preflight importing them is a cycle.
Adopt (phase 6) imports them from batch_dispatch. (2) `ForgeReadError` and `RunnerDispatchError` moved from
wave_driver_reach to batch_dispatch (reach re-exports both with `as`); `_host_of`, `_find`, `_replace`,
`_orchestrator` and `_with_runner` moved to batch_preflight (reach, snapshot and reads re-export them).
(3) `_reservation` calls `ports.fresh_config`, a new port wired to the command's `_fresh_config`, because
the real function sits in reach, which imports batch_dispatch. Patches of the command's `_fresh_config`
still reach it.

<!-- fr:journal kind=decision scope=plan id=p5-port-changes created=2026-11-28T23:47:34+00:00 phase=5 -->
### p5-port-changes · decision · The dispatch_batch port is gone; console and fresh_config are new; the driver calls dispatch_batch(..., ports=self.ports) (phase 5)

Nothing patches `dispatch_batch` on the command module for a drive, so ExecuteMixin imports it from
batch_dispatch and passes `ports=self.ports`; the port field is removed. The verbs print through `console`,
so `DriverPorts.console` is wired to `console.print` (`ports.console(...)`). The command module's
`dispatch_batch(target, facts, judgements, batch, **kwargs)` passes `command_ports()` and is what
`batch_dispatch_command` and test_triage_batch_replace call. `dispatch_batch` takes `ports` as a required
keyword argument.

<!-- fr:journal kind=discovery scope=plan id=p5-port-call-frame created=2026-11-28T23:47:34+00:00 phase=5 -->
### p5-port-call-frame · discovery · A refusal raised through ports.fail was classified as `exit:call`, not the function that refused (phase 5)

`_raiser` names the innermost non-fail `fr.` frame. Since phase 1 `ports.fail` goes through the command
module's `_late` closure, named `call`, so every driver refusal from moved code was recorded as
`exit:call` (shown by `_find(command_ports(), [], "x")`). No test caught it: the boundary tests build
their exception from a stand-in function. The closure is now `_port_call` and `FAIL_HELPERS` names it, so
the cause is again the function that refused (`exit:_find`, `exit:dispatch_batch`).

<!-- fr:journal kind=discovery scope=plan id=p5-r9-second-patches created=2026-11-28T23:47:34+00:00 phase=5 -->
### p5-r9-second-patches · discovery · Second patches (R9): dispatch_batch now reads its gate and its refusals from its own module (phase 5)

test_triage_batch_replace::test_dispatch_repair_selects_real_dispatch_after_audit also patches
`_tracking_gate` and `_refuse_held` on batch_dispatch, and repoints `_repair` there (the command module no
longer has it; the stand-in takes `ports` first). The shared `no_forge` fixture of
test_triage_left_scope_verbs also patches `_tracking_gate` on batch_dispatch, so a verb that reached the
gate through dispatch_batch would still fail it. An AST pass over every test's patch targets against the
names batch_dispatch and batch_preflight now read found no other: `make_client`, `load_runner`,
`make_checkout`, `claim_env`, `_write`, `_save`, `_now_after` and `_open_checkout` are read through ports,
so their patches on the command module still land.

<!-- fr:journal kind=decision scope=plan id=p5-budget-and-tripwires created=2026-11-28T23:47:34+00:00 phase=5 -->
### p5-budget-and-tripwires · decision · triage_batch_cmd.py budget 4107 -> 3569; the forge-writes key moves; layering names the two modules (phase 5)

The command module is 3,549 lines (budget +20). The forge-writes GATED key
`triage_batch_cmd.py::_forge_writes` is now `triage/batch_dispatch.py::_forge_writes` (same guard text).
The layering test asserts batch_preflight.py and batch_dispatch.py are in its checked set (red before the
file existed) and both are under the 1,000-line cap. `_BATCH_GLOBS` already globs `batch*.py`, so both
modules are in the forge-ban and git-seam tripwires with no edit.

<!-- fr:journal kind=discovery scope=plan id=p5-docs-and-fragment-owed created=2026-11-28T23:47:34+00:00 phase=5 -->
### p5-docs-and-fragment-owed · discovery · fr docs check pages and the change fragment stay for the last phase (phase 5)

The plan puts the covering pages' stamps and `.changes/feat-batch-arch-triage-ports.yaml` in the last
phase; this phase touched neither.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t1 created=2026-11-28T23:47:34+00:00 phase=5 -->
### no-refactor-p5-t1 · discovery · no-refactor-because P5.T1 (phase 5)

the move is itself the refactor: the shared helpers moved with only the ports routing added; the cleanup is P5.T3

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p5-t2 created=2026-11-28T23:47:34+00:00 phase=5 -->
### no-refactor-p5-t2 · discovery · no-refactor-because P5.T2 (phase 5)

the move is itself the refactor: dispatch_batch and its helpers moved with only the ports routing added; the old name is a thin delegate; the cleanup is P5.T3

<!-- fr:journal kind=finding scope=plan id=p5-r1 created=2026-11-28T23:52:32+00:00 phase=5 state=open review_scope=in -->
### p5-r1 · finding [open] (reviewer: in scope) · No test pins the exit-cause fix (`_port_call` in FAIL_HELPERS by string match only) (phase 5)

`drive_errors.FAIL_HELPERS` names the command module's port forwarder `_port_call` by string. The
boundary tests use stand-in functions, so renaming or reverting it would bring `exit:call` back
with every test still green.

<!-- fr:journal kind=finding scope=plan id=p5-r2 created=2026-11-28T23:52:32+00:00 phase=5 state=open review_scope=in -->
### p5-r2 · finding [open] (reviewer: in scope) · batch_dispatch._record_missing calls module-level _probe instead of ports.probe (phase 5)

Before the move, `--repair`'s record-missing path looked `_probe` up on the command module, so a
patch of `triage_batch_cmd._probe` reached it. The direct call no longer does (an R9 hazard).

<!-- fr:journal kind=review scope=plan id=review-p5 created=2026-11-28T23:52:32+00:00 phase=5 -->
### review-p5 · review · Phase 5 review — move is AST-identical modulo ports; two in-scope findings (phase 5)

Reviewer AST-diffed every function that moved into batch_dispatch and batch_preflight. The only
changes are the ports routing, plus `batch_item_id` through `ports.work_item`, which a test
pins as equal. R9 second patches are present. The re-exports form no cycle and each name is
defined once. Layering holds and the budget drops 4107→3569. Two findings, both fixed.

<!-- fr:journal kind=finding scope=plan id=p5-r1-resolved created=2026-11-28T23:52:32+00:00 phase=5 state=fixed resolves=p5-r1 -->
### p5-r1-resolved · finding [fixed] · resolves p5-r1: No test pins the exit-cause fix (`_port_call` in FAIL_HELPERS by string match only) (phase 5)

tests/unit/test_triage_driver_ports.py gains two tests. One has the moved `_find` refuse through
`command_ports().fail` and asserts the cause is `exit:_find`. The other asserts the forwarder's
`__name__` is in FAIL_HELPERS. Both failed with `_port_call` dropped from FAIL_HELPERS and pass
with it restored.

<!-- fr:journal kind=finding scope=plan id=p5-r2-resolved created=2026-11-28T23:52:32+00:00 phase=5 state=fixed resolves=p5-r2 -->
### p5-r2-resolved · finding [fixed] · resolves p5-r2: batch_dispatch._record_missing calls module-level _probe instead of ports.probe (phase 5)

`_record_missing` now calls `ports.probe(owner_repo, batch, launch)`, which is wired to the
command module's `_probe`, as the code did before the move. The unused import is gone. ruff,
mypy, and the replace/verbs/left-scope/boundary/ports/budget tests pass (194 passed).

<!-- fr:journal kind=decision scope=plan id=p6-adopt-module created=2026-11-29T00:15:36+00:00 phase=6 -->
### p6-adopt-module · decision · batch_adopt.py (704 lines) holds adopt_batch, its seven helpers and the adopter/message/PR helpers; the command module keeps ADOPT_LIST_RUNNER and the list verb (phase 6)

Moved: `adopt_batch`, `_adopt_event`, `_say_session`, `_say_tail`, `_adopt_tail_steps`,
`_run_adopt_steps`, `_refuse_agent_elsewhere`, `_adopt_from_default`, `_adopter`, `_ADOPTER_METHODS`,
`supersede_comment`, `HOLD_LINES`, `adopt_message`, `_open_prs`, `_untrusted`, `_pr_time`, with the
`fr.isolation.adopt` and `rename_branch` imports they use. Every helper that refuses or prints takes
`ports` first; `adopt_batch` takes it as a required keyword, like `dispatch_batch`. The command module
imports `HOLD_LINES`, `_adopter`, `_pr_time`, `_untrusted` and `adopt_message` back (the list verb, the
PR-trust reads at two other sites and tests call them by that name) and its `adopt_batch(target, facts,
judgements, batch, **kwargs)` passes `command_ports()`. `ADOPT_LIST_RUNNER` stays: only the list reads it.
An AST diff of every moved function against the old body, with `ports.x` mapped back to `_x` and the
`ports` argument dropped, shows only the docstring of `_adopter` and the two `typer.Exit` tests below.

<!-- fr:journal kind=decision scope=plan id=p6-is-refusal-port created=2026-11-29T00:15:36+00:00 phase=6 -->
### p6-is-refusal-port · decision · DriverPorts gains is_refusal, wired to isinstance(exc, typer.Exit); the exit-code-0 test stays in the moved code (phase 6)

`_run_adopt_steps` told a refusal apart with `isinstance(exc, typer.Exit)`, and re-raised an exit
with code 0. It now asks `ports.is_refusal(exc)` and reads `getattr(exc, "exit_code", None) == 0`,
so the moved module names no typer. `command_ports()` wires `is_refusal` with a lambda over
`typer.Exit` (not a `_late` lookup: there is no command-module name to patch).

<!-- fr:journal kind=discovery scope=plan id=p6-annotations created=2026-11-29T00:15:36+00:00 phase=6 -->
### p6-annotations · discovery · Two annotations differ from the old bodies: a work item is `Any`, not `WorkItem` (phase 6)

`_say_session`, `_say_tail` and `_adopt_tail_steps` typed `probe: WorkItem` (fr_dispatch, imported only
under TYPE_CHECKING in the command module). `fr/triage` may not import fr_dispatch, so they say
`Any`, as `DriverPorts.work_item` already does.

<!-- fr:journal kind=discovery scope=plan id=p6-r9-second-patches created=2026-11-29T00:15:36+00:00 phase=6 -->
### p6-r9-second-patches · discovery · Second patches (R9): the moved adopt body reads rename_branch, enter_workspace, derive_batch_stage and its gate from batch_adopt (phase 6)

An AST pass over every test's patch targets against the names batch_adopt.py binds found five:
(1) `rename_branch` in test_triage_batch_adopt.py's `rename` fixture and (2) `enter_workspace` in
test_triage_batch_adopt_default.py now patch `batch_adopt` INSTEAD of the command module (the command
module no longer imports either; patching it would raise). (3) `derive_batch_stage` in two tests of
test_triage_batch_adopt.py (a merged and an obsolete batch) is patched on `batch_adopt` too, beside the
command module and `wave_driver_snapshot`. (4) the shared `no_forge` fixture of
test_triage_left_scope_verbs.py also patches `_tracking_gate` on `batch_adopt`, so an adopt that
reached the gate would still fail it. Not second-patched, because they are read through ports or by the
command layer: `make_client`, `load_runner`, `make_checkout`, `_open_checkout`, `_save`, `_write`,
`_now_after` (ports), `workspace_containing` (test_triage_adopt_list: the list verb stays in the
command module). test_triage_batch_adopt.py also imports `NO_APPROVAL_LINE` from batch_dispatch, since
the command module no longer imports it.

<!-- fr:journal kind=decision scope=plan id=p6-tripwires created=2026-11-29T00:15:36+00:00 phase=6 -->
### p6-tripwires · decision · Layering names batch_adopt.py; the two adopt forge-write keys move; the budget drops 3569 -> 2952 (phase 6)

test_triage_driver_layering asserts batch_adopt.py is in its checked set (red before the file existed;
its NAMED tuple already listed it) and under the 1,000-line cap. `_BATCH_GLOBS` globs `batch*.py`, so
the forge ban and the git seam cover it with no edit; the forge-writes GATED keys
`triage_batch_cmd.py::adopt_batch._comment` and `._create` are now
`triage/batch_adopt.py::adopt_batch.<fn>`, same guard text. The command module is 2,932 lines and its
budget 2,952 (+20), with a comment naming #1520 step 6.

<!-- fr:journal kind=decision scope=plan id=p6-docs created=2026-11-29T00:15:36+00:00 phase=6 -->
### p6-docs · decision · Five pages stamped, none edited: they name no moved code or the old class in prose; AGENTS.md rewritten (phase 6)

docs/explainers/fr-triage.md, fr-wave-driver.md, index.md, docs/herdr-control-sessions.md and
docs/reference/cli.md list triage_batch_cmd.py or triage code only under `covers:`; none names
`_Driver`, `dispatch_batch`, `adopt_batch` or the module as the driver's home. Each got a `reviewed:`
note dated 2026-11-29. `fr docs check --base origin/main` reports 33 pages current. cli.md's generated
blocks were not touched (`sync-readme.py --check` is clean). AGENTS.md gains a paragraph on
`WaveDriver`, the mixins, `DriverPorts`, `command_ports()` and the three batch modules, and its two
stale mentions are fixed (`_Driver.queue_only` -> `WaveDriver.queue_only`, and `dispatch_batch`'s
home). The fragment is `.changes/feat-batch-arch-triage-ports.yaml` (patch).

<!-- fr:journal kind=discovery scope=plan id=p6-no-unread-ports created=2026-11-29T00:15:36+00:00 phase=6 -->
### p6-no-unread-ports · discovery · No DriverPorts field is unread: test_triage_driver_ports passes with is_refusal added (phase 6)

The only field phase 6 adds is `is_refusal`, read by `_run_adopt_steps`. Nothing else became unread
with adopt's move: every effect it reads was already a port.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t1 created=2026-11-29T00:15:36+00:00 phase=6 -->
### no-refactor-p6-t1 · discovery · no-refactor-because P6.T1 (phase 6)

the move is itself the refactor: adopt_batch and its helpers moved with only the ports routing added (an AST diff against the old bodies shows nothing else); the old name is a thin delegate; the cleanup is P6.T3

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p6-t2 created=2026-11-29T00:15:36+00:00 phase=6 -->
### no-refactor-p6-t2 · discovery · no-refactor-because P6.T2 (phase 6)

docs, AGENTS.md and the fragment only; no code to clean

<!-- fr:journal kind=finding scope=plan id=p6-r1 created=2026-11-29T00:32:58+00:00 phase=6 state=open review_scope=in -->
### p6-r1 · finding [open] (reviewer: in scope) · AGENTS.md says every listed module stays under 1,000 lines, but the layering test exempts operator_entries.py (phase 6)

The new AGENTS.md paragraph lists `operator_entries.py` among the modules that "each stay under
1,000 lines". `test_triage_driver_layering.py` leaves it out of `capped`, as spec R8 does.

<!-- fr:journal kind=finding scope=plan id=p6-r2 created=2026-11-29T00:32:58+00:00 phase=6 state=open review_scope=in -->
### p6-r2 · finding [open] (reviewer: in scope) · triage_batch_cmd re-exports HOLD_LINES, _pr_time and adopt_message only for tests, against R5 (phase 6)

The command module imports `HOLD_LINES`, `_pr_time` and `adopt_message` as `X as X` even though its
own code uses none of them. Only four test modules read them there.

<!-- fr:journal kind=finding scope=plan id=p6-r3 created=2026-11-29T00:32:58+00:00 phase=6 state=open review_scope=in -->
### p6-r3 · finding [open] (reviewer: in scope) · the adopt_batch delegate takes **kwargs Any, so the verb's call is not type-checked (phase 6)

The command module's `adopt_batch` delegate, and phase 5's `dispatch_batch` delegate, forward
`**kwargs: Any`. mypy can then no longer check a call against the real keyword signature.

<!-- fr:journal kind=review scope=plan id=review-p6 created=2026-11-29T00:32:58+00:00 phase=6 -->
### review-p6 · review · Phase 6 review — adopt move is AST-identical modulo ports; three low in-scope findings (phase 6)

The reviewer AST-diffed the 15 moved adopt helpers. The only differences are the ports routing,
`ports` taken first, and `WorkItem` annotations becoming `Any`. `is_refusal` is equivalent to the
old `isinstance(exc, typer.Exit)`, including exit code 0. The R9 patches are repointed. Layering
and the budget hold. The AGENTS.md claims check out apart from p6-r1. The five pages were rightly
re-stamped only, and the fragment is valid. Three findings, all fixed.

<!-- fr:journal kind=finding scope=plan id=p6-r1-resolved created=2026-11-29T00:32:58+00:00 phase=6 state=fixed resolves=p6-r1 -->
### p6-r1-resolved · finding [fixed] · resolves p6-r1: AGENTS.md says every listed module stays under 1,000 lines, but the layering test exempts operator_entries.py (phase 6)

AGENTS.md now says "each but `operator_entries.py` stays under 1,000 lines".

<!-- fr:journal kind=finding scope=plan id=p6-r2-resolved created=2026-11-29T00:32:58+00:00 phase=6 state=fixed resolves=p6-r2 -->
### p6-r2-resolved · finding [fixed] · resolves p6-r2: triage_batch_cmd re-exports HOLD_LINES, _pr_time and adopt_message only for tests, against R5 (phase 6)

The three re-exports are gone from triage_batch_cmd.py. test_timestamp_callers,
test_merge_train_label_board, test_tripwire_approval_label_prose and test_triage_batch_adopt now
import them from `fr.triage.batch_adopt`.

<!-- fr:journal kind=finding scope=plan id=p6-r3-resolved created=2026-11-29T00:32:58+00:00 phase=6 state=fixed resolves=p6-r3 -->
### p6-r3-resolved · finding [fixed] · resolves p6-r3: the adopt_batch delegate takes **kwargs Any, so the verb's call is not type-checked (phase 6)

Both delegates, `adopt_batch` and `dispatch_batch`, spell out their keyword parameters and pass
them on explicitly, so mypy checks every call. mypy is clean on 506 files. The module grew to
2959 lines, so the budget moved 2952 → 2979 (+20 headroom), with the reason in the budget comment.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-11-29T00:39:52+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · fr-wave-driver.md covers: omits the moved wave_driver*.py and batch_dispatch.py, so driver changes there no longer trigger the page's currency check

docs/explainers/fr-wave-driver.md:12-19 covered commands/triage_batch_cmd.py but none of fr/triage/wave_driver*.py, batch_dispatch.py, batch_preflight.py; herdr-control-sessions.md's batch*.py glob misses wave_driver*.py.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1 created=2026-11-29T00:39:52+00:00 state=open review_scope=in -->
### l-simplicity-r1 · finding [open] (reviewer: in scope) · triage_batch_cmd.py `_forge_writes` delegate (and its `_forge_writes_of` import) has no caller

No source or test reaches the delegate; batch_dispatch and batch_adopt call their own `_forge_writes(ports, ...)`.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2 created=2026-11-29T00:39:52+00:00 state=open review_scope=in -->
### l-simplicity-r2 · finding [open] (reviewer: in scope) · triage_batch_cmd.py `_with_event as _with_event` re-export is unused

Neither the module nor any test reads it; its users import it from batch_preflight.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-11-29T00:39:52+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · wiring test checks names resolve, not that each port maps to the right name; non-_late ports unchecked

`now=_late("_now_after")` would pass; `is_refusal` and the cast-wrapped `session_supports` were skipped.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-11-29T00:39:52+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · fake-ports pass runs one scenario and unanswered ports return None silently; ports.fail never driven through fakes

Every port without an answer returned None, so a mixin calling a new port got None instead of failing; no fake-ports pass reached a refusal.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-11-29T00:39:52+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · is_refusal port has no test

`rg is_refusal tests` was empty; batch_adopt.py:536,540 branches on it.

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-11-29T00:39:52+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · R9 second patches are per-test; no tripwire catches a future patch of only triage_batch_cmd

A test that patches only the command module for a name only the moved modules read is a silent no-op.

<!-- fr:journal kind=review scope=plan id=review-lenses created=2026-11-29T00:39:52+00:00 -->
### review-lenses · review · Lens review — docs-accuracy, simplicity, tests over the whole diff; seven in-scope findings, all fixed

Three reviewers each reviewed the whole diff aae14647..HEAD under a single lens, and checked the
run's shape file. Docs accuracy found the five re-stamped pages true, plus one covers gap.
Simplicity found two pieces of dead code in the command module; every port, DriverState field
and other re-export is used. Tests found four gaps in the move's own guards.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-11-29T00:39:52+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: fr-wave-driver.md covers: omits the moved wave_driver*.py and batch_dispatch.py, so driver changes there no longer trigger the page's currency check

fr-wave-driver.md covers now lists fr/triage/wave_driver*.py, batch_dispatch.py and batch_preflight.py; herdr-control-sessions.md adds wave_driver*.py. Each page's reviewed note says so; `fr docs check --base origin/main`: 33 pages current.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r1-resolved created=2026-11-29T00:39:52+00:00 state=fixed resolves=l-simplicity-r1 -->
### l-simplicity-r1-resolved · finding [fixed] · resolves l-simplicity-r1: triage_batch_cmd.py `_forge_writes` delegate (and its `_forge_writes_of` import) has no caller

The delegate and its import are deleted; mypy clean. The module is 2952 lines and its budget moved 2979 → 2972.

<!-- fr:journal kind=finding scope=plan id=l-simplicity-r2-resolved created=2026-11-29T00:39:52+00:00 state=fixed resolves=l-simplicity-r2 -->
### l-simplicity-r2-resolved · finding [fixed] · resolves l-simplicity-r2: triage_batch_cmd.py `_with_event as _with_event` re-export is unused

The re-export line is deleted; ruff and mypy clean.

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-11-29T00:39:52+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: wiring test checks names resolve, not that each port maps to the right name; non-_late ports unchecked

tests/unit/test_triage_driver_ports.py adds test_each_port_is_wired_to_its_own_name: every `_late` port's looked-up name is `<field>` or `_<field>`, with three named exceptions, and every DriverPorts field is either wired or in the is_refusal set. Rewiring `now` to `_now_after` makes it fail (checked). It also adds test_a_late_port_calls_its_name_on_the_module_at_call_time: each single-name `_late` port is patched to a sentinel and called, so the lookup at call time and the arguments passed are both asserted. `_wired_paths` now unwraps `cast(...)`, so session_supports is covered.

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-11-29T00:39:52+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: fake-ports pass runs one scenario and unanswered ports return None silently; ports.fail never driven through fakes

FakePorts is strict: a port with no declared answer raises, and the None-answer ports the pass uses are named in `SILENT`. A second pass, test_a_pass_refuses_an_unknown_batch_through_the_fail_port, drives the execute mixin's `_find` to a refusal through the fake `fail` port. The queue, recovery and export mixins keep their coverage through the existing driver suites over command_ports(), which the call-through test now pins.

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-11-29T00:39:52+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: is_refusal port has no test

test_is_refusal_is_true_for_every_exit_and_false_for_anything_else covers Exit(0), Exit(2), RuntimeError and SystemExit. The exit_code==0 branch in _run_adopt_steps is unchanged from the old isinstance check (phase 6 AST review).

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-11-29T00:39:52+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: R9 second patches are per-test; no tripwire catches a future patch of only triage_batch_cmd

New tests/unit/test_triage_r9_patch_guard.py. It reads every test module and requires each name patched on triage_batch_cmd (object or dotted-string form, any alias) to be read by the command module itself (a bare name or a `_late` port) or by another package module through its alias (`batch.one_pass`), or else patched by the same test module on another module. Four planted cases prove it reports and accepts the right shapes.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved-2 created=2026-11-29T00:41:49+00:00 state=fixed resolves=p2-r1 -->
### p2-r1-resolved-2 · finding [fixed] · resolves p2-r1: _BATCH_GLOBS (tests/unit/test_forge_adapter_batch_ops.py:382) did not yet match wave_driver*.py; the plan deferred it to phase 4

Fixed on this branch: _BATCH_GLOBS in tests/unit/test_forge_adapter_batch_ops.py gained packages/fr/src/fr/triage/wave_driver*.py in phase 2.

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved-2 created=2026-11-29T00:42:06+00:00 state=fixed resolves=p1-r5 -->
### p1-r5-resolved-2 · finding [fixed] · resolves p1-r5: _find refuses through _fail and _config_fresh prints through err_console, but the spec called both pure; R5 must give them ports

Fixed on this branch: R5 was amended and both helpers now take ports — batch_preflight._find(ports, ...) refuses through ports.fail and wave_driver_reach._config_fresh(ports, ...) prints through ports.err_console.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved-2 created=2026-11-29T00:42:15+00:00 phase=1 state=open resolves=p1-r6 tracked_by=https://github.com/derio-net/super-fr/issues/1801 -->
### p1-r6-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1801] · resolves p1-r6: _post_merge's also-branch reads datetime.now(UTC) directly instead of the clock port (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1801.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved-2 created=2026-11-29T00:42:15+00:00 phase=1 state=open resolves=p1-r7 tracked_by=https://github.com/derio-net/super-fr/issues/1802 -->
### p1-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/1802] · resolves p1-r7: operator_entries' driver functions are outside the drive-pass boundary tripwire, whose ports.fail check would not match driver.ports.fail (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/1802.
