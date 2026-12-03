# Shape of the change — consumer CI pins the fr that wrote the repo

```text
packages/fr/src/fr/artifacts/
  registry.py          ~ + kind `consumer-pipeline`: locators = the 3 scaffold paths, roots =
                         product root, content read_stamp + owns, write_version verifies only,
                         current_version 2; `locators` docstring widened           (R2, R3)
  pipeline_text.py     + consumer_pipeline_facts: the pure YAML-as-lines model (install lines,
                         checkout steps, GitLab jobs, top-level variables, BOM, CRLF)  (R3)
  consumer_pipeline.py + SchemaMigration 1 -> 2: pin unpinned install lines, add/correct
                         fetch-depth 0 / GIT_DEPTH "0"; refuses an unplaceable layout or a
                         non-literal depth before any write                        (R4, R7)
  structure.py         + validate_consumer_pipeline (version-2 structure)          (R3)
  trigger.py           ~ skip_requested() extracted from is_exempt (no behaviour change)
packages/fr/src/fr/acceptance/
  pin.py               + consumer_pipeline_errors: version-1 pipeline at HEAD = error (R8)
                       + older_pins / repin: move older pins forward, never back; restore
                         on a failed write                                          (R5, R7)
                       ~ stale_pin_warning remedy -> `fr acceptance repin`          (R8)
  check.py             ~ + the R8 errors beside the stale-pin warning
packages/fr/src/fr/run/
  repin.py             + preflight (base clone + the run branch's tree, before isolation)
                         and apply (move, own commit, restore on a refused commit)  (R6, R7)
packages/fr/src/fr/commands/
  run_cmd.py           ~ start: preflight before the workspace, apply before the run file
  acceptance_cmd.py    + `fr acceptance repin` (names the migration for a v1 pipeline) (R6)
  push_cmd.py, git_policy/push.py ~ workflow-permission refusal hint             (R11)
docs/explainers/fr-acceptance.md, docs/reference/acceptance-matrix.md ~ the pin   (R12)
tests/  + kind, migration (eras x CI types, layouts), check at HEAD with the gate on,
          scaffold renders v2, repin, run start, push hint; scenario consumer-ci-pin.sh

a consumer repo over time:
  scaffolded before #1548 (@main, maybe shallow)
     --first fr command, CLI-entry gate--> migrate 1->2 --> pinned to that fr, full history
  pinned vOLD, operator upgrades fr
     --fr run start--> `chore(fr): repin … to vNEW` as the branch's first commit
     --fr acceptance repin--> same move on demand
  pinned >= running fr --> untouched (never backward)
  CI runs the pinned fr == the fr that wrote the artifacts
  super-fr's own CI installs ./packages/fr --> never of the kind
```
