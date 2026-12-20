```text
What may fr use from quiet fr-config?
  Forge enforces review   -> existing protected configuration path
  No enforcement          -> no dispatch pins, state routing or CI label writes
    Local owner grant?    -> recheck github.com repository, owner and user IDs
                             + active private repository
                             + actual default and fr-config both unprotected
                             + current tip equals the owner's exact commit
      All match           -> use that commit's bytes, not a local working copy
                             bind triage values to this pass and recheck at use
      Otherwise           -> refuse or use the existing restricted defaults

fr (artifact history) never supplies an owner grant or proof of review.
```
