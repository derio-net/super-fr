What each write asks before it happens, after this change:

```diff
  packages/fr/src/fr/
    file_lock.py
+     open_lock_file              # own directory, not shared; own regular file, one link
+     read_own_file               # the holder note: own regular file, no link followed
+     FileLockUnsafe              # refused, never waited on
    git_policy/writer.py          # RemoteWrite kinds: push, pr
+                                 #   delete (git.push), close (git.pr)
    debt/render.py                # BOT_LOGINS: github-actions[bot], app/github-actions
-                                 #   and the bare github-actions
                                  # redact masks every *token parameter
    archive_followups.py          # owned_owed_key(issue, trusted logins)
    commands/                     # debt_cmd, gate_cmd: trusted_accounts; journal_cmd: the viewer
    gatebackfill/                 # trackers and comments of any trusted login
+     trackers.adoptions          # an adopt comment decides, else the body does
    epic/guards.py                # reads through config_trust.reviewed_config
    triage/
      config_trust.py
+       reviewed_config           # .fr/triage.yaml for a command with no collected facts
+       trusted_accounts          # the viewer and pr_authors, or one line why not
      logins.py
+       typed_login               # a bot's bare login keeps its type: x -> x[bot]
      claim_sync.py
+       ClaimEnv.policy_of        # the forge policy of the command that writes the claim
+       checkout_policy           # ... when that command works in a checkout
      claim_writes.py             # every writer takes that policy
      operation_lock.py           # lock_root: the one triage lock directory
      state_home.py               # hold_shared and _move_lock open through file_lock
      batch_adopt.py              # close and delete join the one question
```

```text
claim write     driver: WaveDriver.policy | dispatch, cancel of a dispatched batch: the checkout
                no checkout: read through the forge  →  unreadable: refused with the reason
```
