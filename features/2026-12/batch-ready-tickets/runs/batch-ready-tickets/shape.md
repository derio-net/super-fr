```diff
  packages/fr/src/fr/
+   run/ticket_source.py          # where a decision reads: a checkout, or two published commits
~   run/tickets.py, ticket_inputs.py  # decide and project over a source; an input fault beside the unit
~   run/{steps,adopt,brief,solo}.py   # plan and artifact helpers take an optional layout
~   run/{returns,plan_table,boundary,publication}.py, commands/{run_cmd,push_cmd,pickup_cmd}.py  # callers
+   run/ready/
+     refresh.py                  # the fetch, what it could not reach, the fr-config tip it vouches for
+     host.py                     # the workspaces here and the cursors they hold
+     published.py                # the live runs of origin/fr, of tracking branches, of repo branches
+     judge.py                    # one run: here, elsewhere, why it is withheld
+     model.py                    # Row, Unreadable, Listing, and the state of one read
+   placement/live.py             # live, landed or waiting: one rule for one feature
~   placement/dispatch.py         # QuietPlans asks placement/live.py
~   placement/unconverted.py      # a temporary copy can be dropped before the process ends
~   config/protection.py          # inside one listing, a tip it fetched is not fetched again
~   artifacts/trigger.py, cli.py  # `run ready` alone never migrates an artifact
~   yamlio.py, git.py, placement/{merged,quiet}.py, artifacts/view.py  # names and files anyone may have pushed
+   commands/run_ready_cmd.py     # fr run ready: text, --json, exit 0/1/2
+ packages/fr-dispatch/src/fr_dispatch/run_source.py  # RunSource: offered tickets as WorkItems
+ tests/scenarios/ready-tickets.sh
```

```text
fr run ready
  refresh:   origin's branches and each stealth tracking branch (--no-fetch: the last fetch)
  published: features not merged -> their cursors;  host: the cursors of the workspaces here
  judge each run:
    behind here? -> the published ticket, else the checkout's (tickets.project)
    here       = workspace, not behind or diverged, not waiting
    elsewhere  = all published, not ahead or diverged, not stealth, not waiting
    withheld   = schema 1 | paused | solo
  a run that cannot be read, or whose input is missing or changed -> named, exit 1
```
