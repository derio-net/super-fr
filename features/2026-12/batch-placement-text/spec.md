---
fr_schema: 4
---
# Messages and pages name the right place

Fourteen small defects (super-fr#1919, #1921, #1930, #1931, #2090, #2148, #2149, #2150, #2166,
#1819, #1895, #2241, #2246, #2247), each confirmed in the source of `main` at v11.7.3. Most are a
message, a help text or a brief that names a place or a command that is no longer the right one.
They land as one pull request.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | `fr placement move` says which file holds the switch it moved: `origin/fr-config:.fr/settings.yaml`, for quiet and for repo. (#1919) |
| R2 | The refusal for an unreachable origin names `origin/fr-config:.fr/settings.yaml` as the quiet switch, and its `--no-fetch` remedy names both branches that the option reads as last fetched. The docstrings of `quiet.py` that describe the switch say the same. (#1919, #1921) |
| R3 | `fr status --help` shows the command's full description: the four buckets and what each prints. It names no path under `docs/fr/`, because the plans are where the repo's placement keeps them. (#2149) |
| R4 | The help of `fr acceptance report --out` and of `fr acceptance add --feature` names the real destination under each placement: a repo path under `repo` only, and the feature's own directory under quiet and stealth. (#2150) |
| R5 | Under quiet and stealth the close-out brief of a run and of a branch ends in `fr closeout feature --feature <branch>`, not in filing by hand and `fr archive --branch`. It says that the command files the listed out-of-scope findings, or, with no tracker, that they stay recorded, and that a held close-out names what to record before the same command is run again. (#2148) |
| R6 | Under `repo` the close-out brief is unchanged. (#2148) |
| R7 | When an ops-post instance holds the PR before the instance being passed, and the run is a fix with no plan, the refusal names commands such a run accepts, never `fr ops gate --run <id>`. A run with a plan gets the refusal it gets today. (#2246) |
| R8 | When recorded evidence still holds the tester gate of a fix with no plan, `fr gate pass` names `fr tester gate --run <id> --yes`, which records its steps, and neither `fr closeout outcome` nor `fr acceptance set-status`. (#2247) |
| R9 | When a Test Plan step was recorded as owed more than once, only the latest owed entry of that step can be open. An earlier one is never reported as owed, never filed, and never shown as debt. (#1819) |
| R10 | An issue filed for an earlier owed entry of a step counts as filed for the latest one: nothing asks to file it again, and discharging the step closes it. (#1819) |
| R11 | Owed entries that are not of the same Test Plan step never replace each other, even when they carry the same key. (#1819) |
| R12 | A spec that exists and cannot be read as UTF-8 text is refused by `brainstorm`, every spec review and `deliver`, with the reason. A run with no spec, or whose spec file is not there, passes `deliver`'s prose check as today. (#1895) |
| R13 | The `consumer-pipeline` migration pins an install line that has flags before the quoted fr URL, or a command after it, or both. It changes the URL's ref and the trailing comment, and keeps every other byte of the line. (#1930) |
| R14 | Such a pinned line is read as pinned by the version reader, the validator and the stale-pin warning. A line the migration cannot edit safely is still refused before a byte moves: a line that continues on the next one, a `#` in the command after the URL, or quotes that do not close on the line. (#1930) |
| R15 | A GitLab job has full history when the `GIT_DEPTH` it gets is `0`, whether the job sets it, a YAML anchor or merge key brings it, or a job of the same file it names in `extends:` sets it, nearest parent first. The migration then adds nothing to that job. (#1931) |
| R16 | When a job takes its whole `variables:` mapping through a merge key and its depth is not `0`, the migration refuses, because a `variables:` of its own would replace the inherited mapping. A pipeline that cannot be parsed as YAML is read by its lines, as today. (#1931) |
| R17 | The conversion check reports a plan that is still open and whose run branch the conversion lost, gained or changed, also when the plan is in the same debt list on both sides. (#2090) |
| R18 | The conversion check reports a plan that is stale on both sides with another last activity. When the difference comes only from commits that moved the plan's files without changing their content, it is listed as expected, with that reason. A plan that changed its debt list is reported in every case. (#2090) |
| R19 | `fr init scaffold` treats an empty `profiles:` key as no profiles, under `repo` and when it composes the proposal for the configuration branch. (#2166) |
| R20 | A profile declaration whose `profiles:` is not a mapping is refused by `fr init scaffold` before it writes any file. (#2166) |
| R21 | Names of `.devcontainer/` directories are printed without control characters in the host-worktree notice and in the refusals that list the profiles. (#2241) |

## Design

### The switch (R1, R2)

`quiet._SOURCE` already is the switch's name, `origin/fr-config:.fr/settings.yaml`. `quiet.py`
exposes it as `SWITCH_SOURCE`; `move.py`'s two `switched:` lines and `unreachable()` use it. The
remedy says that `--no-fetch` reads the last fetched `origin/fr-config` and `origin/fr`, as
`fetch_switch` prints. The module docstring and `read_switch`'s name the switch file, and the old
location only as the one that is refused since fr 9.2.

### Help texts (R3, R4)

`cli.py` registers `fr status` with a `help=` that hides the docstring. The override goes. The
docstring's first line stays as it is, so the generated command list does not change; the rest
names "the repo's plans" in place of `docs/fr/plans/`. `_sweep_lists`'s docstring follows.

`report --out`: under `repo` the default is `docs/acceptance/report.html`; under quiet and stealth
it is the same relative path below the feature's directory. The text puts the placement before the
path. `add --feature`: "The feature (spec slug) whose fragment gets the row"; the path under
`repo`, and `acceptance.yaml` in the feature's directory under quiet and stealth.

### The quiet close-out brief (R5, R6)

`branch_closeout_brief` has one block for a placement outside `repo`. It becomes: the findings, if
any, under a line that says the next command files each as an issue; then
`fr closeout feature --feature <branch>` with a comment that it checks the outcomes, files the
findings, records the merge on the placement branch and pushes it; then a line for the held case;
then `fr isolation down`. The no-tracker line that is there already stays, and the warning for an
unreadable services declaration names the command the brief prints. The branch is a valid
`--feature` value (`closeout._close_out_id`), and it is shell-quoted.

The explainer of fr-goal describes this brief and is corrected with it.

### A fix with no plan (R7, R8)

super-fr#2248 (approved) already rewrites the neighbouring messages and adds
`run/followup.after_merge_route`. This change builds on it: `main` is merged in once it has landed.

`labels.order_refusal` and `pass_gate` take `planless: bool = False`; `gate_cmd` passes
`is_planless(state)`. For an earlier ops-post instance of a planless run the refusal names, in the
order they are run, `fr ops apply <op> --run <id> --yes` in an ops workspace and
`fr gate pass --pr <n> --gate <earlier> --run <id> …`, the words `tester/post.py` prints for the
same case, from one function in `run/followup.py`. `walker_command` keeps answering for runs with
a plan and for the tester gate. The driver never passes a planless run's gate: its rows are empty.

`gate_cmd._refuse_on_blockers` picks the way out by gate and by `is_planless`.

### Owed entries of one step (R9, R10, R11)

`journal/model.py` gets one private function that maps each earlier owed entry to the latest owed
entry of the same step: the same `spec:<slug>#step<n>` key in the same journal. `open_owed_ids`
leaves the earlier ones out. `owed_filed_as` gives the latest one the filing of the nearest earlier
one when it has none of its own, and keeps the earlier entries' own. Every reader goes through
these two, so none changes. An outcome that is not owed supersedes nothing here: `--no-discharge`
records one on purpose without discharging. `plan_filing` says "superseded by" for an earlier
entry.

### An unreadable spec (R12)

`spec_prose_refusal` returns None only for a missing file, and otherwise names the spec and the
error. `spec_shape_problem` does the same, so the two checks agree. `spec_test_plan_refusal` runs
after them and stays as it is.

### Consumer pipelines (R13 to R16)

`UNPINNED_INSTALL` matches `uv tool install`, any flags, the quoted URL, the rest of the command
and the trailing comment, as named groups. The migration rebuilds the line from them: the pinned
URL in place of the old one, and `# <tag>` in place of the comment. A rest that ends in `\` or holds
a `#`, or a line whose quotes do not pair, does not match, and is refused as today. `PIN_RE` allows
the rest of a command between the quote and `# <tag>` on the same line.

For GitLab, `pipeline_text` parses the text once with fr's loader for foreign YAML, with unknown
tags such as `!reference` read as nothing, and asks it one question per job: which `GIT_DEPTH` does
the job get. Merge keys and aliases are resolved by the parser; `extends:` is followed as GitLab
does, the last parent first, with a guard against cycles, and a parent that is not in the file
gives nothing. Lines stay the only thing the edit works on.

### The conversion check (R17, R18)

`debt/engine.py` moves the plan-to-branch mapping of the open plans out of `compute` into a function
that `compute` and the check both call. The check compares the two mappings by plan name.

For a plan stale on both sides with different last activities and the same branch, the check reads
the plan directory's commits on each side from the newest, skips a commit that only put there
content its parent already held somewhere, and compares the first date that is left. The same date:
expected, with the reason. Another date: a difference. Changes of the debt list are compared before
this and are never explained away.

### Scaffold (R19, R20)

One reader of the `profiles:` mapping in `scaffold.py` returns an empty mapping for a missing or
empty key and raises `IsolationError` for anything else. `_resolve_ops`, `_branch_declarations` and
`_update_profiles_yaml` use it. `_resolve_ops` skips the file when `--ops` or `--no-ops` is given, so
the check also runs in `_compose`, which is before the first write.

### Printed names (R21)

`isolation/types.py` gets one helper that joins profile names with `ops.mask.strip_control` applied.
The host-worktree notice and `resolve_profile`'s two refusals use it.

## Design shape

```diff
  packages/fr/src/fr/
    placement/
      quiet.py               # SWITCH_SOURCE, unreachable(), docstrings
      move.py                # the two `switched:` lines
      convert_check.py       # compares run branches and last activity of open plans
    debt/engine.py           # the open plans' branch mapping, shared with the check
    run/
      closeout.py            # the quiet and stealth brief
-       fr archive --branch <b>
+       fr closeout feature --feature <b>
      followup.py            # the ops-post route of a planless run, one wording
    verification/labels.py   # order_refusal and pass_gate know a planless run
    commands/gate_cmd.py     # the way out of a blocked planless tester pass
    commands/status_cmd.py   # the docstring
    commands/acceptance_cmd.py  # --out and --feature help
    cli.py                   # `fr status` shows its docstring
    journal/model.py         # open_owed_ids, owed_filed_as: the latest entry of a step
    ops/prose.py, shape.py   # an unreadable spec is refused
    acceptance/pin.py        # PIN_RE
    artifacts/
      pipeline_text.py       # UNPINNED_INSTALL, the GIT_DEPTH a GitLab job gets
      consumer_pipeline.py   # rebuilds the install line from its parts
    isolation/
      scaffold.py            # reads `profiles:` before the first write
      types.py               # profile names without control characters
      hostworktree.py        # the notice
```

## Verification

- switch-is-named-where-it-is: none — the printed text of a move and a refusal; the regression tests in CI verify it
- help-names-the-placements-own-place: none — the rendered help; the regression tests in CI verify it
- quiet-brief-hands-over-to-closeout-feature: none — tests in CI run the printed command in a quiet and a stealth sandbox
- planless-gate-refusals-name-working-commands: none — tests in CI run the printed command against a fake forge
- reowed-step-is-one-debt: none — a fold over journal text; the regression tests in CI verify it
- unreadable-spec-is-refused: none — the regression tests in CI verify it
- hand-written-pipelines-are-pinned: none — a text edit; the regression tests in CI verify it
- conversion-check-sees-lost-provenance: none — tests in CI break a conversion in a sandbox repository
- scaffold-leaves-nothing-half-made: none — the regression tests in CI verify it
- profile-names-print-clean: none — the regression tests in CI verify it

gate: developer

Nothing here needs a step after the merge, so there is no Test Plan.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-placement-text--placement-text | `derio-net/super-fr` | `2026-12-batch-placement-text--placement-text` | — |
