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
