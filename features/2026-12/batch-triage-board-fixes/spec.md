---
fr_schema: 4
---
# The triage board tells the truth

The Batches page and the Backlog's "Needs you now" are drawn from collected facts. In three
places they say something the wave driver, which reads live, does not act on: a label from an
account that may not approve counts as an approval (super-fr#1814), red CI that the driver will
only re-run is shown as the operator's problem (super-fr#1847), and a repo the driver holds
because its git settings ask is shown as merging next (super-fr#1900). This feature gives the
board those three answers, read live at render time, and fixes six smaller defects in the same
commands: two about the issue references and errors of `fr triage admit` and `fr triage issue
show` (super-fr#1854, super-fr#1855), an import cycle (super-fr#2184), a table that is too wide on
a phone (super-fr#1845), a watch loop that can write over a driver (super-fr#1179) and a quadratic
comparison (super-fr#1911). All nine were reproduced on v11.5.3.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | An `approved-fr` label whose approval is not recorded yet counts on the board only when the account that added it may approve, by the rule the driver uses (write permission, not a bot). Otherwise the PR is shown as not approved, with the reason, wherever the board or "Needs you now" speaks of its approval: the verdict, the lane, the card and the Need. |
| R2 | A PR whose CI failed only on cancelled jobs, by the rule the driver uses, is no `failing-ci` Need, and no Need asks to approve it while that lasts. Its card says that CI is to be re-run, or that the re-run is under way. A PR with any real failure, or one already handed back at its head, reads as today. |
| R3 | A repo whose effective settings say `git.push: ask` or `git.pr: ask`, or whose settings cannot be read, shows its queue as held, with the driver's own reason, and none of its PRs as merging next or ready. |
| R4 | The answers of R1 to R3 are read when a page is rendered, and only when they can change it: the label's adder only for a labelled PR with no recorded approval, check runs only for a red PR not yet handed back at its head, settings only for a repo with a configured queue and an open batch PR. The forge is never written. The Batches page, the Backlog and `fr triage queue list` use the same reads. |
| R5 | A read that fails never fails the render and never makes the board more optimistic: an unread adder does not count, and unread checks stay red. The page says what was not read and why, on one line per cause, with secrets masked and control characters made visible. A repo with no local clone is named as one whose `ask` settings were not read. |
| R6 | `fr triage admit` and `fr triage issue show` read an issue reference through one parser. It refuses, before any forge client is built, a repo segment that is `.` or `..`, a segment with a character outside ASCII letters, digits, `.`, `_` and `-`, and a host that is not a well-formed host name with an optional port, `--host` included. A well-formed host other than github.com is still accepted, and each forge adapter keeps deciding whether it trusts it. |
| R7 | An error of either command that carries text from the forge is printed with secrets masked and with every control, bidi or zero-width character shown as an escape. Line breaks and tabs stay. |
| R8 | Every module of `fr.commands` can be imported on its own in a fresh interpreter, and one test holds it for each module, including ones added later. The `fr triage` command tree and its help keep every command. |
| R9 | The merge-queue report table scrolls inside its own box, on the Batches page and on the History page, so neither page is wider than a 390px viewport because of it. |
| R10 | `fr triage batches --watch` looks for a live driver again after its probes, before it writes the facts it collected, and before it renders. When a driver has started, it drops that iteration: it writes no facts, no page and no pacing state, publishes nothing, and says once that a driver holds the lock. |
| R11 | Finding the files two batches share takes time that grows with the number of paths, not with the product of the two lists, and gives the same answer as before for every input. |

## Design

### Live answers for the board (R1 to R5)

A new module `packages/fr/src/fr/triage/board_reads.py` holds `BoardReads`, a frozen record of
`approvals` (batch id to verdict), `reruns` (batch id to `RerunVerdict`), `holds` (repo to reason)
and `notes`, and `read_board(...)`, which fills it. It takes the facts, the judgements, a function
that gives a forge client for a repo and one that gives a repo's clone. It decides nothing of its
own, it calls the driver's rules: `approval.untrusted_label` over one `TrustReader` per repo,
`ci_rerun.read_verdict` with `ci_rerun.gates_for`, and
`git_policy.writer.refuse_unattended_under_ask`.

`views.drive_snapshot`, `views.needs_you`, `kanban._default_plan` and `kanban.build_board` take
`reads: BoardReads | None = None`. With none given they answer from the facts, as today, so they
stay pure and their other callers do not change. With reads:

- **R1.** A `First` verdict whose adder does not count becomes `Unlabelled(why)`, which readiness
  already prints as `label not counted: <why>`. `lanes.lane_of` judges the approval by itself, so
  it takes the verdict as an optional argument and adds the reason to its text. The `approve-pr`
  Need says why the label on the PR does not count instead of only asking for a label.
- **R2.** The verdict goes into `LivePr.rerun`, which the pass already plans from. `needs_you`
  skips the `ci-wait` warn, and the Reviewer lane's Need and card text give way to the re-run.
- **R3.** `wave_queue.QueueConfig` gains `hold: str = ""`, which `queue_held_reason` returns after
  the release refusal and the missing `ci`. The board sets it. The driver does not: it already
  holds the repo before it plans (`_queue_refusal`).

The command layer builds the reads in `triage_kanban_cmd` beside `board_gated`, and passes them
from `write_board`, `triage_cmd.write_backlog` and `fr triage queue list`. A clone is the driver's
own when it gave its checkouts, else the one the command runs in when its origin is the repo. When
the driver writes the page, the reads are made again, bounded by R4.

### Issue references and errors (R6, R7)

`packages/fr/src/fr/triage/issue_ref.py` holds `IssueRef` (host, repo, number, client URL),
`parse_issue_ref` and `check_host`. The regexes and `_checked` leave the two command modules.
`triage_cmd.fail_forge` prints `visible(redact(message))` through `fail`, and both commands use it
for all their errors.

### Imports (R8)

`triage_cmd` holds the shared names and also imports every sibling at its end, to register them.
That is the cycle. The registration moves to a new module,
`packages/fr/src/fr/commands/triage.py`, which imports `triage_cmd` and the siblings and exports
`triage_app`; `fr.cli` imports it from there. The siblings then depend on `triage_cmd` and it
depends on none of them at import time. `triage_drive_loop`'s imports at the end of its file move
to the top. Function-level imports that exist today stay: they break no import.

### The table, the watch and the comparison (R9 to R11)

`report_table` wraps its table in `div.wave-scroll`, a class both pages already style.
`collect_into` takes `before_write`, called right before `facts.json` is written; the watch passes
one that raises when `live_driver` finds a holder, and checks again after the probes and before the
render. The watch still takes no lock, so a driver that starts between the last check and the write
is not excluded, only made very unlikely.
`shared_paths` looks up each path's suffixes in a set of the other side's paths instead of
comparing every pair.

## Design shape

```diff
  packages/fr/src/fr/
    commands/
+     triage.py             # registers every triage command module; fr.cli imports triage_app here
      triage_cmd.py         # shared names, fail_forge, collect_into(before_write=); no sibling imports
      triage_admit_cmd.py   # parses through issue_ref
      triage_issue_cmd.py   # parses through issue_ref
      triage_kanban_cmd.py  # builds BoardReads; the watch looks for a driver again
      triage_queue_cmd.py   # queue list uses the same reads
      triage_drive_loop.py  # its last-line imports move to the top
    triage/
+     board_reads.py        # BoardReads, read_board: the driver's rules, read at render
+     issue_ref.py          # IssueRef, parse_issue_ref, check_host
      views.py              # drive_snapshot and needs_you take reads
      kanban.py             # _default_plan and build_board take reads
      lanes.py              # lane_of takes the judged approval
      wave_queue.py         # QueueConfig.hold, read by queue_held_reason
      kanban_render.py      # the report table in its scroll box
      path_match.py         # shared_paths by suffix lookup
```

## Verification

strategy: candidate
- triage-commands-import-alone: none — a CI test imports each module in its own interpreter
- queue-report-fits-phone: none — a browser at 390px before the merge, and a render test in CI
- watch-yields-to-a-driver: none — CI tests drive the watch loop with a lock that appears at each point
- shared-files-same-answer: none — CI compares the new lookup with the pairwise rule over generated paths

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-triage-board-fixes--triage-board-fixes | `derio-net/super-fr` | `2026-12-batch-triage-board-fixes--triage-board-fixes` | — |
