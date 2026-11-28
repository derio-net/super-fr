# The triage driver takes its effects through ports, then moves into fr/triage

Issue: derio-net/super-fr#1520 (slice (b) of the #1318 review, section 6.2 of
`docs/superpowers/audits/2026-11-16-architecture-review.md`). P3 refactor: no behaviour
change.

## Background

Slice (b) of the #1318 architecture review (section 6.2 of
`docs/superpowers/audits/2026-11-16-architecture-review.md`), issue #1520. The other #1318
slices have landed: #1515 (run write ledger), #1517 and #1521 (`isolation/local.py`), #1518
(`plan_ops.py`), #1519 (run verdict). Their specs set the pattern this one follows: a refactor
with no behaviour change, the moved names public in their new modules, no compatibility
re-export, a budget lowered at each move, and CI unit tests as the proof.

Measured at `aae14647d` (this branch's base):

- `packages/fr/src/fr/commands/triage_batch_cmd.py` is 8,318 lines. Its budget in
  `tests/unit/test_tripwire_module_budget.py` is 8,320.
- `class _Driver` spans `triage_batch_cmd.py:4138-7973`, which is 3,835 lines and 125
  methods. It has grown about 700 lines since the issue was filed. Its section banners split
  it as follows: `__init__` and accessors 4138-4267 (130 lines), reaching out 4268-4350 (83),
  the lease 4351-4517 (167), snapshot 4518-5560 (1,043), execute 5561-6380 (820), conflict
  hand-back 6381-6421 (41), the conflict probe 6422-6513 (92), red recovery 6514-6867 (354),
  the wave merge queue 6868-7713 (846), archive conflicts 7714-7828 (115), and state export
  7829-7973 (144).
- The class body reads about 50 module-level names of the command module. An AST pass over
  the class finds these:
  - effects defined in the same file: `make_client` (:420), `make_checkout` (:611),
    `load_runner` (:675), `_save` (:820), `recollect` (:3838), `_now` (:3895), `_now_after`,
    `_installed_version` (:3943), `_write`, `queue_writer`, `event_writer`, `_save_marker`,
    `claim_env`, `ci_none_at`, `dispatch_batch` (:2191), `_probe`, `_probe_forge`,
    `_open_checkout`, `_read_comments`, `read_repo`, `pr_branches`, `patch_id_reader`,
    `_live_head_prs`, and `_checkout_refusal`;
  - pure helpers defined in the same file: `_find`, `_chosen`, `_covers`, `_closeout_head`,
    `_closeout_item`, `_collected_item`, `_config_fresh`, `_fresh_config`, `_cursors`,
    `_host_of`, `_ignored_count`, `_ignored_note`, `_judge`, `_no_patch_id`, `_op_repo`,
    `_orchestrator`, `_pinned`, `_replace`, `_settled`, `_with_runner`, the module constants
    `SINGLE_PASS_RESUME`, `_GATE_WRITE_FAILURES`, `_LIVE_READ_ACTIONS` and `_REPORTED_AS`, and
    the classes `ForgeReadError`, `DefaultBranchUnknown`, `LeaseTerms`, `SinglePass` and
    `RunnerDispatchError`;
  - names from other command modules: `triage_cmd._load_state`, `fetch_now`, `push_now`,
    `plan_paced_pass`, `console` and `err_console` (`err_console.print` is called 10 times in
    the class); `triage_drive_loop._say` (21 uses), `_emit` and `_log`;
    `triage_drive_loose.act_loose` and `loose_ledgers`; and
    `triage_kanban_cmd.probe_item`, `try_load` and the module itself (5 uses);
  - `fr_dispatch`: `WorkItem` and the session protocols `SessionCloser`, `SessionInspector`,
    `SessionMessenger` and `SessionRestarter`, imported inside methods on 11 lines, plus 2
    more in the closeout item builders at :8056 and :8113.
- Tests call `monkeypatch.setattr` on the command module about 250 times across 69 files
  (`load_runner` 32, `make_client` 22, `_now` 21, `make_checkout` 15, `recollect` 11, `_save`
  6, `drive_pass` 6, `_installed_version` 5, and others). 30 tests construct `_Driver(...)`
  directly, 4 go through `build_driver` (:8136), and 22 test files name `_Driver`.
- `fr.triage.driver` already defines `Driver`, the host/cloud adapter protocol
  (`fr/triage/driver.py:40`). The class that moves therefore cannot also be called `Driver`.
- `fr/triage/operator_entries.py` holds driver methods moved out earlier. It still imports
  the command layer lazily (`:75-76`, `:355`, `:386`, `:416-417`) for `_now`, `queue_writer`
  and `_say`.
- `triage_drive_loose.py:21` imports `_Driver` for its type hints.
- `dispatch_batch` (:2191-2404) and `adopt_batch` (:2482) are module functions. The driver
  calls `dispatch_batch` (:6140) and `batch_dispatch_command` calls it (:2175). The batch
  verbs call `adopt_batch` (:3227). `fr/triage/batch_dispatch.py` (433 lines) already holds
  the pure half of dispatch.
- Six pages `.fr/docs.yaml` names cover these files: `docs/explainers/fr-triage.md`,
  `docs/explainers/fr-wave-driver.md`, `docs/explainers/fr-audit.md`,
  `docs/explainers/index.md`, `docs/herdr-control-sessions.md` and `docs/merge-protection.md`.

The operator settled four questions in the brainstorm. This PR carries all six steps of #1520.
`build_driver` is the composition root that fills the ports from the command module's names,
so existing patches keep working. The driver splits by section into modules of at most about
1,000 lines. Verification follows the sibling slices.

## Requirements

R1. A new module `packages/fr/src/fr/triage/batch_driver_ports.py` defines `DriverPorts`, a frozen dataclass with one field per command-layer effect the driver, `operator_entries.py`, `dispatch_batch` and `adopt_batch` use. The fields fall into five groups: forge, git and runner (`make_client`, `make_checkout`, `load_runner`, `work_item` (builds an `fr_dispatch` `WorkItem`), `session_supports` (answers whether a session object implements a named protocol: `closer`, `inspector`, `messenger` or `restarter`), and the probes and readers listed in the Background); the clock (`now`, `now_after`); state and sync (`save`, `write`, `load_state`, `fetch_now`, `push_now`, `queue_writer`, `event_writer`, `save_marker`, `recollect`, `installed_version`, `claim_env`, `ci_none_at`); work the driver starts (`dispatch_batch`, `drive_pass`, `plan_paced_pass`, `act_loose`, `loose_ledgers`, the kanban `probe_item`, `try_load`, `write_board`, `publish` and `one_line`); and output (`say`, `emit`, `log`, `warn`, `fail` (typed `NoReturn`), `console` and `err_console` print callables). The final field list is whatever the moved code reads, and no field goes unused.
R2. `triage_batch_cmd.py` is the composition root. One function in it, `command_ports()`, builds `DriverPorts`. Each field calls the command-layer name it stands for, looking that name up at call time, so a test that patches `triage_batch_cmd.<name>` (or the other command module's name) before or after the driver is built still takes effect. `build_driver` passes `command_ports()`. No other module builds ports from the command layer.
R3. The driver class moves to `packages/fr/src/fr/triage/batch_driver.py` as `BatchDriver`. That module holds `__init__` and the accessors, and composes the section mixins. `BatchDriver.__init__` takes `ports: DriverPorts` as a keyword argument, with no default, and stores it as `self.ports`. Every method that read a command-layer name or `fr_dispatch` reads it through `self.ports`.
R4. The methods move unchanged, in name and in body apart from the `self.ports.` reads, into mixin classes, one module per section group, each module at most 1,000 lines: `batch_driver_reach.py` (reaching out and the lease), the snapshot section split at a method boundary into `batch_driver_reads.py` and one further reads module, `batch_driver_execute.py` (execute), `batch_driver_recovery.py` (conflict hand-back, the conflict probe and red recovery), `batch_driver_queue.py` (the wave merge queue), and `batch_driver_export.py` (archive conflicts, state export, and the pure export helpers). A `DriverState` protocol in `batch_driver_ports.py` declares the fields and methods the mixins share, so mypy checks each mixin on its own.
R5. The pure module-level helpers, constants and exception or value classes the driver reads (listed in the Background) move to `fr/triage` beside the code that uses them. `triage_batch_cmd.py` imports the ones its own body still uses, under their existing `_`-prefixed spellings. A helper the command module no longer uses is not imported there.
R6. `operator_entries.py` reads the clock, `queue_writer` and `say` through `driver.ports`, and imports nothing from `fr.commands`.
R7. `dispatch_batch` and the preflight helpers that only it reaches move to `fr/triage/batch_dispatch.py`. `adopt_batch` and the helpers that only it reaches move to a new `fr/triage/batch_adopt.py`, taking along the `fr.isolation.adopt` imports it uses. Each takes `ports: DriverPorts` as a keyword argument. `batch_dispatch_command`, the adopt verb and the driver pass their ports. Replace and recovery (`batch_replace_command`, `_replacement_transaction`, `_recovery` and their helpers) stay in the command module, behind their own `find_spec` guard.
R8. No module R3-R7 creates or changes under `packages/fr/src/fr/triage/` imports `fr.commands` or `fr_dispatch`, at any nesting level and in any spelling. A new test, `tests/unit/test_triage_driver_layering.py`, reads each such module's syntax tree and fails on such an import. It also has a case for planted source, in the style of `tests/unit/test_run_writes_layering.py`. `_SOFT_POINTS` in `tests/unit/test_import_direction.py` is unchanged.
R9. Behaviour does not change. Every driver, dispatch and adopt test's output and effect assertions pass unchanged. `one_pass` keeps the order lease, pass, `save_pass`, along with the `--yes`/plan split, `pass_exit`'s codes 0, 1 and 3, and the claim holds. A test that patched a command-module name keeps patching it there (R2). A test that patched a pure helper that moved patches it in its new module. The 30 tests that construct `_Driver(...)` directly construct `BatchDriver` through a test helper, which passes `command_ports()`.
R10. One new test builds a `BatchDriver` with an explicit `DriverPorts` of fakes, with no `monkeypatch`, and runs one pass that reads, plans and acts through those fakes alone.
R11. Importers move to the new names: `triage_drive_loose.py` types against `BatchDriver`, and the docstrings in `fr/triage/driver.py`, `batch_drive.py` and `operator_entries.py` that name `triage_batch_cmd._Driver` name `fr.triage.batch_driver.BatchDriver`. The command module keeps no `_Driver` alias.
R12. Each move lowers the `triage_batch_cmd.py` budget in `tests/unit/test_tripwire_module_budget.py` to the module's new length plus at most 20 lines, with a comment naming #1520. No new module created here gets a budget line, because R4 caps each at 1,000 lines. A size check in the R8 test enforces that cap.
R13. The `fr/triage` paragraph of `AGENTS.md` names `batch_driver.py`, its mixin modules, `batch_driver_ports.py`, `batch_adopt.py`, and the rule that they import no command module and no `fr_dispatch`. Each page the Background names gets an edit or a `reviewed` stamp. A `patch` change fragment is added.

## Design

### Order of the work (one phase per step of #1520)

1. **Ports, nothing moves.** Add `batch_driver_ports.py` with `DriverPorts`. Add
   `command_ports()` to `triage_batch_cmd.py`. `_Driver.__init__` takes `ports`, and every
   command-layer or `fr_dispatch` read in the class body becomes `self.ports.<field>`.
   `build_driver` and a new test helper in `tests/unit/` (for example
   `tests/unit/triage_driver_helpers.py`'s `make_driver(...)`) pass `command_ports()`. The 30
   direct constructions move to that helper. `operator_entries.py` switches to
   `driver.ports`. The R10 test lands here, with the R8 test listing `operator_entries.py` and
   `batch_driver_ports.py`.
2. **Export mixin.** Archive conflicts, state export and the pure export helpers move to
   `batch_driver_export.py`. `_Driver` inherits `ExportMixin`. The budget falls.
3. **Reads mixins.** Reaching out and the lease move to `batch_driver_reach.py`. The
   snapshot section splits into `batch_driver_reads.py` and a second reads module. The budget
   falls.
4. **Executor mixins, then the class itself.** Execute, recovery and the wave merge queue
   move to their modules. `__init__` and the accessors move to `batch_driver.py` as
   `BatchDriver`. `build_driver`, `one_pass` and `pass_exit` stay in the command module (they
   are the composition root and the CLI's exit code) and are unchanged except for the class
   name. The budget falls.
5. **`dispatch_batch`** and its preflight move into `fr/triage/batch_dispatch.py` with a
   `ports` argument.
6. **`adopt_batch`** moves to `fr/triage/batch_adopt.py` with a `ports` argument.

Each step leaves the whole suite green on its own. The ports from step 1 are what keep it
green: every later move only changes where a method lives.

### Why the composition root reads names at call time

Tests patch a command-module name after the driver is built, inside a pass, as well as
before. A port that captured the function object at build time would quietly ignore those
patches. `command_ports()` builds each field as a small closure over the module attribute,
for example `make_client=lambda url: _mod().make_client(url)`, where `_mod()` returns
`sys.modules[__name__]`. That closure is the wiring of the command layer, not a forwarding
wrapper kept for compatibility. The driver itself never knows the command module exists.

### Why `session_supports` and `work_item` are ports

`fr/triage` may not import `fr_dispatch` (#1520, `_SOFT_POINTS`). The driver needs two
things from it: building a `WorkItem`, and checking `isinstance(session, SessionInspector)`
and similar. `work_item(**fields)` and `session_supports(session, "inspector")` keep both
behind the command module's existing soft point, which already guards with `find_spec`.

### Naming

`BatchDriver` and not `Driver`, because `fr.triage.driver.Driver` is already the host/cloud
adapter protocol. The mixins are `ReachMixin`, `ReadsMixin` (with a second reads mixin named
in the plan), `ExecuteMixin`, `RecoveryMixin`, `QueueMixin` and `ExportMixin`.

## Design shape

```
packages/fr/src/fr/triage/
+ batch_driver_ports.py     DriverPorts (frozen; forge/git/runner, clock, state+sync,
+                           work started, output), DriverState protocol
+ batch_driver.py           class BatchDriver(ReachMixin, ReadsMixin, Reads2Mixin,
+                             ExecuteMixin, RecoveryMixin, QueueMixin, ExportMixin):
+                             __init__(…, ports: DriverPorts), accessors
+ batch_driver_reach.py     reaching out, the lease                         (~250)
+ batch_driver_reads.py     snapshot, first half                            (≤1000)
+ batch_driver_reads_*.py   snapshot, second half                           (≤1000)
+ batch_driver_execute.py   execute                                         (~820)
+ batch_driver_recovery.py  conflict hand-back, conflict probe, red recovery (~490)
+ batch_driver_queue.py     the wave merge queue                            (~850)
+ batch_driver_export.py    archive conflicts, state export, pure helpers   (~330)
+ batch_adopt.py            adopt_batch(…, ports) + helpers only it reaches
~ batch_dispatch.py         + dispatch_batch(…, ports) + its preflight
~ operator_entries.py       driver.ports.now / queue_writer / say; no fr.commands import
~ driver.py, batch_drive.py docstrings name BatchDriver
packages/fr/src/fr/commands/
~ triage_batch_cmd.py       command_ports() (call-time lookups) = the composition root;
=                           build_driver, one_pass, pass_exit, replace/recovery stay;
-                           _Driver class body, dispatch_batch, adopt_batch, moved helpers
~ triage_drive_loose.py     types against BatchDriver
tests/unit/
+ triage_driver_helpers.py         make_driver(...) → BatchDriver(..., ports=command_ports())
+ test_triage_driver_layering.py   AST: no fr.commands / fr_dispatch in the moved modules
+                                  (planted cases); each new module ≤ 1000 lines
+ test_triage_driver_ports.py      one pass on explicit fake ports, no monkeypatch
~ 30 tests constructing _Driver(…) → make_driver(…); patches of moved pure helpers repoint
~ test_tripwire_module_budget.py   triage_batch_cmd.py budget lowered at each move
docs/  ~ six covering pages: edit or reviewed stamp       AGENTS.md  ~ fr/triage paragraph
+ .changes/feat-batch-arch-triage-ports.yaml   bump: patch
```

## Verification

strategy: none
gate: developer
settle.conflicts: report — batch arch-triage-ports: the wave driver owns this PR's mergeability
settle.ci: report — batch arch-triage-ports: the wave driver owns this PR's CI

- triage-driver-behaviour-preserved: none — the existing driver, dispatch and adopt CI unit tests run with their output and effect assertions unchanged, and a new test runs a pass on explicit fake ports
- triage-driver-layering: none — a CI unit test reads the moved modules' syntax trees, with planted-source cases
- triage-driver-in-fr-triage: none — CI tests: the module budget tripwire, the size cap, and the import tests of the new modules

## Out of scope

- #1174 (importing `triage_batch_cmd` before `fr.cli` fails on a cycle). The kanban functions
  become ports here, which may ease that issue, but this PR does not claim to fix it, and
  #1174 stays open.
- Moving `build_driver`, `one_pass`, `pass_exit`, the host loop (`triage_drive_loop.py`) or
  the replace and recovery verbs out of `fr.commands`.
- Rewriting the existing tests to pass explicit ports. The operator chose the composition
  root, so those tests keep their patches.
