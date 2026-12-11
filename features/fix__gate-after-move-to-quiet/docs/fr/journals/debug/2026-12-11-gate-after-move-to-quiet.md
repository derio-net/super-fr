<!-- fr:journal-schema=5 -->
# Journal: 2026-12-11-gate-after-move-to-quiet

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-11T14:54:18+00:00 -->
### repro-1 · repro · t

b

<!-- fr:journal kind=repro scope=debug id=repro-2 created=2026-12-11T14:54:41+00:00 -->
### repro-2 · repro · After move-to-quiet the cut-over gate cannot continue in its ops workspace

(repro-1 is an empty placeholder written by mistake; this is the repro.) fr ops gate --run 2026-12-07-cutover, stage 4: move-to-quiet ran fr placement move --to quiet, which succeeded (origin fr c5453fc08, fr-config 8415ddc42, switch quiet). The apply then ran fr acceptance status in the ops workspace chore/ops-2026-12-07-cutover, which refused: "placement drift: this workspace was set up under placement: repo … run fr placement migrate-branch". Every later fr command there refuses the same way, so no later stage can run.

<!-- fr:journal kind=root-cause scope=debug id=rc-split-plan created=2026-12-11T14:54:52+00:00 -->
### rc-split-plan · root-cause · The move files a run cursor and its plan in different feature roots; the gate reads the plan beside the cursor

placement/move.py _owner gives a run cursor to the run branch (feat/quiet-cutover, features/feat__quiet-cutover) and its plan, plan journal and spec to moved/<spec slug> (features/moved__2026-12-09-quiet-cutover). ops/placement.py plan_dir under quiet reads <run feature root>/<plan_rel>, which does not exist, so the gate finds no ops. plan_dir also refuses while the ops workspace holds plan_rel, and main holds it until land-removal, a later op of this same gate.

<!-- fr:journal kind=root-cause scope=debug id=rc-records-left-behind created=2026-12-11T14:55:02+00:00 -->
### rc-records-left-behind · root-cause · The ops branch records never reach fr

The ops branch holds about 95 journal lines main never had: op records including the rehearse-cutover proof, and op-trust entries. The move copies from the default ref only, so the fr copy of journals/plans/2026-12-07-cutover.md lacks them. Under quiet the gate reads evidence from fr, so rehearse-cutover would read OPEN again.

<!-- fr:journal kind=root-cause scope=debug id=rc-workspace-placement created=2026-12-11T14:55:13+00:00 -->
### rc-workspace-placement · root-cause · A gate ops workspace keeps the placement it was set up under; the gate has no hand-over when its own op moves the repo

The marker records placement: repo; after the switch reads quiet every fr command there refuses (drift guard, R28). Under quiet ops/placement.py reuse_problem also wants the workspace brought up with --acts-for the owner branch. HostGateState (stages [1,3], head on the ops branch) has no notion of the placement changing mid-run.
