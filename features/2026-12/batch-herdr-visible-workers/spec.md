---
fr_schema: 4
---
# Interactive batch workers in verified Herdr tabs

## Background

The `herdr-core` runner starts each batch worker in an hc terminal with two labels, `fr_item`
and `where` (`run_args`, `packages/fr-herdr/src/fr_herdr/hc_runner.py`). The Herdr window shows
a terminal only when it carries `herdr.space=<space id>`. In wave 39 three workers waited on a
design form for about 17 hours, live in hc and in no tab (super-fr#2290).

### Measured (hc 0.1.23, herdr-app 0.1.21, macOS, a separate core and window)

| Case | Result |
|---|---|
| `herdr.space=<listed id>` set at `hc run`, or later with `hc label` | a new tab with one pane in that space in under one second; the shown space, tab and focused pane do not change |
| The same label set again on a shown terminal | nothing changes |
| `herdr.space=<unknown id>` | Herdr creates a new space for it |
| A tab nobody named | `herdr-app ls` gives its position (`3`) as its name |
| `herdr-app do tab.rename --id <tab> --name <n>` | names it; focus does not change |
| `terminal.park` | the pane goes, the program runs, `herdr.space` and the tab's name are removed |
| Setting the label again after a park | a new, unnamed tab |
| Label set while the app is closed | the tab appears when the app opens |
| App closed | `herdr-app ls` exits 2: `no Herdr window at <socket>` |
| App running, its window closed | `herdr-app ls` answers `{"error": "the window did not answer"}` |
| A shown terminal | Herdr turns `keep` on: after a crash hc brings the terminal back as a shell |
| Closing a tab, by a person | ends the terminal in it |

`herdr-app ls` lists `spaces[].tabs[].terminals[]`, each with its address (`terminal`), hc
`name` and `pane`. A wave driver usually runs as a hidden helper of another terminal; `hc get`
gives that terminal as `parent`.

## Requirements

| ID | Requirement |
|---|---|
| R1 | fr opens a batch worker in the space that shows the driver: the `herdr.space` label of the terminal fr runs in, else of its nearest ancestor by hc `parent` that has one. fr uses the id only when `herdr-app ls` lists it exactly once, on this computer. fr never finds a space by its name. |
| R2 | When R1 gives no space, fr writes no `herdr.space` label. The worker starts and runs hidden. |
| R3 | fr calls a worker visible only after `herdr-app ls` lists its terminal, by address and by hc name, in a pane. fr waits up to 10 seconds for that. A successful launch or a label is never reported as visible. |
| R4 | fr names the tab with the batch id and its issue numbers, for example `herdr-visible-workers #2290`. It names a tab only when the tab has no name, holds only that worker, and fr put the worker there or has never named it. fr never renames a tab that a person named or moved. |
| R5 | Showing a worker sends it no input, does not restart, resize, stop or start it, and does not change the shown space, tab or focused pane. |
| R6 | A failure to show, verify or name a worker never changes the result of the dispatch, adoption, replacement or recovery. The worker is kept and no second one starts. |
| R7 | When fr cannot confirm that a worker is visible, it says so in the output of the command or driver, with the reason, the terminal address and the command `hc attach <address>`. The driver says each distinct reason once per worker, until the worker is seen visible. |
| R8 | Each `--yes` pass of the wave driver, its first pass after a restart and a pass in which nothing changed included, shows every live worker of its batches that has no pane, one the operator parked included. A worker that has a pane is left where it is. |
| R9 | `fr triage batch adopt` and `fr triage batch replace`, a recovery into a new terminal included, show the worker the same way when they succeed. |
| R10 | When two or more live terminals carry one item's `fr_item` label, fr changes none of them and reports their addresses. |
| R11 | When a worker waits for an answer and has no pane, or fr cannot tell, its note in the Batches page's "Needs you" row says so and gives `hc attach <address>`. Reading the board changes nothing. |
| R12 | hc work does not need Herdr. With no `herdr-app` on `PATH`, no window, a window that does not answer or an answer fr cannot read, workers start, are messaged, restart and close as before. Each `herdr-app` call ends within 5 seconds. |
| R13 | A worker is found by its `fr_item` label and hc name only. Tab names, tab ids, spaces and moves never decide which worker it is. |
| R14 | Only terminals that hold a batch item of fr are shown. fr never shows another hc terminal, for example a helper that an agent started. |
| R15 | `docs/herdr-control-sessions.md` and `packages/fr-herdr/README.md` say how a worker becomes visible, the measured versions, what happens with no window, how to reach a hidden worker, and that a crash leaves a shown worker's terminal as a live shell that must be removed before `--recover`. |

## Design

### The window seam

`fr_herdr._app` is the one place that runs `herdr-app`, as `_hc` is for hc. `window()` runs
`herdr-app ls` and returns the parsed spaces, or raises `WindowError` with a reason: not on
`PATH`, no window, no answer, a timeout, or output of another shape. `name_tab(tab, name)` runs
`herdr-app do tab.rename`. fr uses no other app command, so it cannot change focus (R5).

### Showing one worker

`fr_herdr.hc_visible` holds the rules:

- `driver_space(window)` walks from `HC_TERMINAL_ID` over `parent` to the first terminal with a
  `herdr.space` label and checks the id against the window (R1). A missing parent, a loop, or an
  id listed zero or two times gives a reason and no space.
- `show(item)` reads the live terminals with the item's label. None: no result. More than one:
  ambiguous (R10). One that is in a pane: visible. One without a pane and without a
  `herdr.space` label: fr sets the label with `hc label` and polls the window (R3). One that
  has the label but no pane: fr polls, and then reports; it does not overwrite the label.
- Naming (R4) follows a confirmed pane. After a rename fr sets the label `fr_tab=<name>` on the
  terminal. A tab is named when fr set `herdr.space` in this call, or when the terminal has no
  `fr_tab` label, and only while its name is its position and the worker is its only terminal.
  An unconfirmed rename is a warning, and the worker still counts as visible.

A result is a `SessionView`: item, handle, `visible`, the tab and space for a person to read,
and the reason when it is not visible.

### Where it is called

`fr_dispatch.protocols.SessionPresenter` is a new optional protocol, beside `Runner`:
`show_sessions(items) -> dict[str, SessionView]`. An item with no live session is left out.
`HerdrCoreRunner` implements it. Other runners do not change.

- **Dispatch.** The runner asks for the driver's space before `hc run` and adds the label to
  that call, so the tab opens at once. After the worker took the brief, it verifies and names
  the tab, and writes one line to stderr. A session that fr keeps after an error is shown too.
  An interrupt while fr verifies names the kept worker and the repair commands, as an interrupt
  after uptake does today.
- **Adopt** calls the same function after it labelled the terminal.
- **Replace and recover.** The command calls `show_sessions` through the runner after the
  operation succeeded and its event is saved.
- **Driver.** At the end of each `--yes` pass, a quiet one included, the driver builds the items
  of its batches from the state on disk, groups them by runner and calls `show_sessions` on
  each runner that has it. It is soft, like the restart of idle sessions: an error is one
  warning and never stops the pass or changes its exit code. The items carry the issue numbers.
- **Board.** `HerdrCoreRunner.session_notes` adds the hidden state to a blocked session's note.
  It reads the window only when a session is blocked, and only reads.

The classic `herdr` runner always opens a tab, so it does not change.

## Design shape

```diff
  packages/fr-dispatch/src/fr_dispatch/protocols.py   # optional runner protocols
+   SessionView, SessionPresenter
  packages/fr-herdr/src/fr_herdr/
+   _app.py          # the herdr-app seam: window(), name_tab()
+   hc_visible.py    # driver_space(), show(), tab names
    hc_runner.py     # dispatch label and check, adopt, session_notes
+     HerdrCoreRunner.show_sessions
  packages/fr/src/fr/triage/
    wave_driver_ports.py    # session kinds the driver may use
+     PresenterLike
    wave_driver_execute.py  # the pass; its soft last steps
+     _show_sessions
  packages/fr/src/fr/commands/triage_batch_cmd.py     # batch replace shows its worker
  tests/scenarios/
+   herdr-core-visible.sh   # stub hc and stub herdr-app
+   herdr-visible-live.sh   # real hc, real window, real omp, all disposable
```

```mermaid
sequenceDiagram
  participant D as driver pass
  participant R as HerdrCoreRunner
  participant H as hc
  participant W as herdr-app
  D->>R: show_sessions(items)
  R->>W: ls
  R->>H: ls --label fr_item, get
  R->>H: label herdr.space (only without a pane)
  R->>W: ls until the pane is listed
  R->>W: tab.rename (only an unnamed tab)
  R-->>D: visible, or a reason and hc attach
```

## Verification

strategy: candidate
- hidden-worker-docs: none — `fr docs check` (CI `docs-check`) and the `docs-accuracy` lens verify the pages

Two scenarios carry the other rows. `herdr-core-visible.sh` runs the installed candidate with a
stub hc and a stub `herdr-app` that keep the measured behaviour in a state file; CI runs it.
`herdr-visible-live.sh` is the live walk. It starts its own hc core (`HC_SESSION`, scratch
`XDG_*` folders) and its own window (`HERDR_APP_HOME`), and ends both. It never uses the
operator's core, window or workers: it stops before it creates anything when the core it reaches
is the operator's. With no `herdr-app` or no display it exits non-zero and says the walk is
owed; it never passes without a window. The live walk checks:

1. three batches started together: three named tabs, three addresses, one launch each;
2. a draft in one worker's input box and an unanswered omp form in another are unchanged after
   every later step;
3. the shown space, tab and focused pane are the same before and after each step;
4. a new driver process: no new tab, no new terminal, the same addresses, a tab the operator
   renamed or moved keeps its name and place;
5. a parked worker returns to a tab; a hidden worker is shown;
6. the window closed: the dispatch succeeds, the output gives the reason and `hc attach`; the
   window opened again: the next pass shows that worker.

Evidence that reaches the PR holds no host, user or path outside this repo.

## Test Plan

Nothing to walk: the live walk runs before the merge, against the candidate build.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-herdr-visible-workers--visible-workers | `derio-net/super-fr` | `2026-12-batch-herdr-visible-workers--visible-workers` | — |
