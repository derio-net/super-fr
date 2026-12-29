# fr-herdr

The `herdr` runner accepts run-unit work with Claude, OpenCode or omp. OpenCode
and omp use an explicit `provider/model`, for example `openai/gpt-6.1-sol`.
Run dispatch/drive from inside a herdr pane (`HERDR_ENV=1`). Control sessions
start in the stable primary checkout, even when called from a linked worktree;
the brief reaches branch work through fr isolation.

`fr-herdr restart-idle` previews eligible panes; `--yes` acts and repeatable
`--exclude <pane>` protects named panes. Claude keeps its existing `--resume`
behavior. Managed OpenCode batch, conflict and close-out sessions start **fresh**
in the same pane under the same name/model, using durable fr state, not the old
session id or initial goal. Delivered cursors HOLD for operator review/Ready/merge;
current conflict handbacks take precedence. Close-out uses pickup/merge gates.
Running units must be explicitly reconciled before redispatch.

The `herdr-core` runner (`fr_herdr.hc_runner`) does the same in herdr-core terminals
(`hc`). Choose it with `defaults.launch.runner: herdr-core` in `.fr/triage.yaml` or
`batch dispatch --to herdr-core`; it needs `hc` on `PATH` and `HC_TERMINAL_ID`. Dispatch
and drive take the runner from the batch's `launch.runner` or `--to`, never from the
environment. One rule picks the HOST from the environment, for `fr-herdr restart-idle` and
for `batch adopt --list` without `--to` (and the classic runner's refusal in an hc terminal):
`HERDR_ENV=1` is herdr, else `HC_TERMINAL_ID` is hc.
Each batch is one login shell named with its agent name and labelled `fr_item=<item id>`
(identity: found by name, confirmed by the label), `where=<space> / <tab>` (placement
only), and, once shown, `herdr.space=<space id>` and `fr_tab=<name>` (see the Herdr tabs
paragraph below). The harness starts in that shell on a session id fr chooses. The brief is
written to a
0600 file in fr's cache; the launch line fr sends to the fresh shell with one `hc send` reads
it (`p=$(<file) && <harness> ... "$p"`), so the brief never reaches the shell's history, and
the file is removed once the harness took it. The descriptor, which keeps the brief, is 0600
too. The brief is still one argument of the harness's argv, so `ps` and `hc get`
(`foreground.argv`) show it to anyone who can run them: a brief holds no secret. A brief of
131072 bytes or more (Linux's single-argument limit, its NUL counted) is refused before any
terminal opens. fr never `hc send`s a brief to a running harness. hc reports no draft in an input box and every exit
key discards one, so no restart or replacement exits an hc session without the operator's
`--discard-drafts` (`restart-idle`; alias `--omp-discard-drafts`) or `--discard-drafts`
(`batch replace`; alias `--discard-omp-draft`). The driver restarts no hc session and
reports the count once. `restart-idle --host herdr|hc` picks the host explicitly. A restart
or replacement keeps the terminal: exit keys, then the new launch typed with `hc keys` as
``eval `printf '\NNN...'` ``. `replace --recover` opens a new labelled terminal for a
positively absent source (Claude, OpenCode or omp; HOLD brief, intent saved first;
`where` takes the old terminal's space while hc still has it, else the caller's), and
`--recover --to herdr-core` moves a classic herdr batch whose server is gone, proved from its
classic descriptor's socket or `server_not_running` (with no descriptor, `--source-gone`; a
descriptor fr cannot read refuses by name). A restart refused before any key leaves the
session active; one stopped after a key leaves its checkpoint, which `fr-herdr repair
<address> --yes` clears once the harness fr recorded is back in front.
`observe_sessions` reads one `hc get` per item for the driver's session watch: the status, a
block's kind (`question`, `permission`), `status_ms`, the address, `where` and `hc attach
<address>`; never `status.msg`, the question's text. `alert_orchestrator(scope_id, text)`
(`hc_alert`) gives a notice to the terminal labelled `fr_orchestrator=<scope id>`, else the
driver's own when a coding agent runs in front there, else its parent; never to a terminal
with an `fr_item` label. It types only when omp, Claude or OpenCode is in front, idle, done or
working, and `hc_session.input_empty` sees the box empty in `hc read`'s text (omp's line
between the last two rules, Claude's `❯` alone, OpenCode's `┃` rows); a draft, an omp
prediction, a Claude suggestion, a form or an unknown harness types nothing. It sends with
`--if idle|working` (a done terminal is read again), never `keys` or `--force`. hc's refusals
are undelivered, a timeout or another answer unsure.
Code: `hc_session`, `hc_restart`, `hc_replacement`, `hc_alert`; grounding: `tests/fixtures/hc/`.

Workers in Herdr tabs (measured on hc 0.1.23 and herdr-app 0.1.21): the Herdr window shows an
hc terminal labelled `herdr.space=<space id>`. Dispatch labels the new terminal with the space
that shows the driver: the space of the pane holding `HC_TERMINAL_ID`, else of its nearest
ancestor by hc `parent` in a pane; a pane counts only when `herdr-app ls` lists the terminal
once by address and hc name and lists the space its own label names. No space: no label, the
worker runs hidden. `HerdrCoreRunner.show_sessions` (`SessionPresenter`) confirms a worker
only once `herdr-app ls` lists it in a pane (10 seconds in total per call), names an unnamed
tab that holds only the worker (`<batch id> #<n>`, `fr_tab` label), never renames a tab a
person named or moved, and turns hc's `keep` off, which Herdr turns on, so a crashed worker
is `finished` as a hidden one is. `batch dispatch`, `adopt` and `replace` call it after their
event is saved (dispatch after its forge writes too), and say when the runner holds no live
session for the batch; the wave driver calls it after every `--yes` pass it holds the lease
for, and a pass that cannot fetch the state or take the lease shows nothing. A worker that
already has `herdr.space` but no pane keeps its label and is reported with `hc attach`. It
sends no input and changes no
focus: the only app commands are `ls` and `do tab.rename`, each within 5 seconds
(`fr_herdr._app`). With no `herdr-app`, no window or no answer, hc work goes on as before and
fr says why, with `hc attach <address>`; a blocked worker's board note is its kind (an error's
with hc's message), then that it is hidden or that fr cannot tell. `observe_sessions`, the
watch's 15-second read, never asks the window.
Code: `_app`, `hc_visible`; grounding: `tests/fixtures/herdr-app/`.

omp (`fr_herdr.omp`) needs herdr's own omp integration (`herdr integration install omp`):
every omp dispatch, restart, replacement and recovery reads `herdr integration status`
first and refuses unless omp's line reads `current`. Dispatch starts
`omp --session-id <uuid> --model <m>` on a uuid fr chose and records it in the descriptor;
restart, replacement (omp to omp, new model) and `--recover` (new pane) reopen it with
`omp --restore <uuid> --model <m>` after `C-c C-c` and submit no brief. A pane with no
recorded uuid is refused by name before any herdr call about it. Grounding:
`tests/fixtures/herdr/omp/`.

Descriptors live in `~/.cache/fr/herdr` (`FR_HERDR_CACHE_DIR` overrides), keyed by
the inherited server socket and pane. Missing, corrupt or non-active descriptors,
busy/self/excluded panes, panes with running subagents, drafts, overlays, unknown processes/models and unsupported
input layouts are skipped without input. Observation supports the captured OpenCode
1.18.35 and 2.1.4 default-theme full TUI captures, not arbitrary versions/themes/mini mode.

Before the first brief, OpenCode readiness waits within the existing 30-second
budget for unknown startup layout or the narrowly captured empty V2 metadata frame
(grey border, no agent/model row, default new-session title and known footer).
Each native observation receives only the remaining budget. Readiness arriving at
or after the deadline is rejected, and expiry prevents further observations.
That frame is **never accepted as ready**. Every observation rechecks the live
identity, selected session/model, `--auto`, cwd and status; a changed foreground PID
refuses. Only the unchanged strict input parser can admit submission. Drafts,
visible overlays and complete-but-grey prompts still refuse; timeout sends no
brief. Launch keeps `--no-focus`; no input or focus action settles the UI.
This handles a known premature startup refusal, not proof of a historical failure's
cause or a completed client-live walk.

An OS-backed nonblocking pane lock excludes concurrent mutations.
Before input, an independent process verifies that the filesystem actually
enforces the lock. Unsupported shared filesystems refuse; choose a reliable local cache.
OpenCode uses plain `exit` (Claude uses `/exit`), verifies a foreground shell and its cwd, confirms
the target model, then submits recovery with observed uptake. Failures never close
the tab or destroy transcripts/worktrees. Inspect the surviving source, target or
shell using the report's checkpoint and recovery instructions. A non-active
descriptor prevents automatic retry and blind resubmission. Scripted candidate
tests do not discharge the operator-owned live Ready walk (Refs #1089).

`fr triage batch replace <id> --harness opencode --model provider/model --reason
<why>` previews audited fresh replacement in either direction (omit harness for
model-only). `--yes` acts; an explicit model is required on harness change.
It preserves dispatch/branch/PR/reservation and pane/name. Scope then pane
ownership spans pending descriptor, batch attempt, runner checkpoints, batch
success/launch and descriptor activation. Ordinary edits stay frozen.

On partial failure inspect the surviving source/target/shell; `replace <id>
--repair --reason <inspection> --yes` reconciles both stores without exit, launch
or duplicate prompt. Target kind/model alone never proves uncertain submission.
Details and the disposable operator walk: `docs/herdr-control-sessions.md`.

For a **positively absent** control pane, `batch replace <id> --recover --harness
opencode --model provider/model --reason <why>` previews a fresh herdr-allocated
pane. Explicit `--yes` acts; same-model recovery is allowed. Select the exact
scope/state (`--repo` or `--org`, optional `--dir`) and primary `--checkout`.
Original dispatch/history and existing workspace/run/dirty work stay intact.
Global pane/tab/agent observations refuse surviving/reused/ambiguous ownership.
Server/item/source-keyed durable intent precedes allocation; uncertain allocation
is discovered by explicit `--repair`, never allocated again automatically.
Successful effective ownership includes actual new pane and fresh session id.

Recovered OpenCode starts with `--auto` in acknowledge/report-only **HOLD**.
HOLD precedes conflicts and all cursor continuation, survives managed restart,
and needs a separate operator instruction to release work. No gate is answered
and no running unit is claimed/abandoned automatically. Repair launches/sends
nothing and requires persisted uptake plus matching session identity to certify
success. The disposable actual-client walk is **post-merge Tester, walk-owed**;
automated fake-backed scenarios are not a live pass. See the control-session guide
for refusal, checkpoint and inspection details.
