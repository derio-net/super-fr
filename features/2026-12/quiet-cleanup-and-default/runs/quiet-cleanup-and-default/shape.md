Release: only a train releases; the hold and the staged workflow release are gone (R35, D27).

```diff
 .github/workflows/release.yml
-  hold-relay, prepare, collect, test shards, split-check, publish   # staged release
   guard, mode, check (train check-and-tag), owed (daily)           # kept, token only
 scripts/
-  release.py: hold reads, staged suite graph, main push
   release_check.py, release_program.py                             # train check and tag
~  setup-release-app.sh   # keeps every protected ref; refuses conflicting scopes
 packages/fr/src/fr/
-  release_status.py: hold verdict                                  # gates alone decide
~  triage/placement_gate.py, batch_drive.py, views.py, wave_driver_*.py
                          # queue.release: workflow refuses that repo only (train | none)
```

Dispatch under quiet: the pushed feature root on `origin/fr` is the input (R42).

```text
fr apply --to <runner>       # quiet: pushed snapshot, live roots only, current refs required
  placement/dispatch.py      QuietPlans.live -> pushed plan + spec bytes, merge history checked
  placement/dispatch_tracking.py publish   # owned-issue recovery, tracking pushed to origin/fr
bridge tick                  # no product cursor, no bridge worktree
  fr_dispatch.discover_plans -> QuietPlans (fails loudly on unreadable inputs)
  fr_dispatch.reachability   -> pushed bytes on origin/fr, not origin/HEAD
  fr_cncd.runner             -> folder + spec from the snapshot, product repo kept apart
```

New repos: `fr settings init` with an origin starts quiet; existing repos unchanged (R39-R41).

```text
fr settings init
  settings/initialize.py  fresh_origin    # one fetch=push URL, origin's default tree has no fr inputs
                          check_unchanged # URL, local branches, default rechecked after the prompt
                          publish_fresh   # fr-config + fr built commits, one atomic push, listed back
                          setup_steps     # rule (--rules-only), optional app, unknowns; never raises
  placement/notice.py     SHIPS = False   # R41 stays off
scripts/setup-config-app.sh --rules-only  # ruleset + tip review, never the app
```

Adoption: inventory, select, forward only (R49, R50, D10, D24).

```text
python3 scripts/fr-adopt-quiet.py <org>... [--redacted] [--yes --only owner/repo ...] [--app owner/repo]
  inventory   gh reads only -> installed fr's placement_cmd.read_inventory (JSON pipe)
  apply       move (artifacts or carried config) | init (empty) | resume a matching move
              | setup --rules-only (tip review) | app only with fresh opt-in
  retry       re-reads the forge; owed rule/app checks and carried settings stay owed
packages/fr/src/fr/placement/move.py, move_write.py
              config-only quiet move; stale copy refused; carried files rechecked before removal
```
