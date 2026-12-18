---
title: "Herdr control sessions"
tldr: |
  Configure a batch's launch harness, run dispatch and drive inside herdr, or inside herdr-core (`hc`) with the `herdr-core` runner, and keep the control session in the stable primary checkout.
standalone_style: broadsheet
covers:
  - packages/fr-herdr/src/**
  - packages/fr/src/fr/triage/batch*.py
  - packages/fr/src/fr/triage/wave_driver*.py
  - packages/fr/src/fr/commands/triage_batch_cmd.py
reviewed: 2026-12-17 still true; checking batch members before launch does not change session handling; 2026-12-17 merged main into gates-and-queue, keeping the notes of both sides and checking the text against the merged code; 2026-12-17 fix/omp-recover-no-brief (#2077, an omp recovery under hc restores with no prompt and sends the HOLD when omp takes input; a repair that stops a recovery removes the new terminal when only its shell is in front, and a failed removal is done by hand; in the t8 review, an unsent HOLD stays target-ready and --repair --yes sends it; a done session gets a message only with its harness in front); 2026-12-16 herdr-core-restart-paths (#2073, fr finds an omp session file by the header omp writes, so a checkout below a dotted directory such as ~/.cache is found; #2074, a terminal hc recovered can be restarted, no session behaviour described here changed); 2026-12-16 fix/hc-opencode-prompt-dispatch t8 review (Enter for a fill-only OpenCode only after 5 settled seconds; the interrupt note names batch dispatch --repair; a Claude with a transcript is kept; one re-read is retried); 2026-12-16 fix/hc-opencode-prompt-dispatch (gh#2072, OpenCode 2.4.4 runs --prompt at launch; fr waits for the turn and presses Enter only for an OpenCode that fills its box; a dispatch that fails after the harness took the brief keeps the terminal and records the dispatch); 2026-12-16 herdr-core-runner review t8 (the brief file and the descriptor are 0600, the harness argv with the brief is visible to ps and `hc get`, a brief of 131072 bytes or more is refused before any terminal; an hc answer fr cannot read is an error, never an absent session; a failed `hc run` removes only a terminal that call created; dispatch and recovery check the shell of the new terminal); 2026-12-16 still true after run-name-followups (#2055, the driver reads a branch's run by the layout's own rule; no session behaviour changed); 2026-12-16 herdr-core-runner lens review (the brief reaches the harness from a private file, never on the line the shell is given; the host rule picks the host only for restart-idle and adopt --list, never the runner of a dispatch; a restart refused before any key leaves the session as it was, one stopped after a key names `fr-herdr repair`; the driver names an unreadable or pending terminal); 2026-12-16 still true after quiet-run-name-lookup (the driver's run lookup checks a cursor's run field; no session control changed); 2026-12-16 herdr-core-runner phase 3 (the herdr-core runner, how to choose it, the terminal labels, the brief on the launch line, the draft rule and --discard-drafts, restart-idle --host, replacement, recovery and cross-host recovery with --to herdr-core and --source-gone); 2026-12-16 the late close-out PR paragraph is gone with the collected close-out (gates-and-queue R30, p5-r5); 2026-12-16 still true; only a gate name in the driver's held line changed (gates-and-queue R29a); 2026-12-15 omp-harness phase 5 review (restart-idle skips omp panes unless --omp-discard-drafts, the driver never restarts one, replace on omp needs --discard-omp-draft, an omp recovery sends the HOLD); 2026-12-15 omp-harness phase 5 (omp batches dispatch on a session id fr chooses, restart, replacement and recovery by --restore, all behind herdr's own omp integration); 2026-12-13 fr-branch-layout phase 2, still true; the covered code now asks fr.artifacts.layout where an artifact is, with the same paths, messages and refusals; 2026-12-12 still true; only how the driver reads a merged PR's gate changes (walks-after-merge); 2026-12-09 quiet-cutover phase 3, still true; the covered files changed only where they spell the artifact root, now docs/fr; 2026-12-07 metadata-off-product-branch phase 2, still true, the driver's run and ledger reads changed place, not the session control this page describes; 2026-12-02 still true after queue-overlap-authority phases 1-2 (overlap sources, the queue order and trial hand-backs change no session control; a trial hand-back uses the same conflict brief); 2026-12-02 post-merge-steps still true after the merged push-settings-gate; 2026-12-02 still true after post-merge-steps (the wave driver imports landed state paths, described on fr-wave-driver; nothing here changes), and after the merged fix/queue-trust-required-checks and restart-fresh-sessions; 2026-12-01 still true; push-settings-gate phase 2 gates the operator-typed adopt, closeout, debt sweep and ops and tester gates, and adds a driver port, with no change to what this page says; 2026-12-02 still true after fix/queue-trust-required-checks (gh#1905; the queue landing changes no session control); 2026-12-01 restart-fresh-sessions phase 1 (a 10-minute fresh-session grace on the driver's restart and `fr-herdr restart-idle --grace`, lost names reported, a late close-out PR adopted or shown as a duplicate); 2026-12-01 still true after gate-blockers-shared, the driver gained a gate-held report, no session behaviour changed; 2026-11-30 queue-followups-2 phase 1 (a single-repo drive defaults its clone to the working directory's when its origin is the scope repo; no command or help line changed); 2026-11-30 still true after batch-driver-resilience (the driver's restart on new code and its lease release do not change session control or restart of herdr panes); 2026-11-30 still true after forge-text-redaction (the launch brief's rules are reworded; session control unchanged); 2026-11-30 herdr-restart-truth (restart skips a pane with running subagents, cancels Claude's background-work exit dialog with one Esc, never relaunches a session that moved to the background, and counts a resume ok only on a held match of the planned session id); 2026-11-30 still true; 2026-11-30 batch-driver-truth lens review (a restart whose agent list names no pane, or cannot be read, says "name not restored"; 2026-11-30 batch-driver-truth phase 3 (hand-backs go to the agent pane, a restart keeps the agent name, an owed eject hand-back is retried and shown as a Need); 2026-11-30 still true after batch-driver-truth phase 2 (the driver messages a done session like an idle one; 2026-11-30 still true after batch-driver-truth phase 1 (the driver's in-flight cap has one rule; 2026-11-29 still true after release-app-hardening-2 phase 1 (the queue's trust labels need write permission; 2026-11-29 still true after the; 2026-12-05 still true; the close-out and the driver now ask whether a gate holds a PR through one predicate that also counts a mistyped gate label (batch gate-truth-2); 2026-12-02 still true after queue-overlap-authority phases 1-2 (overlap sources, the queue order and trial hand-backs change no session control; a trial hand-back uses the same conflict brief); 2026-12-02 post-merge-steps still true after the merged push-settings-gate; 2026-12-02 still true after post-merge-steps (the wave driver imports landed state paths, described on fr-wave-driver; nothing here changes), and after the merged fix/queue-trust-required-checks and restart-fresh-sessions; 2026-12-01 still true; push-settings-gate phase 2 gates the operator-typed adopt, closeout, debt sweep and ops and tester gates, and adds a driver port, with no change to what this page says; 2026-12-02 still true after fix/queue-trust-required-checks (gh#1905; the queue landing changes no session control); 2026-12-01 restart-fresh-sessions phase 1 (a 10-minute fresh-session grace on the driver's restart and `fr-herdr restart-idle --grace`, lost names reported, a late close-out PR adopted or shown as a duplicate); 2026-12-01 still true after gate-blockers-shared, the driver gained a gate-held report, no session behaviour changed; 2026-11-30 queue-followups-2 phase 1 (a single-repo drive defaults its clone to the working directory's when its origin is the scope repo; no command or help line changed); 2026-11-30 still true after batch-driver-resilience (the driver's restart on new code and its lease release do not change session control or restart of herdr panes); 2026-11-30 still true after forge-text-redaction (the launch brief's rules are reworded; session control unchanged); 2026-11-30 herdr-restart-truth (restart skips a pane with running subagents, cancels Claude's background-work exit dialog with one Esc, never relaunches a session that moved to the background, and counts a resume ok only on a held match of the planned session id); 2026-11-30 still true; 2026-11-30 batch-driver-truth lens review (a restart whose agent list names no pane, or cannot be read, says "name not restored"; 2026-11-30 batch-driver-truth phase 3 (hand-backs go to the agent pane, a restart keeps the agent name, an owed eject hand-back is retried and shown as a Need); 2026-11-30 still true after batch-driver-truth phase 2 (the driver messages a done session like an idle one; 2026-11-30 still true after batch-driver-truth phase 1 (the driver's in-flight cap has one rule; 2026-11-29 still true after release-app-hardening-2 phase 1 (the queue's trust labels need write permission; 2026-11-29 still true after the
---

# Herdr control sessions

Configure a batch's `launch.harness` as `claude`, `opencode` or `omp`; the `launch.model`
of OpenCode and omp is an explicit provider/model. Run dispatch/drive inside herdr, or inside
herdr-core with the `herdr-core` runner (see [herdr-core sessions](#herdr-core-sessions)).
The control session lives in the stable primary checkout, not the branch workspace
that close-out can remove. Branch work still uses fr isolation.

`post_merge_restart: idle` uses the same eligibility as `fr-herdr restart-idle
--yes`. Preview without `--yes` first. Claude resumes; managed OpenCode recovers
fresh from durable cursors, records and journals. Never restart the initial goal.

The runner and terminal do not decide whether a fix needs a plan. The
[wave driver](explainers/fr-wave-driver.md) checks the batch's recorded `debug` skill
and the delivered run, even when you adopted the session on a branch you named yourself.

<!-- site:illustration pendants -->

## herdr-core sessions

herdr-core is the newer herdr. Its CLI is `hc`. The `herdr-core` runner starts each batch
session in an hc terminal. It takes the same harnesses as the `herdr` runner.

To choose it, set `defaults.launch.runner: herdr-core` in the repo's `.fr/triage.yaml`. To
choose it for one batch, add `--to herdr-core` to `fr triage batch dispatch`. Dispatch and
drive use the batch's `launch.runner` or `--to`. They do not read the environment to choose
the runner. Run dispatch and drive in an hc terminal. The runner needs `hc` on `PATH` and
`HC_TERMINAL_ID` in the environment.

The environment chooses the host only in two places. These are `fr-herdr restart-idle`, and
`fr triage batch adopt --list` with no `--to`. When `HERDR_ENV=1` is set, the host is classic
herdr. When only `HC_TERMINAL_ID` is set, the host is hc. In an hc terminal, the `herdr`
runner stops and its message names `herdr-core`.

Each batch gets one terminal: a login shell in the stable primary checkout, named with the
batch's agent name. fr puts two labels on it:

- `fr_item=<item id>` names the batch. fr finds a terminal by its name and then checks this
  label. A terminal with the label of another item is never the batch's terminal.
- `where=<space> / <tab>` places the terminal. The space is the batch's group. Without a
  group, fr uses the space of your own terminal. The tab is the run part of the item id. hc
  changes `where` when you move a terminal. So fr never finds a batch by it.

fr chooses the session id and starts the harness in that shell. fr writes the brief to a
private file in its cache. Only your user can read the file. fr sends the launch command to
the new shell with one `hc send`. The shell reads the brief from the file and gives it to the
harness as its first prompt. So the brief is not in the command. It does not go into the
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

**The draft rule.** hc cannot show if an input box holds a draft. The keys that exit a
harness discard a draft. So fr exits an hc session only when you accept that loss:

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

fr has no capture of omp's screen, so it cannot see a draft in omp's input box. And
`C-c C-c` discards a draft. So `fr-herdr restart-idle` skips every omp pane and reports
`omp draft not observable`. To restart idle omp panes and discard their drafts, add
`--discard-drafts` (old name `--omp-discard-drafts`). The driver's restart after `post_merge`
never adds it, so the driver never restarts an omp pane. `fr triage batch replace` on an omp
batch stops and names `--discard-drafts` (old name `--discard-omp-draft`). Add that flag to
accept that a draft is discarded. A recovery needs no flag, because the source pane is gone.

A new session can show as idle while it loads, so a restart leaves it alone for 10 minutes.
The driver does not restart a session that it started in this pass or in the last 10
minutes. Such a session is a dispatch, a close-out, a fresh conflict session or a
replacement.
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
Otherwise the report names `claude attach <id>`. When Claude showed no id, the report tells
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

## The board's background read

When the Batches page is drawn, the herdr runner reads the visible screen of an item's idle or
done Claude agent panes, one `pane read` each. The read tells an idle prompt with background
shells, monitors or subagents apart from a really idle one. It stops at the first pane of
the item that shows background work. A working tab and another agent kind are never read. A
pane that cannot be read, or that has no pane id, is skipped, and the background marks the
runner already found stay. A failure of the whole read adds one note to the page and no
background reading.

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
Judgements writers stamp schema 16 (read 1–16); engine-owned replacement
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
hand-back as owed first. A message that fails is sent again on each pass until the hand-back is recorded. After
30 minutes the board shows a "Hand-back owed" Need, which names the session's status when the
board could read it.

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
