```
packages/fr/src/fr/triage/                 (lines, as delivered)
+ wave_driver_ports.py      475  DriverPorts (frozen; forge/git/runner, clock, state+sync, work
+                                started, output, fail, is_refusal), RunnerLike, Closer/Inspector/
+                                Messenger/RestarterLike, SessionSupports, DriverState protocol
+                                (immutable defaults for mixin-assigned fields)
+ wave_driver.py            183  class WaveDriver(ReachMixin, SnapshotMixin, ReadsMixin,
+                                  ExecuteMixin, RecoveryMixin, QueueMixin, ExportMixin):
+                                  __init__(…, ports: DriverPorts), accessors
+ wave_driver_items.py      127  closeout / collected work-item builders, _cursors
+                                (split out: QueueMixin calls them; in wave_driver.py = a cycle)
+ wave_driver_reach.py      406  reaching out, the lease, _fresh_config(ports, …)
+ wave_driver_snapshot.py   580  snapshot, first half
+ wave_driver_reads.py      691  snapshot, second half
+ wave_driver_execute.py    898  execute; calls dispatch_batch(…, ports=self.ports) directly
+ wave_driver_recovery.py   540  conflict hand-back, conflict probe, red recovery
+ wave_driver_queue.py      941  the wave merge queue
+ wave_driver_export.py     341  archive conflicts, state export, pure helpers
+ batch_preflight.py        205  refusals/claims shared by dispatch, adopt, the driver, verbs;
+                                _find, _host_of, _replace, _orchestrator, _with_runner
+ batch_adopt.py            704  adopt_batch(…, ports) + the 15 helpers only it reaches
~ batch_dispatch.py   433 → 952  + dispatch_batch(…, ports), _recovery, _repair, _reservation,
~                                _forge_writes, ForgeReadError, RunnerDispatchError
~ operator_entries.py       520  driver.ports.now / queue_writer / event_writer / say;
~                                no fr.commands (exempt from the 1000-line cap, as before)
~ drive_errors.py                FAIL_HELPERS skips the port forwarder `_port_call`
packages/fr/src/fr/commands/
~ triage_batch_cmd.py 8318 → 2959  command_ports() (_port_call: call-time lookups) = the
=                                composition root; build_driver, one_pass, pass_exit,
=                                replace/recovery stay; typed thin delegates (dispatch_batch,
=                                adopt_batch, _find, _probe, _tracking_gate, _fresh_config…)
-                                _Driver class body, dispatch/adopt bodies, moved helpers
~ triage_drive_loose.py          types against WaveDriver
tests/unit/
+ triage_driver_helpers.py       make_driver(...) → WaveDriver(..., ports=command_ports())
+ test_triage_driver_layering.py AST: no fr.commands / fr_dispatch / typer in every moved
+                                module (planted cases); ≤1000 lines; WaveDriver.__bases__ pinned
+ test_triage_driver_ports.py    one pass on explicit fake ports; every _late name resolves;
+                                a refusal through ports.fail names its refuser (exit:_find)
~ test_tripwire_module_budget.py triage_batch_cmd 6637 → 2979, one comment per step
~ test_tripwire_forge_writes.py, test_triage_drive_pass_boundary.py, test_forge_adapter_batch_ops.py
~                                keys/classes/globs follow the moved code (wave_driver*, batch*)
~ R9 second patches              each moved name a test patches is patched where it is read
docs: AGENTS.md (fr/triage paragraph, WaveDriver.queue_only); five pages re-stamped;
      .changes/feat-batch-arch-triage-ports.yaml (patch)
```
