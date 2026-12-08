# Shape of the change — closeout-across-release (as delivered)

```text
packages/fr/src/fr/
  isolation/landing.py
    _fork_point            ~ the `start` case returns _past_base_merges(...)                  #1711
    _past_base_merges      + oldest-first walk over the branch's merges after `start`: a merged
                             parent p moves the fork only when p is on the base's first-parent
                             line AND every `merge-base --all p M^1` is at or below the fork  R1 R2
    _at_or_below           + "is fork, or an ancestor of it"; any git failure but "no" raises
    _git_out               + the fork walks' one raising git call (_landing_fork reuses it)
  archive.py
    run_branch             + a cursor's `branch`, any cursor version                          R4
  commands/archive_cmd.py
    _archive_follower      ~ takes --branch: a planless cursor of that branch, deliver done,
                             is archived (usage, PR body, shape follow); else held, saying why R4 #1753
  run/closeout.py
    branch_closeout_brief  ~ repo placement: `fr isolation up <housekeeping>` right after
                             verify-merge, Test Plan outcomes "inside the new … workspace"    R5
    run_housekeeping_branch + the brief's housekeeping name for a run id, from its cursor     R6
  commands/closeout_cmd.py
    outcome                ~ repo placement + default branch (or cannot tell) → exit 2 before
                             any write, naming `fr isolation up --branch <housekeeping>`       R6
                           ~ --ran/--na --supersede over an owed step: + fixed resolution in
                             the same commit, then discharge_filed (close or `Closes` line)   R7
                           ~ --no-discharge (hidden) / --pr-head: supersede only              R7
                           ~ --owed's `how` = `fr closeout outcome <selector> … --supersede`  R8
    _walk_hints            + after --ran on steps naming no rows: one set-status line per
                             walk-owed row (kept walk-owed while another harness owes it)     R9
  commands/journal_cmd.py
    discharge_filed        + the close-or-print choice, shared by journal resolve and outcome R7
  ops/holds.py
    effective_step_entries + the entry the fold reads per step; fold_step_outcomes derives it R7
  ops/gate.py
    _record_outcome        ~ passes --no-discharge on every outcome call                      R7
  artifacts/trigger.py
    CARRY_LINE             ~ names `fr migrate artifacts --yes` in the new workspace           R10
```

```text
close-out brief, placement repo (R5)

  before                                  after
  verify-merge / STOP                     verify-merge / STOP
  Test Plan + closeout outcome  ← main    fr isolation up --branch <housekeeping>
  fr status                               Test Plan + closeout outcome  ← inside it, commits
  fr isolation up --branch <hk>           fr status
  fr archive --branch <b>                 fr archive --branch <b>
```
