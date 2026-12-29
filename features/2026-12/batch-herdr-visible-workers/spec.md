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
| A shown terminal | Herdr turns hc's `keep` on: when its shell dies, hc brings the terminal back as a live shell with the same labels |
| `hc keep <t> --off` on a shown terminal | the pane stays; `keep` stays off, also after Herdr restarts; when its shell dies the terminal is `finished` and its pane goes |
| `hc kill` and `hc rm` on a kept terminal | `finished`, then gone, with its pane |
| Size | a new tab does not change the terminal's size; it changes when a person looks at the tab, as for any pane |
| Closing a tab, by a person | ends the terminal in it |

`herdr-app ls` lists `spaces[].tabs[].terminals[]`, each with its address (`terminal`), hc
`name` and `pane`. A wave driver usually runs as a hidden helper of another terminal; `hc get`
gives that terminal as `parent`.

## Requirements

| ID | Requirement |
|---|---|
| R1 | fr opens a batch worker in the space that shows the driver: the space of the pane that holds the terminal fr runs in, else of its nearest ancestor by hc `parent` that is in a pane. A terminal counts as in a pane only when `herdr-app ls` lists it once, by address and by hc name, and also lists the space that its own `herdr.space` label names. This proves that the window shows this hc core. The space fr uses is the one that lists the pane, so a tab that was moved to another space counts there, whether or not its label followed. fr never finds a space by its name. |
| R2 | When R1 gives no space, fr writes no `herdr.space` label. The worker starts and runs hidden. |
| R3 | fr calls a worker visible only after `herdr-app ls` lists its terminal, by address and by hc name, in a pane. fr waits up to 10 seconds for that, in total for all workers it checks together, and only for a worker it labelled in that check or one that is less than a minute old. A successful launch or a label is never reported as visible. |
| R4 | fr names a batch's tab with the batch id and its issue numbers, for example `herdr-visible-workers #2290`. A conflict session adds `conflict <n>` to that, an archive-conflict session adds `archive conflict <n>`, a batch's close-out session adds `close-out`, and a close-out of several batches is named by its own run id. It names a tab only when the tab has no name, holds only that worker, and fr put the worker there or has never named it. fr never renames a tab that a person named or moved. |
| R5 | Showing a worker sends it no input, does not restart, stop or start it, keeps its draft and an unanswered form, and does not change the shown space, tab or focused pane. |
| R6 | A failure to show, verify or name a worker never changes the result of the dispatch, adoption, replacement or recovery. The worker is kept and no second one starts. |
| R6a | A worker in a tab ends as a hidden one did. fr turns hc's `keep` off for each worker it finds in a pane, so a crashed worker's terminal is `finished`, the driver reports it and `--recover` can replace it. When fr cannot turn it off, it says so. |
| R7 | When fr cannot confirm that a worker is visible, it says so in the output of the command or driver, with the reason, the terminal address and the command `hc attach <address>`. The driver says each distinct reason once per worker, until the worker is seen visible. |
| R8 | Each `--yes` pass of the wave driver shows every live worker of its batches that has no pane, one the operator parked included. This holds for the first pass after a restart, a pass in which nothing changed, an essential-only pass and a pass that a forge error cut short. The workers are the batch's session, its fresh conflict and archive-conflict sessions, and its close-out session when a runner started it. A worker that has a pane is left where it is. |
| R9 | `fr triage batch dispatch`, `fr triage batch adopt` and `fr triage batch replace`, a recovery into a new terminal included, show the worker the same way, after the event that records it is saved. |
| R10 | When two or more live terminals carry one item's `fr_item` label, fr changes none of them and reports their addresses. |
| R11 | When a worker waits for an answer and has no pane, or fr cannot tell, its note in the Batches page's "Needs you" row says so and gives `hc attach <address>`. Reading the board changes nothing. |
| R12 | hc work does not need Herdr. With no `herdr-app` on `PATH`, no window, a window that does not answer or an answer fr cannot read, workers start, are messaged, restart and close as before. Each `herdr-app` call ends within 5 seconds. |
| R13 | A worker is found by its `fr_item` label and hc name only. Tab names, tab ids, spaces and moves never decide which worker it is. |
| R14 | Only terminals that hold a batch item of fr are shown. fr never shows another hc terminal, for example a helper that an agent started. |
| R15 | `docs/herdr-control-sessions.md` and `packages/fr-herdr/README.md` say how a worker becomes visible, the measured versions, what happens with no window, how to reach a hidden worker, and that fr turns `keep` off. |

## Design

### The window seam

`fr_herdr._app` is the one place that runs `herdr-app`, as `_hc` is for hc. `window()` runs
`herdr-app ls` and returns the parsed spaces, or raises `WindowError` with a reason: not on
`PATH`, no window, no answer, a timeout, or output of another shape. `name_tab(tab, name)` runs
`herdr-app do tab.rename`. fr uses no other app command, so it cannot change focus (R5).

### Showing one worker

`fr_herdr.hc_visible` holds the rules:

- `driver_space(window)` walks from `HC_TERMINAL_ID` over `parent` to the first terminal that
  R1 counts as in a pane. A missing parent, a loop or no such terminal gives a reason and no
  space.
- `show(items)` handles all items of a call together. It reads the window once and the live
  terminals with each item's label. None: no result. More than one: ambiguous (R10). One that
  is in a pane: visible. One without a pane and without a `herdr.space` label: fr sets the
  label with `hc label`. One that has the label but no pane: fr does not overwrite the label.
  Then fr polls the window for all workers that R3 lets it wait for, against one deadline.
- For each worker in a pane, `keep` is turned off when it is on (R6a).
- Naming (R4) follows a confirmed pane. The name is the item's `payload["tab"]`, else the run
  part of its id. After a rename fr sets the label `fr_tab=<name>` on the terminal. A tab is
  named when fr set `herdr.space` in this call, or when the terminal has no `fr_tab` label, and
  only while its name is its position and the worker is its only terminal. An unconfirmed
  rename is a warning, and the worker still counts as visible.

A result is a `SessionView`: item, handle, `visible`, the tab and space for a person to read,
and the reason when it is not visible.

### Where it is called

`fr_dispatch.protocols.SessionPresenter` is a new optional protocol, beside `Runner`:
`show_sessions(items) -> dict[str, SessionView]`. An item with no live session is left out.
`HerdrCoreRunner` implements it. Other runners do not change.

- **Dispatch.** The runner asks for the driver's space before `hc run` and adds the label to
  that call, so the tab opens at once. That is all it does: nothing is checked between the
  worker's start and the return of its address, so the dispatch event is saved as early as
  today. The `batch dispatch` command calls `show_sessions` after the event is saved. A
  dispatch by the driver is checked by the driver's own step at the end of the pass.
- **Adopt, replace and recover.** The commands call `show_sessions` after the operation
  succeeded and its event is saved.
- **Driver.** `fr.triage.session_tabs` builds the items that R8 names from the state on disk,
  with their tab names, groups them by runner and calls `show_sessions` on each runner that has
  it. The driver runs this in a `finally` around the whole `--yes` pass, so every way out of a
  pass reaches it. It needs no forge read. It is soft, like the restart of idle sessions: an
  error is one warning and never stops the pass, replaces its error or changes its exit code.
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
    hc_runner.py     # dispatch label, session_notes
+     HerdrCoreRunner.show_sessions
  packages/fr/src/fr/triage/
    wave_driver_ports.py    # session kinds the driver may use
+     PresenterLike
+   session_tabs.py         # a batch's session items, their tab names, the soft show step
    wave_driver_execute.py  # calls the step around every pass
  packages/fr/src/fr/commands/triage_batch_cmd.py     # session_supports; dispatch, adopt, replace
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
  R->>H: keep --off
  R->>W: tab.rename (only an unnamed tab)
  R->>H: label fr_tab (after a confirmed rename)
  R-->>D: visible, or a reason and hc attach
```

## Verification

strategy: candidate
- hidden-worker-docs: none — `fr docs check` (CI `docs-check`) and the `docs-accuracy` lens verify the pages

Two scenarios carry the other rows. `herdr-core-visible.sh` runs the installed candidate with a
stub hc and a stub `herdr-app` that keep the measured behaviour, `keep` and park included, in one state file; CI runs it.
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
6. a worker whose shell is killed: its terminal is `finished` and its tab goes;
7. the window closed: the dispatch succeeds, the output gives the reason and `hc attach`; the
   window opened again: the next pass shows that worker.

Evidence that reaches the PR holds no host, user or path outside this repo.

## Test Plan

Nothing to walk: the live walk runs before the merge, against the candidate build.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-herdr-visible-workers--visible-workers | `derio-net/super-fr` | `2026-12-batch-herdr-visible-workers--visible-workers` | — |
