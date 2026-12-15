What the run delivered: the artifact root moves to `docs/fr`, a quiet repo keeps its
artifacts and configuration off the product branch, configuration changes reach
`fr-config` through an app, and CI and the release work with both off `main`.

```text
packages/fr/src/fr/
  artifacts/paths.py          # ARTIFACT_ROOT docs/fr, OLD_ARTIFACT_ROOT, OWNED_DIRS (R47, R48)
  artifacts/root_rename.py    # + the docs/superpowers -> docs/fr rename migration (R48)
  artifacts/trigger.py        # refuses a repo whose artifacts sit only below the old root
  artifacts/view.py           # every()/readable()/own_problems(): cross-feature reads, migrated in memory (R27)
  artifacts/runner.py         # migrate_text(): a hop run on text, never on a frozen root
  placement/move.py           # the one-way repo -> quiet move; blockers in triage/move_blockers.py
  placement/drift.py          # a branch that still adds below the moved trees (PR-only check)
  placement/quiet.py          # rehome() between feature roots; sync_plan prunes proposal refs
  run/adopt.py                # re-homes an unstarted plan of a moved repo (R45)
  change/{model,read,write}.py   # + change fragments on `fr` under quiet (R54)
  commands/change_cmd.py      # + `fr change add`
  config/change.py            # configuration PRs: proposal branch, workflow dispatch
  config/app.py               # + is the configuration app serving this repo?
  commands/validate_cmd.py    # strict by default; --allow-migratable explicit
scripts/
  ci_lane.py, build-site.py   # read .fr/ files from origin/fr-config under quiet (R25)
  release.py, changes.py      # read fragments on `fr`; the release migrates nothing (R26, R27)
  setup-config-app.sh         # + environment fr-config-app, key, workflow PR, fr-config ruleset
  workflows/fr-config-change.yml  # + copies a proposal's tree into an app-authored PR
tests/scenarios/cutover-rehearsal.sh  # the whole cut-over, checks 1, 3-7 and 5a (no reverse move)
```

The cut-over order is documented in the explainer on fr-goal and in spec section H. The
rehearsal walks only the rename, the move, `migrate-branch`, the removal and the adoption
(checks 1, 3-7 and 5a); it runs neither `fr triage state import` nor `setup-config-app.sh`,
and the final release is cut by hand. The order:

```text
fr migrate artifacts --yes          # before the order: main and each open branch take docs/fr first (R48)
1. cut a final release by hand      # no change fragment waits (R44)
2. wait for an empty queue and no close-out; close open archive and export PRs
3. fr triage state import --from docs/triage --repo <owner>/<repo>
4. fr placement move --to quiet     # repo -> quiet, one way (d-no-reverse-move)
5. scripts/setup-config-app.sh <owner>/<repo> [--key <app>.pem]
6. fr placement migrate-branch      # on each open branch, while main still holds docs/fr
7. land the removal PR through the queue; each open branch then merges main
8. fr run adopt <plan slug>         # in a new workspace, for each later plan
```
