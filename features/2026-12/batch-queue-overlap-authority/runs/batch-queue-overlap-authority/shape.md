```text
packages/fr/src/fr/triage/
  path_match.py          + Expected(paths, source), Unread, matches, shared_paths            (R2)
  plan_overlap.py        ~ _shared via shared_paths (plan,plan; after-match ignore kept);
                           + batch_plans: dispatched/pr-open, PR-with-files skipped, never raises (R1)
  wave_overlap.py        ~ expected_paths -> Expected (pr > plan > cited); plans map; lines name sources (R1, R2)
  batch_dispatch.py      ~ dispatch_batch reads plans -> render_brief(plans=…)                    (R1)
  wave_queue.py          ~ QueueConfig.generated/versioned; _by_readiness(behind=); _behind (R3, R4)
                           ~ QueueSnapshot.trials; trial_ejects after valid/target, one per path (R6, R7)
  queue_handback.py      + trial_actions: slot mode, batch, outside window, shares, no build/land (R5, R8)
  queue_trial.py         + trial_port over trial_conflicts; (GitError, TriageError) -> None          (R5, R8)
  queue_exec.py          ~ queue-trial -> QueuePorts.trial; trials kept beside conflicts;
                           failed trial retried; trial lines quiet (never "acted")                  (R5, R8)
  wave_driver_queue.py   ~ trial port only on a looping host driver; trials into the snapshot
  wave_driver_execute.py ~ a quiet line does not set acted
  wave_driver_snapshot.py, views.py, operator_entries.py ~ queue LivePr.files from the PR record (R3)
  batch_drive.py         ~ Snapshot.queue_trials -> queue_snapshot (held)
  queue_authority.py     + QueueAuthority, ForgeLoginAuthority                                   (R9, R10)
  wave_driver_ports.py   ~ DriverPorts.authority
  operator_entries.py    ~ _preapprove asks authority.is_operator (no `allowed` param)           (R10)
packages/fr/src/fr/commands/
  triage_queue_cmd.py    ~ requester(repo) in the same try; is_operator warning; --help #1798    (R10-R12)
  triage_batch_cmd.py    ~ suggest/create/edit pass plans; command_ports fills authority (2972/2972)
plugins/super-fr/skills/fr-triage/SKILL.md ~ not yet operator-only (#1798) (+ opencode/hermes mirrors)
docs/explainers/fr-wave-driver.md ~ plan source, order rule, trial hand-backs (looping driver only)
tests/  + path_match, queue_authority, tripwire_queue_authority, queue_trial(+_drive) ; ~ planner/exec/verbs
```

```text
order:   entries ─▶ queued (fixed) ++ fresh by readiness ─▶ behind = shares with an ahead ─▶ fresh: clear, then behind
pass N:  plan (no build/rebuild/land) ─▶ queue-trial(batch, head, target) ─▶ QueuePorts.trial ─▶ executor.trials
pass N+1: snapshot.trials ─▶ _plan_open after valid & target: same head & target? ─▶ after build conflicts
                                                       ├▶ shares a path with an earlier one? keep place
                                                       └▶ else queue-eject (found by a trial merge) ─▶ hand-back
request: queue add/remove ─▶ QueueAuthority.requester ; preapprove ─▶ QueueAuthority.is_operator
```
