# Clean-up and the quiet default

The plan for spec `2026-12-09-quiet-cleanup-and-default`, sub-feature S5 of the epic `metadata-off-product-branch` (R35, R39–R42, R49, R50).
It starts after the switch op of plan 3 (`2026-12-07-gates-and-queue`) and three clean
waves on this repo under `queue.release: train`.

## What it does

```mermaid
flowchart LR
  P1[1 old release path and the hold's readers removed] --> P2[2 dispatch under quiet]
  P2 --> P3[3 quiet by default, the notice behind a constant]
  P3 --> P4[4 the org rollout script]
  P4 --> RO{{op: run the rollout with the org names}}
  P3 -.-> N[a later PR sets the notice constant, when R41 holds]
```

```diff
  .github/workflows/release.yml
- hold-relay, prepare, collect, test x6, split-check, publish
+ guard, mode and token-only train check-and-tag
  scripts/
~ release.py            (keep only helpers used by train checks, no hold, suite graph or main push)
+ fr-adopt-quiet.py     (org names are arguments; none is committed)
  packages/fr/src/fr/
+ placement/notice.py   # SHIPS = False until R41 holds
~ commands/settings_cmd.py   # init: quiet unless --repo
~ workflow/reachability.py   # takes the ref an item carries
~ render.py                  # links and the Plan line name the fr branch under quiet
~ commands/apply_cmd.py      # dispatch is refused under stealth only
~ triage/batch_dispatch.py   # the brief says the artifacts are on the fr branch
```

## Rules every phase keeps

- The model's default placement stays `repo`. Only `fr settings init` changes what it sets
  up, and nothing moves a repo unasked.
- No org or repo name outside `derio-net` reaches a tracked file, a commit message, a PR
  body or a journal: tests use fictional names, and the rollout's evidence is redacted
  when it is captured.
- The removal of the 9.2 transition code is not part of this plan (it is the owed entry
  `s1-remove-transition-code` of spec 2026-11-28-s1-followups).

## Execution contract (fr 10.1.1)

The switch and waves 31–33 are complete. Adoption inferred the earlier steps. Obtain
fresh independent spec and plan reviews and a clean self-review before implementation.
Use the four existing phases in order. Tests are offline, with local Git and fictional
forge fixtures only. No live dispatch, queue, consumer reads, rollout or gate actions.
Use scoped lint, typing and tests through the dev exec bridge. Run the brief's bounded
fast tier last per phase (120 s budget, 240 s deadline, --fr-ended), never the full
suite or a test directory. Phase logs are advisory, tests_log: none. CI's ci-ok is
delivery evidence. Run the installed candidate walk after deliver opens. Use the existing
scenario path for the three candidate rows. Amend frozen rows via fr, never in place.
Keep org-rollout-live walk-owed under ops-post, linked to derio-net/super-fr#1953.
One draft only, Refs #1953 and Part of #1934 on separate lines, no issue closure.
The R41 switch stays off; #1953 tracks the separate activation PR.

## Operations

`ops.yaml`, post-merge: the rollout. `fr ops apply` runs the script with the terminal
attached; the script asks for the org names there, and with `--yes` asks repo by repo.
That output is not captured. Use only the single redacted summary line from the
`--redacted` inventory and the direct second apply respectively as the operator's
`fr ops prove <op-id> --note` evidence. D24: no undo, only supported
forward repairs. An already healthy quiet repo needs no action. The app is optional.
