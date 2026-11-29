# Shape of the change — as delivered

```text
packages/fr/src/fr/
  config/transition.py        + refusing() at fr >= 9.2 or FR_OLD_PATHS=refuse; keeps_old_copy(); moving()
  config/movers.py            + @mover / ContextVar: migrate, repair, repos sync, settings init --quiet,
                                ensure_space read the old forms at every version
  config/space.py             ~ legacy()/located(): refuse past the gate (was: notice)
                              + FR_SEGMENT / holds_segment (.fr before / ws ; & | < > ( ) { } : , or end,
                                case-folded, quotes stripped), cli_step_refusal, config_relpath
                                (resolves links, case, the config checkout itself)
  config/migrate.py           ~ settings_stamp: old switch current once fr-config holds settings (9.2)
  settings/load.py, placement/quiet.py, placement/stealth.py
                              ~ old settings copy neither written nor read past the gate; no old-copy refusals
  commands/settings_cmd.py    ~ `sync` exits 2 past the gate ("retired in fr 9.2"); paths --shell
                                + FR_OLD_PATHS_ENDED
  _shipped.py + workflow|verification|lenses/resolve.py
                              ~ per-kind FR_SHIPPED_*_DIR refused past the gate, each through its own error
  verification/walk.py        ~ every argv element in the config space (scenario rows included) runs from
                                the exported tip, checked before the install; other .fr forms refused
  commands/run_cmd.py         ~ kind:cli run: holding a .fr segment under quiet/stealth → exit 2
  commands/{migrate,repair,repos}_cmd.py ~ open the mover scope at the CLI entry
  repos.py                    ~ DEFAULT_MANIFEST → default_manifest() at call time
  hermes.py                   ~ install writes VERSION beside the hook tree
plugins/super-fr/hooks/lib/fr-isolation-decision.sh
                              ~ _fr_transition_ended (plugin.json | ../VERSION; unreadable = ended):
                                old allowlist and old-switch placement dropped; an old-only switch naming
                                quiet stays gated, never a write target
packages/fr-opencode-plugin/src/marker.ts   ~ same decision, from the delivered VERSION
scripts/deliver-opencode-plugin.sh          ~ writes VERSION
scripts/validate-plans.sh (+ wheel copy)    ~ old plan-config unread when FR_OLD_PATHS_ENDED != 0

tests/
  conftest.py                 + --fr-ended (fr 9.2 + FR_OLD_PATHS=refuse); s1_open / s1_open_subprocess marks
  unit/hooks_tree.py                    + a copied hook tree with a chosen 9.1.0 / 9.2.0 version source
  unit/test_transition_gate.py          + the three 9.2 literals agree; 9.2 = minor after S1's release
  unit/test_config_space_transition.py  + old paths refused past the gate; movers still read them
  unit/test_settings_old_copy_transition.py + the old settings copy retired; settings sync exits 2
  unit/test_readme_sync_gate.py         + the CLI tree renders unchanged at 9.2
  unit/test_isolation_decision_transition.py + shell reader: version sources, refuse env, R8
  unit/test_config_argv_guard.py        + R11-R13 guards and pins
  unit/test_tripwire_shipped_env.py     + per-kind FR_SHIPPED_*_DIR set only by their own tests
  unit/test_repos_manifest_home.py      + home resolved at call time
  ~23 files                             ~ fixtures in the new forms
  scenarios/config-homes.sh             ~ asserts its candidate's side of the gate
  scenarios/s1-followups.sh             + FR_OLD_PATHS=refuse: refusals, sync retired, readers, argv guard
packages/fr-opencode-plugin/
  bunfig.toml, test/setup.ts            + bun preload pins 9.1.0
  test/transition.test.ts               + marker.ts on both sides of the gate
rules + AGENTS.md             ~ "the transition ends in fr 9.2"
docs/                         ~ 7 pages: fr-isolation, fr-init, hermes, dispatch-lifecycle, workflow-shapes,
                                verification-strategies, ops; cli.md regenerated; 5 review stamps only

before 9.2:  old path ──► read, with a notice          old settings copy ──► kept in step
from 9.2:    old path ──► exit 2, names fr migrate      old settings copy ──► never read or written
             movers   ──► still read the old forms (migrate, repair, repos sync, settings init)
```
