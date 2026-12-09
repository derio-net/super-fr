```text
packages/fr/src/fr/
  binary_identity.py            + installed_identity(): `python -m fr --identity` (30 s, safe env) + fingerprint,
                                  else IdentityUnread(reason)
  ghclient.py, real_ghclient.py, real_ghrestclient.py
                                + rerun_failed_jobs (POST actions/runs/{id}/rerun-failed-jobs)
  archive_preview.py            ~ WRITES names rerun_failed_jobs
  ci_request.py                 ~ _gates -> gate_names (public)
  commands/
    triage_drive_loop.py        ~ _run_driver: start_code = running() (OSError: warn, never restart)
                                ~ R3 restart line per RestartCause; _loop: newer-state -> restart | refusal,
                                  never the rate-limit wait; ledger names the original class
    triage_cmd.py               + release_now(scope, target, identity) -> (outcome, reason)
    triage_batch_cmd.py         ~ ports installed_code, release_now (one line each); _installed_version gone
  triage/
    code_identity.py            + CodeIdentity, IdentityUnread, fingerprint, running, parse_identity, changed (pure)
    errors.py                   + NewerStateSchema(TriageError)
    model.py                    ~ _check_schema: an integer schema above every read one -> NewerStateSchema
    drive_errors.py             + newer_schema(exc) walk (cause, context, exception originals)
                                ~ classify: newer-schema first -> DriverRefusal("state:newer-schema", said kept)
    wave_driver.py              ~ start_code (None: never restart), RerunMemo
    wave_driver_ports.py        + RestartCause; ports installed_code, release_now
    wave_driver_recovery.py     ~ _post_merge: restart_to = RestartCause("post_merge", changed(...))
    wave_driver_reach.py        ~ release_lease -> release_now; per-outcome line (silent: pushed, local, absent)
                                ~ warn_unpushed_state (R9) on every --yes stop: clean, refusal, no lease
    state_ref.py                + release_lease_ref (base tree − lease.yaml, our lease only, CAS once)
                                + unpushed_changes (False when the base left the clone)
    gitseam.py                  + commit_tree_without (temp index, subset check)
    ci_rerun.py                 + rerun_verdict, settled, read_verdict (memo, 30-min bound),
                                  execute (already-running = wait), gates_for, *_handed_back
    batch_drive_types.py        + RerunVerdict; ActionKind "ci-rerun"; Action.runs; LivePr.rerun
    wave_driver_snapshot.py,
    wave_driver_reads.py        ~ _cancelled_only fills LivePr.rerun for failing, unhanded heads
    handback_plan.py            ~ red_actions: ci-rerun | wait | red
    batch_drive.py              ~ close-out failing branch: ci-rerun | wait | red; ci-rerun counted pending
    wave_driver_execute.py      ~ ci-rerun -> ci_rerun.execute
    kanban.py                   ~ phrase "re-run CI"
docs/explainers/fr-wave-driver.md ~ newer-state, lease, restart and re-run paragraphs; covers ci_rerun.py
docs/explainers/fr-triage.md, index.md, herdr-control-sessions.md, reference/cli.md ~ reviewed stamps
.changes/feat-batch-driver-resilience.yaml + patch
```

```text
post_merge ran ─ start_code? ─ no ─► no read, no restart
                    └ yes ─ changed(start, installed_identity()) ─ None ─► go on
                                                                 └ what ─► RestartCause(post_merge) ─► exec

pass fails ─ newer_schema(chain)? ─ no ─► classify as before
               └ yes ─► refusal state:newer-schema ─ looping & installed differs ─► RestartCause(newer-state) ─► exec
                                                    └ else ─► stop, exit 2, "install an fr that reads schema N"

stop ─ local lease ours? ─ no ─► R9 check
          └ yes ─ release_now ─ no state repo ─► local, silent
                               └ ref holds no lease ─► absent, silent
                               └ another holder's ─► foreign ─► warn "not this driver's"
                               └ ours ─► base tree − lease.yaml ─ CAS once ─► pushed | lost(why)
refusal stop ─► lease kept
every --yes stop ─► R9: local REF_FILES ≠ base tree, or cannot tell ─► warn "fr triage state push"

failing PR head, not handed back ─ commit_checks ─ rerun_verdict
   ├ rerun (gates only, ci.yml PR run, attempt 1, cancelled sibling) ─► rerun_failed_jobs ─► wait (≤ 30 min)
   ├ wait  (attempt > 1 running) ─► warn once
   └ red   ─► hand back (final only when settled)
```
