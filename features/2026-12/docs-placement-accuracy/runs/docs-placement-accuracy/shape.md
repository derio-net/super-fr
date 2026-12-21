```diff
  packages/fr/src/fr/docs/
+   placement.py        # pure scan: page text + placement + tracked roots -> `placement` findings
~   load.py             # load_config hands back the placement it resolved (SettingsError -> exit 2)
~   model.py, check.py, gate.py, render.py   # Page.text; kind `placement`; evaluate adds it under quiet/stealth
~ packages/fr/src/fr/commands/docs_cmd.py, run/evidence/derived.py   # one evaluation: fr docs check, CI, deliver
  packages/fr/src/fr/lenses/
+   reset.py            # drop one repo lens definition, keep the rest in order
~ packages/fr/src/fr/commands/lenses_cmd.py   # + fr lenses reset <id> [--yes]: checkout file under repo,
                                              #   config-change PR from the fetched fr-config tip under quiet/stealth
~ packages/fr/src/fr/placement/modes.py, artifacts/trigger.py   # reset writes configuration only
+ plugins/super-fr/defaults/lenses/docs-accuracy.yaml (+ wheel copy)   # whole page, contradictions, placement
~ plugins/super-fr/{skills,agents}, packages/fr/src/fr/agents, .claude/agents   # five shipped lenses; agents kind 11 -> 12
~ packages/fr/src/fr/commands/*.py, cli.py   # help text only: placement of archive, journal, usage, scaffold,
                                            #   acceptance init, debt archive-pr, settings init --stealth
~ README.md, docs/reference/cli.md (generated), .opencode/**, .hermes/**   # regenerated
~ plugins/super-fr/rules/docs-currency.md, .claude/rules/explainers-currency.md
~ docs/*.md (10 of 13), docs/explainers/*.md (16 of 16), docs/reference/*.md (6 of 8)   # quiet first, then repo/stealth
~ scripts/site/figures/{wave-of-batches,isolation-boundary}*.svg   # placement-true labels
+ tests/unit/test_docs_placement.py, test_lenses_reset.py; scenarios docs-check-placement-advice.sh,
  lenses-reset-shipped.sh
```

The scan's units: paragraph, list item (nested lists introduced by their item), table row (pipe or
pipe-less), block quote, fence; ATX and setext headings qualify; front matter and comments outside
fences and code spans are blanked line for line.

```text
fr docs check (quiet|stealth repo)
  load_config -> (config, placement)        unreadable placement -> exit 2 / deliver refuses
  evaluate -> structural findings + placement findings (each page, once; tracked roots once)
  repo placement -> no placement finding
```
