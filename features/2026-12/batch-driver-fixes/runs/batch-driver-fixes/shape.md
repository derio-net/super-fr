What wakes a paced pass, after the change:

```text
forge unchanged, last full pass under 15 minutes old:
  no queue change, no open train        -> quiet, the same probes as before
  the repo's queue mark changed         -> partial: reads that repo, plans its queue
  a train slot's checks changed         -> partial: lands the train or hands it back
  queue work did not go through         -> partial: tries it again, ten passes at most
  any of these below the quota floor    -> essential: the same reads, no dispatch
```

Where it lives:

```diff
  packages/fr/src/fr/triage/
~   probe.py                  # queue_marks, retries_owed, train_tips; plan_pass takes one `always` set
~   pacing.py                 # reads a repo whose mark changed; stores the marks of what a pass read
~   pacing_state.py           # queue_marks and retrying in pacing.json
~   wave_queue.py             # Replay.retried
~   wave_driver_queue.py      # _unread_repos; the repos with work to try again; the executor's clock
~   wave_driver_execute.py    # hands _settled and _record_pass what was not read
~   wave_driver_ports.py      # their protocol stubs
~   wave_driver_reads.py      # probes the fresh conflict sessions on their runners; an unread patch-id
~   wave_driver_snapshot.py   # an approved PR whose cursor or plan was not read is tried again
~   operator_entries.py       # an unread lineage or write policy is tried again
~   cursor.py                 # a failed read of a plan or a planless fix is told apart, never kept
~   label_trust.py, wave_driver_reach.py  # a failed read of who labelled is told to the driver
~   queue_facts.py            # when a slot whose push failed reached the forge
~   queue_exec.py             # a failed read behind a merge-ref proof is told apart from a rule; a
                              # landed PR that could not be read is not taken as merged
~   handback_rules.py         # fresh_sessions
~   batch_drive.py            # step 5 closes them
~   drift.py                  # an idle or done session is re-homed
~   batch.py, wave_overlap.py # cited_paths: no issue citation, known repo or origin/ ref
~   move_blockers.py          # covers: only scopes that cover the product are read
~   checkouts.py              # quiet_toplevel is gone
~   wave_driver.py, wave_driver_{archive,recovery}.py  # the clock port; the repos to try again
~ packages/fr/src/fr/commands/triage_batch_cmd.py  # the notice names the driver's own clone
~ packages/fr/src/fr/{gh,ghclient}.py              # a probe of a commit the forge lacks is no change
~ packages/fr/src/fr/commands/triage_cmd.py        # plan_paced_pass hands over marks and tips
~ plugins/super-fr/skills/fr-triage/SKILL.md       # which sessions are closed; and its two mirrors
~ tests/unit/test_tripwire_drive_pass_boundary.py  # operator_entries.py; no system clock
```
