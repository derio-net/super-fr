# Plan: the triage wave driver takes its effects through ports and moves into fr/triage

Spec: `docs/superpowers/specs/2026-11-28-arch-triage-ports-design.md` (#1520). There are six
phases, one per step of #1520. Each phase leaves the whole suite green on its own.

1. **Ports, nothing moves.** `DriverPorts` goes in `fr/triage/wave_driver_ports.py`.
   `triage_batch_cmd.command_ports()` is the composition root. Each of its fields looks the
   name up on the command module at call time, so every existing patch of a command-layer name
   keeps working. The driver reads every effect through `self.ports`, and
   `operator_entries.py` stops importing `fr.commands`. The layering test, the explicit-ports
   pass and the `ports.fail` boundary check land in this phase.
2. **Export mixin** (`wave_driver_export.py`).
3. **Reach and lease, snapshot, and reads mixins** (`wave_driver_reach.py`,
   `wave_driver_snapshot.py`, `wave_driver_reads.py`).
4. **Execute, recovery and queue mixins, then `WaveDriver`** (`wave_driver.py`). The
   tripwires keyed on `_Driver` move with the class, and the forge ban's globs gain
   `wave_driver*.py`.
5. **`dispatch_batch`** moves into `batch_dispatch.py`, with the shared preflight in a new
   `batch_preflight.py`.
6. **`adopt_batch`** moves into `batch_adopt.py`. This phase also updates AGENTS.md and the
   five covering pages, and adds the change fragment.

Every phase lowers the budget of `triage_batch_cmd.py`. Some tests patch a name that the
command module only re-imports from `fr.triage`. Such a test also patches the name where the
moved code now reads it (spec R9), and each phase lists those tests in its step record.
