```
packages/fr/src/fr/triage/                      (the driver: one gate-blocker check, R1-R5)
  ledger.py               ~ read_cursors: malformed cursor -> TriageError              R4
                          ~ gated_rows_at(blockers=True): journal + runbook paths in the
                            snapshot, one exit fold, blockers / blockers_unknown       R1
  pr_gates.py             ~ gate-pass only when the instance's blockers are known & empty R2
                          + gate-held: names open items and the walker                 R3
  batch_drive_types.py    ~ GateLedger + blockers fields; ActionKind + "gate-held"
  wave_driver_snapshot.py ~ batch route reads blockers   (triage_drive_loose.py: loose route)
  wave_driver_execute.py  ~ gate-held reported once, writes nothing
  kanban.py, lanes.py     ~ gate-held phrase; Tester hint names steps and rows          R5
packages/fr/src/fr/ops/holds.py   ~ gate_items/gate_blockers(exit_=)

packages/fr/src/fr/ops/gate.py                  (DevOps stage)
  ~ _passed: host state only; _existing_pass re-checks a label it never recorded       R6
  ~ stage 3: never rewrites a pushed branch; push-window finish on the verified head   R9
  ~ _say_done / held read: any exception -> one line, exit 2                          R10
  ~ stage 1: stealth+devcontainer refusal, pin first, gap check at the pin            R7 R13a
  ~ every head reader -> placement.exclusions(); finish/publish/stage 3/8 by placement R7 R14
packages/fr/src/fr/ops/
  placement.py            + locate_run (quiet: every feature; stealth: --stealth ref)  R11 R12
                          + ArtifactCheckout (fetch, fast-forward under the lock)
                          + ensure_pin / exclusions / record_pin (--artifact-pin)      R7 R8
                          + reuse_problem, devcontainer stealth refusal                R13 R13a
  placement_writes.py     + commit only the stage's own paths; no push before stage 3; R14
                            fr archive --branch, no housekeeping PR
  refresh.py              ~ quiet/stealth: diff against the artifact branch, fast-forward
                            to exactly the diffed tip, MAX_MOVES                        R15
  trust.py                + artifact: entries for the plan files and .fr/ops.yaml      R16
packages/fr/src/fr/commands/
  ops_gate_cmd.py, tester_cmd.py  ~ no quiet refusal; --stealth, --artifact-pin        R17
  closeout_cmd.py         ~ outcome --artifact-pin (hidden) excludes the pin's walks
  isolation_cmd.py        + --acts-for
  gate_cmd.py             ~ find_run moved to fr.run.cursors (re-exported)
  ops_cmd.py              ~ trust fingerprint adds trust.artifact_tree (CLI half of R16)
packages/fr/src/fr/isolation/   acts_for.py (+), types.py, local.py (marker + state
                          acts_for / artifact_checkout, same-path mount), hostworktree, external
packages/fr/src/fr/placement/
  quiet.py                ~ quiet_space acts for a feature only when R13 holds (slug = a
                            run's plan slug, OWNER names the branch); never falls back  R13
  recorded.py             + in a container only: the recorded fr worktree path         R13a
  stealth.py              ~ stealth_space acts for a feature; never a recorded path
packages/fr/src/fr/run/cursors.py  + find_run, RunLookupError, RunNotFoundError
packages/fr/src/fr/journal/model.py + journal_read_rels (relative read paths for head and pin readers)

evidence boundary inside a gate stage
  repo           exclude what the pinned PR head carries
  quiet/stealth  exclude PR head  U  what the artifact pin carries (pin = artifact tip
                 fetched before stage 1 reads anything; refusals exit 2, never empty)
```
