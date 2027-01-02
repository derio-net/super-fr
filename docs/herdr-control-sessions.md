---
title: "Herdr control sessions"
tldr: |
  Configure a batch's launch harness, run dispatch and drive inside herdr, or inside herdr-core (`hc`) with the `herdr-core` runner, and keep the control session in the stable primary checkout.
standalone_style: broadsheet
covers:
  - packages/fr-herdr/src/**
  - packages/fr/src/fr/triage/batch*.py
  - packages/fr/src/fr/triage/wave_driver*.py
  - packages/fr/src/fr/triage/activity.py
  - packages/fr/src/fr/triage/session_watch.py
  - packages/fr/src/fr/triage/scope_config.py
  - packages/fr/src/fr/triage/session_tabs.py
  - packages/fr/src/fr/commands/triage_batch_cmd.py
---

# Herdr control sessions

Configure a batch's `launch.harness` as `claude`, `opencode` or `omp`; the `launch.model`
of OpenCode and omp is an explicit provider/model. Run dispatch/drive inside herdr, or inside
herdr-core with the `herdr-core` runner (see [herdr-core sessions](#herdr-core-sessions)).
The control session lives in the stable primary checkout, not the branch workspace
that close-out can remove. Branch work still uses fr isolation.

If a placement move names an old collected close-out, do not restart the driver to
clear it. [Preview that item](explainers/fr-triage.md#when-an-old-collected-close-out-blocks-a-placement-move)
in the original scope. `--inactive` confirms you checked that the session stopped;
it does not stop or inspect a pane.

`post_merge_restart: idle` uses the same eligibility as `fr-herdr restart-idle
--yes`. Preview without `--yes` first. Claude resumes; managed OpenCode recovers
fresh from durable cursors, records and journals. Never restart the initial goal.
The driver's restart leaves out a batch session whose branch lacks a landing recorded for it, and
says so once; `fr triage batch replace` refuses such a session and names the recovery.

The runner and terminal do not decide whether a fix needs a plan. The
[wave driver](explainers/fr-wave-driver.md) checks the batch's recorded `debug` skill
and the delivered run, also for a session that you adopted.

<!-- site:illustration pendants -->

## herdr-core sessions

herdr-core is the newer herdr. Its CLI is `hc`. The `herdr-core` runner starts each batch
session in an hc terminal. It takes the same harnesses as the `herdr` runner.

To choose it, set `defaults.launch.runner: herdr-core` in the repo's `.fr/triage.yaml`. That
file is in its configuration space: under quiet, the `fr-config` branch, changed by a pull
request into that branch. To
choose it for one batch, add `--to herdr-core` to `fr triage batch dispatch`. Dispatch and
drive use the batch's `launch.runner` or `--to`. They do not read the environment to choose
the runner. Run dispatch and drive in an hc terminal. The runner needs `hc` on `PATH` and
`HC_TERMINAL_ID` in the environment.

The environment chooses the host only in two places. These are `fr-herdr restart-idle`, and
`fr triage batch adopt --list` with no `--to`. When `HERDR_ENV=1` is set, the host is classic
herdr. When only `HC_TERMINAL_ID` is set, the host is hc. In an hc terminal, the `herdr`
runner stops and its message names `herdr-core`.

Each batch gets one terminal: a login shell in the stable primary checkout, named with the
batch's agent name. fr puts these labels on it:

- `fr_item=<item id>` names the batch. fr finds a terminal by its name and then checks this
  label. A terminal with the label of another item is never the batch's terminal.
- `where=<space> / <tab>` places the terminal. The space is the batch's group. Without a
  group, fr uses the space of your own terminal. The tab is the run part of the item id. hc
  changes `where` when you move a terminal. So fr never finds a batch by it.
- `herdr.space=<space id>` shows the terminal in a Herdr tab, and `fr_tab=<name>` records the
  name fr gave that tab. See [workers in Herdr tabs](#workers-in-herdr-tabs).

fr chooses the session id and starts the harness in that shell. fr writes the brief to a
private file in its cache. Only your user can read the file. fr sends the launch command to
the new shell with one `hc send`. The shell reads the brief from the file and gives it to the
harness as its first prompt. The line runs the harness through `command`, so the shell
uses the program on `PATH`. It does not run an alias or a function of yours with the same name. When only an alias
gives you the harness, put the program on `PATH`. The brief is not in the command. It does not go into the
shell's history. fr deletes the file when the harness has the brief, and also when the launch
fails. Then the harness gets the brief:

- Claude runs the brief as its first prompt.
- OpenCode gets the brief with `--prompt`. OpenCode 2.4.4 runs it when it starts. Then
  the wait of fr ends when hc shows that the turn started. Nobody saw an OpenCode that only
  puts the brief in its input box. For such a version, fr presses Enter once. Before that,
  the box must hold the brief and the status of hc must stay the same for 5 seconds. Then
  the Enter cannot send the brief a second time.
- omp gives the brief to its model.

The turn number that hc shows is the number of the terminal, not of one harness. A
restarted harness continues the number. So fr counts a turn only when the number is above
the number before the launch.

**A launch that fails after the harness took the brief.** Sometimes the wait fails, for
example because an `hc` call fails, but the harness already works on the brief. Then the
session does the work of the batch. fr reads the terminal again before it removes anything.
If the harness that fr started works on the brief, fr keeps the terminal:

- After an error, fr records the dispatch and writes a warning with the error.
- After an interrupt (Ctrl-C), fr keeps the descriptor as pending. Look at the terminal.
  Then run this command: `fr-herdr repair <address> --yes`

  For a batch, also record the dispatch with this command: `fr triage batch dispatch <id>
  --repair --yes --handle <address>`

  When the repo reserves versions, add `--reserved-version <version>` to it. The note of
  the interrupt gives both commands.

When the first read of the terminal fails, fr reads it one more time. The terminal is
removed only when the harness did not take the brief, for example at Claude's trust
dialog. Claude stops at a permission prompt in its first turn too. Then Claude has a
transcript for the session, so fr keeps that session.

**What is private and what is not.** These copies of the brief are private to your user:

- the brief file. Its mode is 0600.
- the session's descriptor in fr's cache. fr keeps the brief there, for example for a
  close-out and for a hand-back. Its mode is 0600.

The brief is not in the shell's history. But the brief is one argument of the harness's
command. So other users and programs on the machine can see it:

- `ps` and other process lists show the command of the harness, with the brief.
- `hc get` shows the command of the harness in `foreground.argv`, with the brief.

Do not put a secret in a brief.

A brief has a size limit.

- Linux does not accept one argument of 131072 bytes or more.
- That limit counts the NUL byte at the end of the argument.
- fr stops before it opens a terminal when a brief is too long.
- The error gives the size of the brief.

fr never sends a brief to a running harness with `hc send`. The reason is that hc puts the
text that it sends to a harness in an `<hc from>` wrapper. A later message from the driver, for example
a hand-back, goes to an idle harness with `hc send`.

**The draft rule.** hc does not report a draft in an input box. A notice reads the box from
the screen (see [Waits and notices](#waits-and-notices)), but a restart does not. The keys that
exit a harness discard a draft. So fr exits an hc session only when you accept that loss:

- `fr-herdr restart-idle --discard-drafts` restarts idle sessions. Without the flag, it
  restarts no hc session and reports `draft not observable`. `--omp-discard-drafts` is the
  old name of the flag.
- `fr triage batch replace --discard-drafts` replaces a session. Without the flag, it stops
  and names the flag. `--discard-omp-draft` is the old name of the flag.

The driver's restart after `post_merge` never gives the flag. It restarts no hc session. It
writes one line with the number of sessions that it did not restart.

`fr-herdr restart-idle` acts on the host of the terminal that you run it in. Add `--host
herdr` or `--host hc` to choose the host. When fr cannot find a host, the command stops.

A restart keeps the terminal and its address. fr presses the exit keys of the harness. Then
it types the new launch command into the shell with `hc keys`. Claude resumes its session and
omp restores its session. OpenCode starts fresh from the reconstructed brief, which the shell
reads from a private file. The shell must be bash or zsh.

When fr stops a restart before it presses a key, the session does not change. When fr stops
after a key, it leaves a repair checkpoint. Later restarts, messages and replacements skip
that session. The line for the session names the next step. Put the harness back in the
terminal (the line gives the command for Claude and omp). Then run `fr-herdr repair <address>
--yes`. fr checks that the harness and its session are in front, and it sets the session
active again. Without `--yes`, the command only shows the change. The driver can fail to
read a terminal, or find a repair checkpoint on it. Then it writes a `restart failed` line
with the address of the terminal and the reason.

`fr triage batch replace` replaces an hc session in its own terminal. The checkpoints,
`--repair` and the pending checks are the same as under herdr. Before fr presses a key, the
file of the current session must exist (the Claude transcript or the omp session file).
To find the omp file, fr looks for its session id in any folder below
`~/.omp/agent/sessions`. It takes the file only when its header names that session and the
checkout of the batch. The
runner does not change: it
is the runner that the latest dispatch of the batch names. Only omp can replace omp, and it
restores its session on the new model. Claude and OpenCode start fresh from the
reconstructed brief.

**Recovery.** When the terminal is gone, `fr triage batch replace <id> --recover --harness
claude|opencode|omp --model <model> --reason <why>` opens a new terminal. The new terminal
has the same `fr_item` label. Its `where` label has the space of the old terminal when hc
still has the old terminal (`finished`). Else, it has the space of your own terminal, because
the command does not know the group of the batch. As in a dispatch, one `hc send` sends the
launch line to the new shell. For Claude and OpenCode, the shell reads the HOLD brief (see
below) from a private file. omp takes no prompt with `--restore` (omp 19.7.0). So the omp
line has no brief. fr waits until omp is in front on its session, idle or working. Then fr
sends the HOLD to omp with `hc send --if idle` when omp takes input, as in
[omp sessions](#omp-sessions). Recovery reopens a recorded Claude or omp session when its file exists (the Claude
transcript or the omp session file). Else Claude and OpenCode start fresh, and an omp
recovery stops. The recovery starts only when the old terminal is
gone:

- `hc get` answers `not_found` or `finished` for the old terminal;
- no live terminal has the batch's `fr_item` label;
- no live terminal has the batch's name.

fr removes a finished terminal (`hc rm`) before it opens the new one. It saves the recovery
intent before it opens the terminal, so `--repair` can find the new terminal later. When
`--repair` finds only the shell in front in the new terminal, it stops the recovery and sends
nothing. Then fr removes that terminal (`hc kill`, `hc rm`), so that a new `--recover` can
start. This applies to every harness. When hc refuses the kill or the removal, the recovery
stays stopped and the error names both commands. Run `hc kill <address>` and
`hc rm <address>` yourself, then start a new `--recover`.

**Cross-host recovery.** A batch on classic herdr moves to herdr-core only through recovery.
The command is `fr triage batch replace <id> --recover --to herdr-core --harness <harness>
--model <model> --reason <why>`. fr finds the batch's classic descriptor in its cache. fr uses only a
descriptor of the current dispatch of the batch. An OpenCode or omp descriptor must not be
older than that dispatch. A Claude descriptor must have the session of a successful
replacement after that dispatch. fr ignores any other descriptor. The herdr server of the
batch must be gone: its socket does not exist, or herdr answers `server_not_running` for that
socket. The session id comes from the descriptor. When fr has no descriptor, it cannot name
the server. Then the default herdr server must answer `server_not_running`, and you must add
`--source-gone`. fr can fail to read a descriptor file in its cache. It can also fail to
find out if a descriptor of the batch is from the current dispatch. In both cases, the
recovery stops and names the file. fr does not read herdr's panes, `HERDR_WORKSPACE_ID` or
herdr's omp integration. When the recovery succeeds, fr records a replacement and then a new dispatch on
herdr-core. Every later read, restart and replacement of the batch uses herdr-core. The new
dispatch is not a new start of the work. The batch keeps its hand-back count, a held conflict,
its PRs, its idle age and its one running mark on the board. An
in-place replacement never changes the runner.

### Workers in Herdr tabs

The Herdr window shows an hc terminal only when the terminal has the label
`herdr.space=<space id>`. So fr puts each batch worker in a tab of the window and checks it.
This was measured with hc 0.1.23 and herdr-app 0.1.21 on macOS.

**Which space.** fr uses the space that shows the driver. That is the space of the pane
that holds the terminal fr runs in. When that terminal has no pane, fr goes up its parents
(hc's `parent`) to the first one that has a pane. A driver usually runs hidden, as a helper
of another terminal, so this is often the terminal that started it. `herdr-app ls` must list
the terminal once, with its address and its hc name. It must also list the space that the
`herdr.space` label of the terminal names. Only then does fr count the terminal as in a pane.
This proves that the window shows your hc core. fr never finds a space by its name. When fr
finds no space, it writes no label and the worker runs hidden.

**Dispatch.** `fr triage batch dispatch` gives the new terminal the label in its `hc run`,
so the tab opens at once. Nothing is checked between the start of the worker and the record
of the dispatch. First, fr saves the dispatch event and writes the labels and comments on the
forge. Then it checks the window, also when a forge write failed. The worker is visible only
when `herdr-app ls` lists its terminal in a pane. fr waits up to 10 seconds for that.

`fr triage batch adopt` and a successful `fr triage batch replace` check the worker in the
same way after they save their event. This includes a recovery into a new terminal. Sometimes
the runner has no live session for the batch any more. Then the command says so. It gives the
recorded handle and the command `fr triage batch replace <id> --recover`.

**Every driver pass.** Once the driver holds its lease, at the end of each `--yes` pass it
shows every live worker of its batches that has no pane. This includes the batch's session,
its fresh conflict and archive-conflict sessions and a close-out session that a runner
started. It also includes a worker that you parked. A worker that has a pane stays where it
is. When the worker already has a `herdr.space` label but no pane, fr does not change the
label. It says so and gives `hc attach <address>`. The pass reads no forge for this. When it
fails, the pass says so once and goes on. Its own result does not change. A pass that you
stop, with Ctrl-C or a signal, shows nothing, so the driver ends at once. A pass that cannot
fetch the state or take the lease shows nothing either, because a driver without the lease
must not act.

The pass leaves out these batches:

- a batch that nobody dispatched
- a cancelled or obsolete batch
- a batch whose repo left the scope
- a batch whose close-out is archived

A batch whose pull request was closed unmerged is not left out. Its worker can still wait for
an answer. A driver that you start for named batches shows only the workers of those batches.
With no batch ids, the driver shows the workers of every dispatched batch of the scope. This
includes a batch with no wave, which the driver does not drive.

**Tab names.** fr names a tab with the batch id and its issue numbers, for example
`herdr-visible-workers #2290`. A conflict session adds `conflict 1`. An archive-conflict
session adds `archive conflict 1`. A close-out session adds `close-out`. A close-out of
several batches has the name of its own run, for example `closeout-2026-12-29-1`.

fr names a tab only when nobody named it and the worker is the only terminal in it. Also, fr
must have put the worker there, or must never have named the tab. The label `fr_tab` holds
the name that fr gave. When fr puts a worker in a new tab, it removes the old `fr_tab` in the
same `hc label` call. Just before it names a tab, fr checks the tab once more. So a name that
you gave while fr waited stays. A tab that you named or moved keeps its name. To find a
worker, fr uses only its `fr_item` label and its hc name, never a tab or a space.

**Nothing changes for the worker.** Showing a worker sends it no input. It does not start,
stop or restart the worker. A draft and an unanswered question stay. The shown space, the
shown tab and the focused pane do not change. fr runs only `herdr-app ls` and
`herdr-app do tab.rename`.

**keep.** Herdr turns on hc's `keep` for a terminal that it shows. Then hc brings a dead
shell back as a new shell, and the driver cannot see that the worker ended. So fr turns
`keep` off for each worker in a pane. A worker in a tab then ends as a hidden one does: its
terminal is `finished`, the driver reports it and `--recover` can replace it. When fr cannot
turn `keep` off, it says so.

**With no window.** hc work does not need Herdr. Workers start, get messages, restart and
close as before in each of these cases:

- `herdr-app` is not on `PATH`.
- No window is open.
- The window does not answer.
- fr cannot read the answer.

Each `herdr-app` call ends within 5 seconds. Then fr says that it cannot confirm the worker.
The line gives the reason, the address of the terminal and the command that reaches the
worker:

```sh
hc attach <address>
```

The driver says each reason once for each worker, until it sees the worker in a tab. When two
or more live terminals have the label of one item, fr changes none of them and gives their
addresses.

**The board.** A worker can wait for an answer while it has no pane, or while fr cannot tell.
Then its row under **Needs you now** on Overview says so after the wait's age, and
gives `hc attach <address>`. This holds for each session of a batch, its conflict sessions
too. The hint on the batch's card on the Operations page says the same for the batch's own
session and its close-out session. A worker in a tab has no such note. Reading the board
changes nothing. The session watch, which reads the workers every 15 seconds, does not ask
the window ([waits and notices](#waits-and-notices)).

## Waits and notices

**Before you rely on notices**, do three things:

1. Label the orchestrator's terminal: `hc label <terminal> fr_orchestrator=<scope id>`.
   `fr triage drive status` prints the label with your scope's id.
2. Turn off its prompt predictions. For omp, set `composer.predictions: false` in its
   settings. For Claude Code, set `promptSuggestionEnabled: false`. fr types nothing into a
   box that shows text. It cannot tell a prediction from a draft.
3. Set the `alert` command in `scope.yaml` (see below). Then you hear of a wait that the
   orchestrator does not get.

With the default settings a prediction can stay in the box for hours. A wait then never reaches
the orchestrator, for a whole night if no one types. Only the `alert` command, the driver's
output, the pages and `fr triage drive status` show it.

The driver's session watch reads each batch session with `hc get`, every 15 seconds. It reads
the status, its kind and `status_ms`. It does not read `status.msg`: that is the text of the
question. A session waits for your answer only when hc reports it `blocked` with the kind
`question` or `permission`. The wait's age counts from `status_ms`.

**When notices come.** fr tells the orchestrator when a wait opens, again after 5 minutes,
and an escalation after 15 minutes. The times count from the wait's own age, not from the
driver's passes. Waits that are due at the same moment go into one message. A wait that fr
first sees after 17 hours gets one escalation. An answer ends that wait's notices. A second
question in the same session is a new wait, and starts again at the first notice.

**The orchestrator.** fr looks it up for each notice:

1. The one live terminal labelled `fr_orchestrator=<scope id>`.
2. Else the driver's own terminal, when a coding agent runs in front there.
3. Else the parent of the driver's terminal.

`fr triage drive status` names the label with your scope's id. Set it with
`hc label <terminal> fr_orchestrator=<scope id>`. With two or more labelled terminals the
label does not decide, and each notice says so. A terminal with an `fr_item` label is a
batch's terminal, and fr never sends a notice there.

**When fr types.** fr types a notice only when all of these hold:

- omp, Claude or OpenCode runs in front in the orchestrator's terminal.
- hc reports it idle, done or working.
- fr sees that its input box is empty.

A draft, a form, an error, a screen that fr cannot read or another harness means that fr
types nothing. The send has `--if idle` or `--if working`, so hc refuses when the status
changed. A done terminal is read again just before the send. fr never presses keys in the
orchestrator's terminal and never uses `--force`. A notice to a working harness lands in its
turn.

What fr can see of the box, in `hc read`'s plain text:

- omp: the line between the last two rules. It is blank when the box is empty. Typed text
  starts at the left edge. omp's composer also predicts your next prompt there, and plain
  text cannot tell that from a draft. So fr types nothing while a prediction shows. To get
  notices into an omp orchestrator, turn the predictions off in its settings:
  `composer.predictions: false`. A fresh omp shows a hint far to the right. fr types nothing
  there until omp's first turn has ended. In a git repo, fr's omp extension adds its own line
  below omp's status line, for example `main · no fr-isolation`. fr knows that line. When
  another extension also writes there, fr types nothing.
- Claude: `❯` alone is an empty box. Claude suggests a next prompt there right after the
  start and after its replies. fr cannot tell that from a draft, so it types nothing.
- OpenCode: the `┃` rows of its box.

What is left: you start to type after fr looked. Then hc holds the send for up to 60 seconds
while you type. When you stop for a minute with a draft in the box, hc joins the notice to
your draft and submits both.

**When a notice does not arrive.** fr saves its intent before the send, then the outcome.
A notice that hc refused, or that fr did not send, is undelivered. fr says why once, and tries
again 15 seconds after each try. It stops when the notice arrives, a later notice replaces it,
or the wait ends. Sometimes fr cannot tell whether a notice arrived: a timeout, or a driver
that stopped during the send. Such a notice is unsure. fr never sends it again at that level.

**The alert command.** Add an `alert` argument list to the scope's `scope.yaml`, like
`publish`. It runs with no shell, in the scope's state folder, with a limit of 20 seconds.
In each word, fr fills in `{level}` (`new`, `reminder`, `escalation`), `{count}`, `{text}` (the
notice) and `{scope_id}`. The command runs for an escalation, and for a notice that did not
arrive or may not have. It runs once per wait and level. For each notice, fr reads `scope.yaml`
again, so a command you add while the driver runs counts. The notice's outcome is saved before
the command runs. When a stop or a crash cuts a command, fr does not run it again. A failure is one
warning. It names each batch and level the command ran for, the program and its exit code. It
never shows the arguments. For example:

```text
the alert command failed for a (escalation), b (reminder): curl exited 22
```

```yaml
alert: ["terminal-notifier", "-title", "fr: {count} waiting ({level})", "-message", "{text}"]
```

**Where you see it.** Every notice is a line in the driver's output and in `drive.log`. The
Operations and Overview pages show each open wait with its last notice: the terminal it went to,
or why it did not arrive. `fr triage drive status` shows them too, and the orchestrator's
terminal or why there is none. When the `alert` command failed for the wait's last notice, all
three say so. The wait's line then ends with `; the alert command failed: <cause>`.

Sometimes no Herdr tab shows the worker, or fr cannot tell. Then its row on Overview
and the hint on its batch's card say so ([the board](#workers-in-herdr-tabs)). When fr cannot
use `hc`, the cause says so: `hc is not on PATH`, `no answer in time`, or the kind of hc's
error.

**What fr cannot see.** Classic herdr and Claude cloud sessions report a block without a
reason. Such a session shows as "blocked, reason unknown" and gets no notices. The cloud's
`drive pass` gives no notices.

## omp sessions

An omp batch needs herdr's own omp integration. Run `herdr integration install omp` once
(it needs the directory `~/.omp/agent/extensions`, so start omp once first). Without it,
herdr shows an omp pane as idle all the time and reports no session for it. So fr reads
`herdr integration status` before each omp dispatch, restart, replacement and recovery,
and stops unless the omp line reads `current`. An `outdated` line stops it too; the same
command fixes it.

At dispatch, fr chooses a session id (a lowercase UUID), starts
`omp --session-id <uuid> --model <provider/model>` and records the id in the pane's local
managed state. A restart, a replacement and a recovery all reopen that session with
`omp --restore <uuid> --model <model>`, so the run's turn and its subagents continue. A
restart sends no brief. A replacement sends none either, unless the session is a recovered
one: then it sends the HOLD again. A recovery sends the HOLD brief (see below) after the
restore, with the same submission checkpoints as Claude and OpenCode. Under herdr-core, fr
sends it with `hc send --if idle`. A restored session
can continue its turn. fr accepts that as a restore and waits up to 5 minutes for the turn
to end. Then fr sends the HOLD. When the session does not take input in that time, fr sends
nothing. Under herdr, fr records `submission-uncertain`. Under herdr-core, fr records
`target-ready`. It writes `submission-started` only just before the send. Then `--repair
--yes` sends the HOLD when omp takes input. While omp still works, `--repair` stops and
tells you to run it again later. You can also stop omp (`C-c C-c`); then `--repair` stops the
recovery. A `done` omp gets the HOLD only when fr reads it again and finds it still `done`,
with omp in front. If omp has exited, its shell does not get the HOLD. A driver message to a
`done` session follows the same rule.

To stop omp, fr sends one `C-c C-c`. One `C-c` only clears the omp prompt. A replacement
keeps omp as the harness and changes only the model. A session that fr did not start, such
as an adopted one, has no recorded id. So fr does not restart, replace or recover it. The
message names the pane, and fr sends nothing to herdr about that pane.

A restart does not look for a draft in omp's input box, under herdr or herdr-core. Only a
[notice](#waits-and-notices) on herdr-core reads that box. And `C-c C-c` discards a draft.
So `fr-herdr restart-idle` skips every omp pane and reports `omp draft not observable`. To
restart idle omp panes and discard their drafts, add `--discard-drafts` (old name
`--omp-discard-drafts`). The driver's restart after `post_merge` never adds it, so the driver
never restarts an omp pane. `fr triage batch replace` on an omp batch stops and names
`--discard-drafts` (old name `--discard-omp-draft`). Add that flag to accept that a draft is
discarded. A recovery needs no flag, because the source pane is gone.

A new session can show as idle while it loads, so a restart leaves it alone for 10 minutes.
The driver does not restart a session that it started in this pass or in the last 10
minutes. Such a session is a dispatch, a fresh conflict session or a replacement. When a batch is finished, the driver closes all of these that it started for
the batch, a conflict session too. It leaves one that is working or blocked for a later pass.
`fr-herdr restart-idle` also skips a Claude pane whose `claude` process is younger than 10
minutes, and reports `fresh`. When it cannot read the age of the process, it skips the pane
and reports `age unreadable`. Use `--grace SECONDS` to change the time, or `--grace 0` to
restart young panes on purpose. The driver says once how many panes it skipped because their
age was unreadable.

Delivered drafts HOLD. A current handback needs a branch head that matches, and live
mergeability. Close-out pickup keeps the delivery/merge gates.

Drafts and command overlays can report idle, so status alone is not enough.
OpenCode title-based readiness can come before its usable textarea. Before one prompt,
initial dispatch, restart and replacement wait, for a bounded time, for a rendered focused
empty input region. That region must be under the expected foreground
process/name/model/base-cwd identity. An ambiguous stalled submission is still never
replayed or given an unverified Enter.

Caller/excluded panes and unknown layouts/processes are skipped. A pane with running
subagents is skipped too: `↓ to manage` on the status line, or any row in the agent
panel, shows them. The runner never clears drafts or answers dialogs. It sends
Esc in two cases only, and Esc cancels the screen without stopping any work. If `/exit` opens
Claude's "Background work is running" dialog, the runner sends one Esc, reports
`exit-background-work`, and does not restart that pane. Wait for the work to end, then run
the restart again. A session that moved to the background is never relaunched, and the
report says `moved-to-background`. If Claude offers "esc returns to it", the runner sends
one Esc. The Esc brings the session back to the pane: wait, then run the restart again.
Otherwise the report names `command claude attach <id>`. When Claude showed no id, the report tells
you to open the session from `claude agents`. If an Esc does not reach the pane, the report
says so. Then press Esc in that pane yourself, never Enter. If `/exit` never takes effect,
the report says `exit-timeout (claude still in front)`. It gives no command to type, because
Claude still owns the pane. A restart counts as done
only when the pane reports the planned session id for five seconds with the input box
showing. If the pane reports another id, the report names both ids. Failed restarts leave
non-active descriptors and recovery instructions, and each failure names its own
recovery. Inspect the pane before you recover it manually. Never
blindly resend a brief with uncertain uptake. See
[`fr-herdr`](../packages/fr-herdr/README.md) for cache/observation limits.

## The background read

When the driver, its session watch or a page reads the sessions, the herdr runner also
reads the visible screen of an item's idle or done Claude agent panes, one `pane read` each.
The read tells an idle prompt with background shells, monitors or subagents apart from a
really idle one. It stops at the first pane of the item that shows background work. A working
or blocked tab and another agent kind are never read, and a pane with no pane id is skipped.
A pane that cannot be read leaves only its item unread, with the cause. The pages then show
that item as unknown. It keeps its worker slot while its batch is in flight or inside its
[24 hours](explainers/fr-wave-driver.md#why-are-there-two-limits), because a state fr cannot
read is never a free slot. When herdr cannot list its agents, every idle or done item is unread in the same
way. Working and blocked items keep their status.

<!-- site:illustration robot-sizes -->

## Audited replacement

`fr triage batch replace <id> --model <model> --reason <why>` previews a model-only
change. Add `--harness claude|opencode` to change clients (omp only to omp), always with an explicit
target model. Add `--yes` after inspection; scope/checkout options work as in dispatch.
Ordinary batch edit remains frozen after dispatch.

Only an unmerged dispatched/pr-open herdr batch with one idle/done agent that matches
can be replaced. A fresh forge branch-PR lookup is mandatory, not cached facts alone.
Replacement keeps original dispatch time, reservation, branch, workspace, PR,
tab, pane and fr-derived name. It launches fresh from the primary checkout and
reconstructs durable state, never the source transcript or initial goal.

Scope ownership comes before shared server/pane ownership. On contention, the command
stops without input. Both OS locks are independently verified. Use reliable local
`FR_TRIAGE_LOCK_DIR` and `FR_HERDR_CACHE_DIR` when shared storage cannot enforce locks.
An empty `FR_TRIAGE_LOCK_DIR` means the default, `~/.cache/fr/triage-locks/`. fr creates that
directory with mode 0700. A directory you own loses group and other write permission. The
exception is one with the sticky bit in which others may write, such as `/tmp` for root. That
directory is shared with other users, so fr refuses it and leaves it as it is. Use a directory
you own that is not shared.

A directory another user owns is refused before fr creates anything in it. Each triage lock file
must be your own regular file with one link, and fr makes it mode 0600. A link, a FIFO, a
directory or another user's file at a triage lock's path is refused, never waited on: remove it.
The pane locks under `FR_HERDR_CACHE_DIR` are not checked this way, so point it only at a
directory that nobody else can write in.
Judgements writers stamp schema 22 (read 1–22); engine-owned replacement
attempt/success/failure events are audit only, not dispatch/cancel transitions.

A hand-back goes to the pane of the one agent in the batch's labelled tab
(`herdr agent prompt <pane>`), so an agent with no name still receives it. A tab with no
agent, or with more than one, is an error that names the item, and nothing is sent. A
restart gives the resumed agent its name back when herdr lists it under another name or none.
Sometimes the name cannot come back: herdr lists no agent in that pane, its list cannot be
read, or it does not accept the rename. The list can also show another name after the rename.
Then the restart still counts as done and says "name not restored" with the reason. The driver
counts these panes on its `restart:` line and writes `restart: name not restored <pane>:
<reason>` for each, because a runner finds a session by its name.

When the merge queue ejects a pull request for a conflict or a red combination, it records the
hand-back as owed first. A message that fails is sent again on each pass that
reads the repo, until the hand-back is recorded. Unless the quota is low, that is at least
every 15 minutes. After
30 minutes the board shows a "Hand-back owed" Need, which names the session's status when the
board could read it, or the repo's test policy when the driver could not read that and holds the
hand-back for it.

Partial failures return nonzero with a pending descriptor/attempt and inspection
instructions. They never close the tab, delete transcripts/worktrees or restore the
source automatically. Inspect the source, target or shell that is still there. Then preview
`replace <id> --repair --reason <inspection>` and act with `--yes`. Repair sends no
prompt and launches nothing.

To finalize success, fr needs persisted uptake confirmation AND a live target that matches.
An uncertain/pre-submission target must be inspected/recovered, not blindly re-sent.
You can return it manually to the original source or to a confirmed shell. That lets fr
reconcile a failed/aborted attempt. Repair promotes the descriptor after an already-saved
batch success, without a duplicate success event. Restart skips unresolved descriptors.

## Closed-source recovery (explicit, held)

When a dispatched/pr-open unmerged herdr batch's control pane is **positively absent**,
preview `fr triage batch replace <id> --recover --harness opencode|omp --model
openai/gpt-6.1-sol --reason <why> --repo <owner/repo> --checkout <primary-clone>`.
Use the exact scope's `--org` instead of `--repo` for an org scope, and its `--dir`
when state is stored explicitly. Do not accidentally select a similarly named batch
in another scope. Add `--yes` only as a separate operator approval after inspection.
The preview writes/sends nothing; same-model recovery is allowed.

Recovery observes complete fresh global **pane**, **tab** and **agent** rosters.
Shell panes count: tab labels join to panes by `tab_id`, never guessed pane ids.
Recovery stops on any of these: an item/name that still exists, a reused original pane,
an incomplete/ambiguous observation, or a caller-self target. It also stops on a live driver,
lock contention, or a branch cursor that is absent, unreadable or ambiguous.

Dirty work is preserved, never reset or cleaned.
Ordinary replacement still needs a live idle/done source that matches; dispatch is
not recovery. Under herdr, only an explicit OpenCode or omp provider/model target is
supported. An omp target reopens the recorded session (`--restore`) in the new pane; an
OpenCode one is fresh. Under herdr-core, Claude is supported too (see
[herdr-core sessions](#herdr-core-sessions)).

The fresh herdr-allocated pane starts from the stable primary checkout with `--auto`.
These stay unchanged: its canonical item/name, its current branch/workspace, the original
dispatch/time/reservation, and the members, dependencies, claims and PR gates. Only a successful
audited outcome changes effective pane ownership; a failed/pending target does not.
The observed new harness session id is attribution, not a claim on a unit that runs.

Every recovered session starts **HOLD: acknowledge/report-only**. It may inspect the
cursor, records, journal and pending gates read-only. It may not mutate, abandon or
redispatch units, or bind itself automatically. It may not answer questions/gates, or approve/ready/
merge PRs.

Release needs a **separate explicit operator instruction to that session**.
Managed reconstruction/restart begins in HOLD again, before conflict or unfinished/
delivered continuation. Recovery never restarts the org driver automatically.

Local durable recovery intent is keyed by server/socket, item and original source pane
in `FR_HERDR_CACHE_DIR` (`*.recovery.json`), **before allocation**. It keeps the attempt,
branch and target model. Then it keeps actual target ownership, even if the first pane
descriptor or batch attempt write fails. Checkpoints include allocation-pending, prepared,
launch-started, target-ready, submission-started/uncertain and uptake-confirmed.

Inspect the error's pane/checkpoint and both stores. Never delete a possibly-live target.
Preview/act `replace <id> --repair --reason <inspection> [--yes]` with the same scope/
checkout. Do not supply `--recover`, harness or model on repair. Repair finds
uncertain allocation through fresh item-labelled rosters and launches/sends nothing.

Success needs persisted uptake AND the observed session id that matches. Confirmed absent
allocation or a confirmed shell may be aborted. Any later allocation needs a **new
explicit recovery act**, never an automatic retry. Unknown truth stays pending.

Automated candidate scenarios are fake-backed and prove persistence/CLI contracts,
not native terminal behavior. `bash tests/scenarios/herdr-closed-recovery-live.sh`
prints the **post-merge Tester** disposable operator walk; `--record-verdict` is for
an interactive operator with a nonempty redacted observation log. The live row stays
walk-owed until that walk passes. Never use real paused org batches for this walk.
Render/drive unification (#1216) is unrelated and outside this feature.

Run `bash tests/scenarios/herdr-opencode-live.sh` for the scoped pre-merge disposable-session walk;
use `--record-verdict` only after every check was observed and logged. Client-live
evidence stays owed before Ready, independently of installed-candidate evidence
(Refs #1089). Automated instruction tests do not claim a live pass.

Current-conflict selection/reconstruction may be checked read-only against a PR that
already has a conflict. Match its real head, and inspect handback-before-HOLD and
obsolete-head suppression. Do not send or execute its conflict instructions.
Actual merged-PR pickup/verify-merge/archive and session cleanup belong to
`herdr-opencode-closeout-live`, immediately post-merge. This split does not claim
conflict resolution or close-out was observed before merge.
