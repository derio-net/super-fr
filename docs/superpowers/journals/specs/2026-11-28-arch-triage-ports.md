<!-- fr:journal-schema=4 -->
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
