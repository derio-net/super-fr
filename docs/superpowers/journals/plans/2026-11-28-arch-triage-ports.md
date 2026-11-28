<!-- fr:journal-schema=4 -->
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
