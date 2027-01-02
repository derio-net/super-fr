One question now stands between a triage directory and everything it can change outside itself.

```diff
  packages/fr/src/fr/triage/
+   state_writer.py     # .state-writer: refusal, writer_refusal, confirm, the error and its command
    state_ref.py        # push_state refuses an unconfirmed directory; release_lease_ref releases nothing
    state_home.py       # the move of an older copy does not see .state-writer
    drive_errors.py     # StateWriterUnconfirmed stops a driver, never a retry
  packages/fr/src/fr/commands/
    triage_cmd.py       # resolve_state_dir(acts=), _sync_with_ref, _push_if_changed, fetch_now, release_now
    triage_state_cmd.py # fr triage state writer [--yes]
    triage_drive_cmd.py # acts=, and drive pass confirms an empty directory
    triage_batch_cmd.py, triage_claim_cmd.py, triage_queue_cmd.py  # acting commands pass acts=
    triage_kanban_cmd.py, triage_drive_loop.py  # publish and alert only from a writer
  tests/scenarios/
+   triage-preview-copy.sh  # the real CLI against a bare local remote
```

```text
fr triage <command> --dir X
  writer_refusal(scope, X)
    default directory, no record, its .state-ref readable and of no other scope -> confirms itself
    record names X and the scope  -> writer: fetch, run, push if changed
    anything else
      command acts                -> exit 2, names `fr triage state writer`
      command reads or edits      -> local files only; one notice where it would have synced
  push_state / release_lease_ref  -> ask again, whoever calls
```
