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
+ guard, check-and-tag
  scripts/
- release.py            (its hold, its suite graph, its push)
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

## Operations

`ops.yaml`, post-merge: the rollout. `fr ops apply` runs the script with the terminal
attached; the script asks for the org names there, and with `--yes` asks repo by repo.
That output is not captured: the evidence is a further run with `--redacted`, whose output
the operator records with `fr ops attest --note`.
