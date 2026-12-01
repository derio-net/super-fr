---
fr_schema: 3
---
# Post-merge steps are ops or done by the driver, never prose

Issues: derio-net/super-fr#1848, derio-net/super-fr#1849 (triage batch `post-merge-steps`).

## Background

A step that someone must run after a PR merges can be written in three places today, and only
one of them is tracked.

1. **A plan op.** `ops.yaml` (or a `# manual-operation` step block) with `phase: post-merge`
   (`docs/ops.md`). Any op adds a `devops` gate (`fr.ops.load.plan_has_ops`): `gate:devops` on
   the merged PR, release candidates only until it passes, a Needs-you entry, a held close-out,
   and `fr ops status|apply|gate` to run and record it. The PR body's `## Manual operations`
   section (`fr/record/pr_body.py::_manual_operations`) already renders every op with its phase,
   its recorded state and its command.
2. **The spec's prose.** #1831's spec (`2026-11-30-history-page-ux-design.md`) put
   `fr triage state import --from docs/triage --repo derio-net/super-fr --only history --only
   architecture --only authored-src` under `## Rollout`. Nothing reads that section: the spec
   reviewer does not flag it, and `fr.ops.gap` reads only the Test Plan.
3. **The PR body's prose.** The same PR repeated the step under a hand-written
   `## After merge (operator)` heading. `deliver` (`fr/run/deliver.py::deliver_pr_gate`) refuses
   a live body that lacks a required section, never one that carries an extra section.

The PR merged without the step, and the History page showed the retired sections until it was
found by hand. Of the last 60 merged PRs three carry such prose (#1831, #1784, #1696).

Some of these steps need no human at all. #1831's import changes only the triage state on the
driver's host, which the wave driver owns. The driver already exports that state into the repo
after each wave (`fr/triage/wave_driver_export.py::_export`, `export_state`). It never does the
reverse: a landing that changes `<export path>/<scope>/` leaves the state behind until someone
runs `fr triage state import --only …`. Until then, the next export refuses the newer repo
files (the drift stop, `state_sync.stop_on`) with a Need.

The operator's decisions (this run's spec journal) fix the shape of the change:

- a spec command is refused only in a section whose heading names a post-merge step (rollout,
  after merge, post-merge, deploy, operator steps); `## Test Plan` and `## Verification` are
  exempt, because each already has a tracked carrier;
- there is no escape line: the step moves into `ops.yaml`, or the command leaves that section;
- a PR body is refused a Markdown heading or a bold lead-in that names an after-merge step,
  other than the headings fr renders;
- the driver imports after every queue landing except its own state-export PR;
- a missed import (a driver that dies between the landing and the import) is caught by the
  existing drift stop; nothing new is recorded;
- CI tests prove every requirement; the run's gate holds nothing after merge.

## Requirements

| ID | Requirement |
|---|---|
| R1 | fr finds a post-merge operator step in a spec: a command in a section whose heading names a post-merge step. A heading names one when its text, case-insensitively, contains `rollout`, `roll-out`, `after merge`, `after-merge`, `post-merge`, `post merge`, `deploy`, `deployment` or `operator step`. The section runs from its heading to the next heading of the same or a higher level. A command is a non-blank, non-comment line inside a code fence, or an inline code span that `fr.ops.gap`'s heuristic already calls a command. The `## Test Plan` and `## Verification` sections and their subsections are never searched. |
| R2 | The `brainstorm` and spec-review resolves refuse a spec that holds such a step, before anything is written. The refusal names the spec, the section heading and line, and each command found, and says that a post-merge step belongs in the plan's `ops.yaml` (`docs/ops.md`, `fr ops`), or, when it needs no human, in the driver. There is no escape line or flag. |
| R3 | `deliver` refuses the same thing in the run's spec, with the same message, before it renders the PR body. |
| R4 | `deliver` refuses a live PR body that carries a hand-written after-merge section: a Markdown heading (any level), or a line that starts with a bold label (`**…**`), whose text names a post-merge step by R1's words or contains `operator action`. fr's own rendered headings are allowed. Under `forge.pr_body: full` only the part above fr's render marker is searched; under `minimal` the whole live body is. Text inside a code fence is not searched. The refusal names each offending line, says the step belongs in `ops.yaml`, whose ops fr renders under `## Manual operations`, and prints the forge's edit command. |
| R5 | The PR body's only after-merge section is the one fr renders from the plan's ops (`## Manual operations`), unchanged. |
| R6 | The spec reviewer (`fr-spec-reviewer`) reports such a step as an in-scope finding at spec-review, citing the section and naming `ops.yaml`. |
| R7 | The fr-goal, fr-debugging and fr-brainstorming skills, and `docs/ops.md`, say where a post-merge step goes: an `ops.yaml` op when a human must act, the driver when it changes only the driver's own state, and never spec or PR-body prose. |
| R8 | After a queue landing, the wave driver reads the paths the landing changed (from the commit before the landing to the landed commit). When some of them sit under `<export path>/<scope name>/` of that repo's `.fr/triage.yaml` `export:` for the scope it drives, it imports exactly those paths into its state with `fr triage state import --only` semantics: a path the landed commit holds is copied over the state file, newer or not; a path it lacks is removed from the state. `exported-by` and `exported-files` are never imported. |
| R9 | A landing whose only entry is the driver's own state-export PR imports nothing. A landing of several entries imports the paths the other entries changed. |
| R10 | The driver imports nothing under a scope root whose `exported-by` file, at the landed commit, names another scope id. A root with no `exported-by` file is imported. |
| R11 | The import runs inside the driver's pass, under the state-write lock it already holds, so the pass's own state push carries it. The driver prints one line per landing it imported for, naming the repo, the landed commit and the paths imported and removed. A failed import is printed as a warning and changes nothing else: the landing stays landed, and the next export's drift stop is the backstop. |
| R12 | The repo's `post_merge` command, the close-out and the export run as before; the import neither waits for nor gates them. |

## Design

### A. Finding a post-merge step in a spec (R1)

A new module, `fr/ops/prose.py`, owns the one reader:

```python
@dataclass(frozen=True)
class ProseStep:
    heading: str        # the section heading line, as written
    line: int           # 1-based line of the heading in the spec
    commands: tuple[str, ...]

def post_merge_prose(text: str) -> list[ProseStep]: ...
def prose_refusal(spec_rel: str, steps: Sequence[ProseStep]) -> str: ...
```

`post_merge_prose` walks the spec's headings (`#`… outside code fences), keeps the sections
whose heading text matches R1's words, drops `## Test Plan` and `## Verification` with every
subsection under them, and collects the commands in each kept section. Commands use the
heuristic `fr.ops.gap` already documents for Test Plan steps: every non-blank, non-`#` line in
a fence, and every inline span `_span_is_command` accepts. The heuristic is public for this
reuse (`span_is_command`, `fenced_commands`), with the old private names kept as aliases so no
other caller changes. A section with no command is not a finding: prose that only describes a
rollout is allowed.

`prose_refusal` builds the message R2 names, one line per command under its heading.

### B. Where the spec check fires (R2, R3)

- `commands/run_cmd.py::_refuse_spec_policy` (already called for `brainstorm` and the
  spec-review steps, before anything is written) calls a new `_refuse_spec_prose` after the
  design-shape check. It reads the spec, runs `post_merge_prose`, and exits 2 with
  `prose_refusal` when the list is not empty.
- `fr/run/deliver.py` gains `deliver_prose_gate(repo_root, state)`, which raises a
  `RunRefusal` with the same text. `deliver_pr_gate` calls it first, before the render, so the
  agent fixes the spec before it opens or edits the PR.

### C. Hand-written after-merge sections in the PR body (R4, R5)

`fr/record/pr_body.py` gains:

```python
def handwritten_after_merge(body: str, *, minimal: bool) -> list[str]: ...
```

It searches the lines above `_RENDER_MARKER` (the whole body when `minimal`), skipping fenced
lines, for a heading (`^#{1,6}\s`) or a bold lead-in (`^\s*\*\*[^*]+\*\*`), and keeps those whose
text matches R1's words or `operator action`. A line that equals one of fr's rendered headings
(`REQUIRED_SECTIONS`, `HEADING_REVIEW_LENSES`, `HEADING_OWED_DISCHARGED`, the historical-reviews
heading, `## Tests`) is never kept. `deliver_pr_gate` calls it on the live body right after it
reads it, and refuses with R4's message and `pr_command(repo_root, "edit", …)`.

`## Manual operations` stays as it is: it already renders each op with its phase, recorded state
and command (R5).

### D. The reviewer and the prose (R6, R7)

- `plugins/super-fr/agents/fr-spec-reviewer.md`, check 3 (internal consistency), gains one
  paragraph: a command a human must run after merge, written in any section but the Test Plan and
  `## Verification`, is an in-scope finding that names `ops.yaml`. The agent copies are
  regenerated (`scripts/sync-agents-data.py`, the `agents` kind's version, its sha pin and
  migration, `fr migrate artifacts --yes`, `scripts/sync-opencode.py`).
- `plugins/super-fr/skills/fr-goal/SKILL.md` (§3 plan), `fr-debugging/SKILL.md` and
  `fr-brainstorming/SKILL.md` (§2 hand off) each gain one sentence saying where a post-merge
  step goes. The OpenCode and Hermes mirrors are regenerated.
- `docs/ops.md` gains a short section, "Where a post-merge step goes", with the same rule and the
  two refusals.

### E. The driver imports what a landing changed (R8–R12)

A new mixin module, `fr/triage/wave_driver_landed.py` (`LandedImportMixin(DriverState)`), keeps
`wave_driver_queue.py` under its line budget. `WaveDriver` composes it.

```python
def _import_landed(self, facts: Facts, repo: str, landings: Sequence[Landing], main: str) -> None:
```

`QueueMixin._queue_landed` calls it once per landing, after its own bookkeeping. It:

1. returns at once when the repo has no `export:` config;
2. drops the entries whose `self._queue_admitted` kind is `export` (R9) and returns when none is
   left;
3. reads `checkout.diff_paths(<landing base>, main)`, where the base is the first entry's
   `parent` (the commit the landing was built on); with an unknown base it prints a warning and
   returns (R11);
4. keeps the paths under `<export.path>/<scope name>/`, as paths relative to that root, without
   `exported-by` and `exported-files`; returns when none is left;
5. reads `<root>/exported-by` at `main` (`checkout.show`); a value other than this scope's id
   skips the import with a printed line (R10);
6. snapshots those paths at `main` into a scratch directory under the driver's target
   (`checkout.snapshot_paths`), then calls `state_sync.import_state(scratch, rel, self.target,
   force=False, only=paths)`; a path the snapshot lacks is removed from the state, as `--only`
   does;
7. prints one line (R11) and removes the scratch directory.

Every failure (`TriageError`, `OSError`) is caught and printed as a warning (R11). The import
changes only state files, under the lock the pass holds, so the pass's push carries it; no
judgements event is written and no schema moves. The pure part, step 4, is a module-level
function `landed_state_paths(changed, export_path, scope_name)` so it is tested without a driver.

`post_merge`, the close-out and the export keep their order and their gates (R12).

## Design shape

```text
packages/fr/src/fr/
├── ops/
│   ├── gap.py                    ~ span_is_command / fenced_commands made public (old names kept)
│   └── prose.py                  + post_merge_prose, ProseStep, prose_refusal        (R1, R2)
├── commands/run_cmd.py           ~ _refuse_spec_policy → _refuse_spec_prose          (R2)
├── run/deliver.py                ~ deliver_prose_gate; deliver_pr_gate calls it, then
│                                   refuses handwritten_after_merge on the live body (R3, R4)
├── record/pr_body.py             ~ + handwritten_after_merge                          (R4, R5)
└── triage/
    ├── wave_driver.py            ~ WaveDriver composes LandedImportMixin
    ├── wave_driver_landed.py     + LandedImportMixin._import_landed, landed_state_paths (R8–R11)
    └── wave_driver_queue.py      ~ _queue_landed → _import_landed                     (R8, R12)
plugins/super-fr/
├── agents/fr-spec-reviewer.md    ~ check 3: post-merge prose is an in-scope finding   (R6)
└── skills/{fr-goal,fr-debugging,fr-brainstorming}/SKILL.md ~ where a step goes        (R7)
docs/ops.md                       ~ "Where a post-merge step goes"                     (R7)
```

```text
queue landing ──► _queue_landed ──► _import_landed
                                     ├─ export-only landing? ─────────► nothing
                                     ├─ diff base..main ∩ <path>/<scope>/ ─ empty? ─► nothing
                                     ├─ exported-by names another scope? ─► skip, say so
                                     └─ snapshot at main ─► import_state(only=paths) ─► say what moved
               └──► post_merge (unchanged) ──► close-out / export (unchanged)
```

## Verification

strategy: candidate
gate: developer
settle.conflicts: report — batch post-merge-steps: the wave driver owns this PR's mergeability
settle.ci: report — batch post-merge-steps: the wave driver owns this PR's CI

- spec-post-merge-prose-refused: none — (R1–R3) CI unit tests over `post_merge_prose` (each heading word, fenced and inline commands, the exempt sections, a prose-only rollout) and over the brainstorm, spec-review and deliver refusals.
- pr-body-after-merge-refused: none — (R4, R5) CI unit tests over `handwritten_after_merge` (headings, bold lead-ins, fenced text, fr's own headings, full and minimal) and the deliver refusal.
- post-merge-step-guidance: none — (R6, R7) CI tripwire tests over the reviewer agent, the three skills and `docs/ops.md`.
- driver-imports-landed-state: none — (R8–R12) CI unit tests over `landed_state_paths` and `_import_landed` with a fake checkout: a batch landing, an export-only landing, a mixed landing, a removed path, a foreign `exported-by`, an unknown base, a failed import.

The run's `candidate` walk installs the branch into a throwaway prefix and smokes it.

## Test Plan

None: every requirement is proven before merge by CI tests and the candidate walk.

## Out of scope

- A judgements event that records an owed import so a later pass retries it (the operator chose
  the drift stop as the backstop).
- Searching any other forge text (issue bodies, comments) for after-merge prose.
- Moving #1831's own `## Rollout` text: that spec is merged history.

## Implementation Plans

| Plan | Repo | File | Depends on |
|---|---|---|---|
| 2026-12-01-post-merge-steps | `derio-net/super-fr` | `2026-12-01-post-merge-steps` | — |
