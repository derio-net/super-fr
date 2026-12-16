---
fr_schema: 3
---
# herdr-core (hc) as a batch session runner

## Background

A triage batch is one `/fr-goal` or `/fr-debugging` session in a terminal multiplexer.
fr reaches it through the `herdr` runner (`packages/fr-herdr`, entry point
`fr.runners: herdr = fr_herdr.runner:HerdrRunner`, `packages/fr-herdr/pyproject.toml`).
Every call it makes goes through one subprocess seam, `fr_herdr._herdr._run_herdr`
(`packages/fr-herdr/src/fr_herdr/_herdr.py:52`).

The operator now runs **herdr-core** (CLI `hc`, version 0.1.23 measured here) as the session
host. Classic herdr's server is not running and `HERDR_ENV` is unset. `HerdrRunner.preflight`
therefore refuses (`runner.py:159-169`), and no batch can be dispatched, restarted, replaced
or recovered on this host. #2041's `herdr-omp-live` walk found this (#2049, part of #1934).

### What the bridge audit found

- **The driver already routes by runner name.** A batch's runner comes from
  `Launch.runner` (`fr/triage/model.py:535`), resolved from the batch or `.fr/triage.yaml`'s
  `defaults.launch` (`fr/triage/batch.py:700-730`). Each `DispatchEvent` records `runner`
  and `handle` (`model.py:996-1004`). The driver groups status reads and post-merge restarts
  by that name (`wave_driver_reads.py:570-590`, `wave_driver_execute.py:364-399`), and checks
  each optional protocol with `isinstance` (`triage_batch_cmd.py:2700-2715`).
- **Two places hard-code `"herdr"`.** `batch replace` refuses any runner but `herdr` and any
  change of runner (`triage_batch_cmd.py:1317`, `:1332-1333`, `:1360`). `adopt --list`
  defaults to `ADOPT_LIST_RUNNER = "herdr"` (`:1658`).
- **The session logic depends on herdr signals.**
  - `agent list`: `agent_status`, `interactive_ready`, `agent_session`, `name`.
  - `pane process-info`: foreground processes and `shell_pid`.
  - `pane read --source visible --ansi`.
  - `HERDR_PANE_ID` and `HERDR_SOCKET_PATH`.
  - `herdr integration status` for omp.

  These are read in `restart.py`, `replacement.py`, `recovery.py`, `opencode.py` and
  `omp.py`. The host-independent parts are the descriptor and lock (`managed.py`), brief
  reconstruction (`managed.reconstruct`), the harness launch arguments
  (`omp.start_args`/`restore_args`, `opencode.create_session`/`launch_args`) and the
  checkpoint skeleton of `replacement.Operation`.
- **Descriptors are keyed by herdr's socket.** `managed.server_identity()` is
  `HERDR_SOCKET_PATH` resolved, and the key is `sha256(server\0pane)` under
  `~/.cache/fr/herdr` (`managed.py:68-84`).
- **The bar.** `fr_dispatch.testing.check_run_unit_contract`, `check_close_contract` and
  `check_adopt_contract` (`packages/fr-dispatch/src/fr_dispatch/testing.py`).

### What hc offers (measured on this host, 2026-12-16)

- **Terminals.** A terminal has an address (`t27`), a name unique among live terminals
  (1-32 of `a-z 0-9 - _`), free `labels` and a `parent`. `hc run --bg --json --name N --cwd
  D --label k=v` with no program starts the machine's login shell and returns
  `{address, name, parent, state, where, ...}`.
- **Lifetime.** A child ends with its parent unless started with `--outlive-parent`.
  `--no-notify` keeps notes about it out of its parent's input.
- **Placement.** The `where="<space> / <tab>"` label places a terminal in the Herdr window.
  The app rewrites it when the terminal moves: a probe started with `where=fr-probe / probe`
  read `where=<another space> / <another tab>` seconds later. `where` is placement, never
  identity. Other labels round-trip exactly (`hc label`).
- **`hc get <t> --json`.** It gives `state` (`live`/`finished`), `status` (the program's own
  OSC 7501 record: `app`, `state` ∈ `idle|working|done|blocked|error`, `kind` ∈
  `permission|question|auth` when blocked, `msg`), `foreground` (the foreground process
  group leader: `pid`, `name`, `argv`, `cwd`), `pid` (the terminal's first process),
  `labels`, `records` (Claude's live subagents, each with a `state`) and `turn`.
- **Which programs report.** Claude Code (`claude-code`), OpenCode (`opencode`) and omp
  (`omp`) terminals on this host all report status. A plain shell reports none, and status
  clears when the root interactive shell returns to the foreground.
- **Talking to a terminal.** `hc send <t> <text>` pastes and presses Enter. It returns
  `{started, status, turn}`, and it holds while a person's draft is unfinished. Other calls:
  `hc keys <t> <keys...>`, `hc kill <t>`, `hc rm <t>`, `hc ls --json`.
- **Errors.** An error is `{error: {kind, message, hint}}` on stderr, with exit 3 for
  `not_found`, 9 for `blocked`, 10 for `status_mismatch` and 11 for `finished`.
- **Limits.**
  - `hc read` prints text only, with no ANSI option, so a faint placeholder cannot be told
    from typed text, and OpenCode's border colours cannot be read.
  - hc reports no harness session id.
  - hc has no focus command (nor has `herdr-app`).
  - The environment carries `HC_TERMINAL_ID`, `HC_TERMINAL_SOCKET` and `HC_SCOPE`.

## Requirements

| ID | Requirement |
|---|---|
| R1 | `fr-herdr` registers a second runner, `herdr-core` (`fr.runners: herdr-core`), that takes `unit="run"` items for `claude`, `opencode` and `omp`, passes `fr_dispatch.testing`'s run-unit, close and adopt contracts, and is built by `from_env()`. The `herdr` runner's dispatch, status, close, adopt, restart, replacement and recovery behave and read herdr exactly as before. The only classic changes are R2's refusal text, R11's absence proof, R13's host choice and R7's renamed acknowledgement, which keeps its old spelling as an alias. |
| R2 | One rule, `host_from_env()`, decides the host from the environment: `HERDR_ENV=1` is classic herdr, else a set `HC_TERMINAL_ID` is hc, else none. `herdr-core`'s `preflight` refuses, naming what is missing, unless `hc` is on `PATH` and `HC_TERMINAL_ID` is set. When the rule answers hc, the `herdr` runner's refusal names `herdr-core` as the runner to use. |
| R3 | Dispatch opens one hc terminal per item: a login shell named `agent_name(item id)`, in the item's stable primary checkout, started `--outlive-parent --no-notify`, labelled `fr_item=<item id>` and `where="<space> / <tab>"`. The space is the item's `group` when it has one, else the space of the caller's own `where` label. The tab is the item id's run segment. Dispatch then starts the harness in that shell on the batch's model with the brief as its first prompt, given on the launch command line (an `hc send` to a harness reaches it wrapped in `<hc from=…>`, so a brief sent that way no longer starts with its slash command): Claude takes it as its positional prompt and runs it as typed; OpenCode takes it as `--prompt`, which fills the input box, and fr then presses `enter` once OpenCode reads ready; omp takes it as its positional message, which omp hands to its model rather than running it as a command. Dispatch returns the terminal's address as the handle only once hc reports the turn started (status working, or a turn count above 0). A failure after the terminal exists kills and removes it before the error is raised. |
| R4 | fr chooses every session id under hc: a uuid passed to Claude and to omp as `--session-id`, and an OpenCode session created through its API as today. It records the id in a managed descriptor for all three harnesses. hc reports no session id, so fr confirms a session's identity from what it can observe: the foreground argv fr launched, which carries the id, and the harness's own session file for that id. An hc descriptor's key is `sha256("hc:<core id>\0<address>")`, the core id being `hc server status`'s `core.id` (the same for every terminal of a core, where `HC_SCOPE` differs per terminal), which never equals a classic key `sha256("<socket path>\0<pane>")`, because a classic server is an absolute path. Classic keys are computed exactly as today. The runner passes the host explicitly and never infers it from `HC_*` variables. |
| R5 | The item's terminal is found by its name and confirmed by its `fr_item` label. An adopted terminal with another name is found by a scan for that label. A terminal whose label is not the item's is never the item's. |
| R6 | `herdr-core` implements `SessionInspector`, `SessionNotes`, `SessionActivity`, `SessionMessenger`, `SessionCloser`, `SessionAdopter`, `SessionRestarter` and `SessionReplacer`, and not `SessionFocuser` (`batch focus` refuses by name). Status maps hc's answers to `SessionStatus`: no terminal, `not_found` or `finished` is `absent`; status `idle`, `working`, `done` and `blocked` map to themselves; `error` is `blocked`; a live terminal with no status, or with a status value fr does not know, is `unknown`. A notes entry says what a blocked session needs (`status.kind`, `status.msg`). A session counts as idle with background work while a `records` entry is working. A message is sent only to an idle or done session. Close refuses a working or blocked session and otherwise kills and removes the terminal. Adopt sets the `fr_item` label and returns the address. |
| R7 | No restart or replacement exits an hc session unless the operator acknowledges that a draft in its input box would be discarded: hc cannot show whether the box holds one. The driver's automatic post-merge restart skips every hc session, and its `RestartSummary` counts them in a new `drafts_unknown` field, which the driver reports once in a line naming the reason. `fr-herdr restart-idle --discard-drafts` and `fr triage batch replace --discard-drafts` give the acknowledgement. `--discard-omp-draft` (replace) and `--omp-discard-drafts` (restart-idle) remain aliases, and `ReplacementRequest.discard_omp_draft` becomes `discard_draft`. Without it the refusal names the flag. |
| R8 | A restart under hc keeps the terminal and its address. It needs: a descriptor with a recorded session id; status idle or done; no working `records`; the harness as the foreground process with the argv fr launched; and a process older than the fresh-session grace. It exits the harness to the terminal's shell with its exit keys, which discard any draft (so R7's acknowledgement is what permits them): `ctrl+c ctrl+c` in one `hc keys` call for Claude and omp; for OpenCode one `ctrl+c`, and a second only if OpenCode is still the foreground after it (one `ctrl+c` clears a draft, and on an empty box exits). No key is pressed only to clear the box, because every clear key exits a harness whose box is empty. It and reopens the recorded session on the same model: Claude with `--resume <id>`, omp with `--restore <id>`, and OpenCode fresh with the reconstructed brief, as under herdr. OpenCode's brief is written to a file in fr's cache and read into `--prompt` by the typed command without word splitting (`p=$(<file); … --prompt "$p"`, inside the evaluated line). Claude and omp get no brief. Before the exit keys fr reads the foreground again, and stops with a repair checkpoint if the harness is not the foreground with the argv fr launched. While the shell is the foreground, fr types only the launch command, and it types it with `hc keys`, never `hc send`: hc wraps a send into a terminal that has run a harness as `<hc from=…>…</hc>`, which the shell cannot parse. `hc keys` types only letters, digits, space and `' , - . / ; = [ \ ] \`` (measured hc-d10; it refuses `$ ( ) < > " _ & * : ~`), so fr types the line as `eval \`printf '\NNN…'\``, the octal bytes of the whole command; the evaluated command quotes each argument as a bare word or a `$'…'` word. The shell must be `bash` or `zsh` (the foreground name), else fr stops with a repair checkpoint. Each step is checkpointed in the descriptor. |
| R9 | `fr triage batch replace` replaces an hc session in its own terminal on a new model or harness, with the same checkpoints, ownership, pending detection and `--repair` as under herdr. omp is replaced only by omp. The runner in place stays the batch's current runner, the one its latest dispatch event names. The new harness is launched in the terminal's shell as R8 types a launch command. |
| R10 | `fr triage batch replace --recover` recovers a herdr-core batch whose session is positively absent into a new hc terminal (R3's labels, the recovery HOLD brief, the durable intent saved before the terminal is opened), for Claude, OpenCode and omp. It reopens the recorded session id where fr recorded one, and otherwise starts fresh from the reconstructed brief (omp, which can only be restored, is refused without one). Positively absent under hc means all three hold: `hc get` answers the handle `not_found` or `finished`; no live terminal carries the item's `fr_item` label; and no live terminal has the item's name. A `finished` source terminal is removed (`hc rm`) before the new one is opened. Classic `--recover` stays limited to OpenCode and omp. |
| R11 | `--recover --to herdr-core` may move a batch whose current runner is `herdr` onto herdr-core, and only through `--recover`. The source's server is the `server` of the classic descriptor fr holds for the batch's item and pane, found by a scan of the classic cache. The source is positively absent when that socket path no longer exists or herdr asked with it answers `server_not_running`. With no classic descriptor, the default herdr server must answer `server_not_running` and the operator must pass `--source-gone`, which acknowledges that fr cannot name the batch's server. The classic intent store, `HERDR_WORKSPACE_ID` and herdr's omp integration check play no part. The hc intent store, keyed by hc identity, item and source handle, holds the recovery. The session id comes from the classic descriptor. Success appends a `ReplacementEvent` (old runner `herdr`, new `herdr-core`) and then a `DispatchEvent` (runner `herdr-core`, the new address, the same branch and reserved version), as adoption does. Every reader of `last_dispatch` then reads the new runner and handle. In-place replacement never changes runner. |
| R12 | `fr triage batch adopt --list` with no `--to` reads `herdr-core` when `host_from_env()` answers hc, and `herdr` otherwise. A driver's own `adopt_runner` still wins. |
| R13 | `fr-herdr restart-idle` acts on the host `host_from_env()` answers, or on the one `--host herdr\|hc` names, and refuses when the answer is none. |
| R14 | `packages/fr-herdr/README.md` and `docs/herdr-control-sessions.md` describe the `herdr-core` runner: how to choose it, the terminal labels, the draft rule and cross-host recovery. |

## Approaches

**How fr reaches hc.** These were the options:

1. A second runner in the fr-herdr package.
2. A new package that imports fr_herdr's harness code.
3. A backend switch inside the `herdr` runner, chosen from the environment.

The operator chose 1. The driver already routes by the runner name each dispatch event
records, so a second name needs no driver change. Each stored handle then says which host
minted it, which option 3 would lose. Option 2 makes one runner package depend on another
for no gain.

**Draft safety.** These were the options:

1. Prove an empty input box from hc's own reports, else skip.
2. Always require the acknowledgement flag.
3. Trust idle status.

The operator chose 2. hc's draft hold is about a person's recent keys, not about what the
box holds, so it proves nothing about an old draft.

**Harness depth.** The operator chose the full lifecycle for all three harnesses, over
OpenCode dispatch-only or Claude-only.

**Cross-host recovery.** The operator chose to allow `--recover --to herdr-core` for
stranded herdr batches, and only through `--recover`.

**Placement.** The operator chose the batch's group as the space and the batch's run segment
as the tab, over one shared fr space or no label.

**Verification.** The operator chose `candidate` scenarios with a stub `hc`, plus one
`client-live` row walked before merge.

**Shell-hosted terminals** (author's call). The harness runs inside the terminal's login
shell, as herdr's `agent start` runs it inside a pane's shell. hc's own model is a terminal
whose program is the harness. Hosting it in a shell keeps the address across restart and
replacement, so a recorded handle stays valid. It also lets fr tell "back at the shell"
from "gone" by comparing `foreground.pid` with the terminal's `pid`. The cost: fr types
commands into a shell. So fr shell-quotes every argument it types (`shlex.quote`). It types
only the launch command, and only while the shell is the foreground (R8). The brief always
goes to the harness, never to the shell.

**Changing runner after a recovery** (author's call, spec review s2). Appending a
`DispatchEvent` was chosen over teaching the 30 `last_dispatch` readers a second
"effective runner" helper. `fr triage batch adopt` already records a change of session that
way (`batch_adopt.py:459`), so the readers need no change and the history stays
append-only.

## Design

### A. Layout (R1, R2, R4)

`fr_herdr` keeps its classic modules and gains a host-neutral layer and an hc layer:

- `_hc.py` is the one hc subprocess seam, `_run_hc(args, *, timeout)`. It runs
  `hc <args> --json`, parses the JSON, and raises `HcError(message, kind=…)` from hc's
  error envelope. Tests replace it as they replace `_run_herdr`.
- `host.py` holds `host_from_env()` (R2), the one rule every caller uses.
- `hc_runner.py` holds `HerdrCoreRunner` (`name = "herdr-core"`, `units = {"run"}`, the same
  capabilities as `HerdrRunner`).
- `hc_session.py` covers observe, exit to the shell, launch, submit and wait. It is the hc
  counterparts of `replacement.observe`, `exit_to_shell`, `launch_target` and `submit`,
  over `hc get`/`send`/`keys`.
- `hc_restart.py` is `restart_idle` for hc (R7, R8).
- `hc_replacement.py` holds the `SessionReplacer` operations for hc (R9-R11). They subclass
  or compose `replacement.Operation`'s checkpoint skeleton, so the order of descriptor
  writes is the classic one.

**Shared code.** The modules share `managed.py` (descriptor, lock, reconstruct, handback),
the harness launch arguments and the pure Claude decisions in `restart.py` (`kept_args`,
`transcript_path`, the age grace). A shared function that today reads a herdr env var takes
the value as a parameter instead, with the classic caller passing what it passes now.

**Descriptor identity (R4).** `managed.Descriptor` gains `host: Literal["herdr", "hc"]`,
defaulting to `herdr`, so files written today read unchanged. `server_identity(host)` takes
the host from its caller:

- `herdr` keeps `HERDR_SOCKET_PATH` resolved.
- `hc` is `hc:` plus `core.id` from `hc server status` (measured hc-d6: `HC_SCOPE` differs per terminal of one core).

The key stays `sha256(server\0handle)` for both hosts, so a classic key is computed exactly
as today and the `hc:` prefix keeps the two sets disjoint. The recovery intent key
(`sha256(server\0item\0pane)`) gets the same treatment. Under hc a descriptor exists for
Claude too and records its `--session-id`.

**Session identity (R4).** hc reports no session id, so fr confirms identity from what it
can observe:

- **Claude:** the foreground argv carries `--session-id <id>` or `--resume <id>`, and the
  transcript exists at `restart.transcript_path(cwd, id)`.
- **omp:** the argv carries `--session-id <id>` or `--restore <id>`, and omp's session file
  for that id exists where phase 1 measures it.
- **OpenCode:** the argv carries `--session <id>`.

These checks replace `omp.session_of` and `omp.require_integration`, which read herdr's
`agent_session` and `integration status`. Under hc, omp reports its own status, as measured
on this host. Phase 1 confirms that Claude's `--resume <id>` keeps the same id.

### B. Dispatch (R3, R5)

`hc run --bg --json --name <agent_name(item)> --cwd <checkout> --outlive-parent
--no-notify --label fr_item=<item id> --label where=<space> / <tab>` starts a login shell.
Then:

1. Under `pane_lock`, fr saves the descriptor (`prepared`, with the session id).
2. `hc send <t> <quoted launch command with the brief>` starts the harness. A send types plain text only
   into a shell that has never run a harness (hc-d3), which a newly opened terminal is; R8
   and R9 type into a used shell with `hc keys` instead:
   - `claude <model args> --session-id <uuid> <brief>`
   - `opencode --session <id> --auto --prompt <brief>`
   - `omp --session-id <uuid> --model <m> <brief>`
3. For OpenCode only, fr waits, within the dispatch budget, for `status.state` idle with
   OpenCode as the foreground process and its input box holding the prefilled brief (the
   plain-text check of hc-d4, read for text rather than for an empty box). Claude and omp
   start their first turn by themselves.
4. fr checkpoints `submission-started` before step 2's send (the brief is in it).
5. The brief rides the launch command (R3; measured 2026-12-16 on probe terminals: Claude
   runs `claude … '/cost'` as the command; `opencode --prompt '/help'` fills the box and
   `enter` runs it as the command; `omp '/session'` reached omp's model as a prompt). For
   OpenCode fr presses `enter` after step 3. The turn has started once hc reports status
   working or a turn count above 0, within the dispatch budget. A stall is never retried
   blindly: fr reads the terminal, puts its tail in the refusal, and refuses. Later
   messages (R6) are `hc send`s, which the harness sees wrapped as `<hc from="…">…</hc>`
   (hc-d3).
6. fr checkpoints `active` and returns the address.

Any failure after step 1 kills and removes the terminal. `existing_dispatches`, status,
close and message find the terminal by R5's rule: `hc get <name>`, confirmed by its label,
else one `hc ls --json` plus an `hc get` of each live terminal, looking for the label.

### C. Restart, replacement and recovery (R7-R11)

**Restart under hc.** `restart_idle(exclude=…)` (the driver's call) restarts nothing under
hc. It returns every eligible hc session in `RestartSummary.drafts_unknown`. The new field
is an `int` defaulting to 0, like `age_unreadable`. `fresh_sessions` gains a
`drafts_unknown_line`, and `wave_driver_execute._restart_sessions` reports it once per
runner. The acknowledged paths are the CLI's `--discard-drafts` and `batch replace
--discard-drafts`.

With the acknowledgement, R8's eligibility is checked twice: once outside `pane_lock` and
once inside it, as classic does. Then:

1. fr reads the foreground again. The harness must still be the foreground with the argv
   fr launched, else fr writes a repair checkpoint and stops.
2. fr presses the harness's exit keys (R8; measured hc-d5) and waits until
   `foreground.pid` equals the terminal's `pid`, with the cwd checked. For OpenCode a second
   `ctrl+c` is pressed only while OpenCode is still the foreground after the first.
3. fr types the relaunch command with `hc keys` (hc-d3, hc-d10) as R8's `eval \`printf …\``
   line, then `enter`.
4. fr waits until the status reads ready and R4's identity check passes.

Each step writes the descriptor checkpoint that the classic code writes for it.

**Replacement (R9).** `triage_batch_cmd.py`'s replace path changes in four places:

- Its `"herdr"` checks (`:1317`, `:1332-1333`, `:1360`) become membership of
  `{"herdr", "herdr-core"}`, and the pending launches take `original.runner`.
- In-place replacement requires `new.runner == old.runner == original.runner`, where
  `original` is `last_dispatch(batch)`.
- `--discard-drafts` (alias `--discard-omp-draft`) fills `ReplacementRequest.discard_draft`.
  `fr_dispatch.protocols` renames the field. Classic omp keeps its meaning, and every hc
  harness requires it.
- The guard at `:1523` (`--recover` requires `--harness opencode|omp`) allows `claude` when
  the target runner is `herdr-core`. `recovery.Operation`'s own guard (`recovery.py:136-142`)
  is unchanged, so classic Claude recovery stays refused.

**Recovery (R10, R11).** `--recover` gains `--to <runner>`, defaulting to the batch's
current runner, and `--source-gone`. With `--to herdr-core` and a current runner of
`herdr`, `hc_replacement.CrossHostRecovery`:

1. finds the classic descriptor by scanning `managed.cache_dir()` for one whose `item` and
   `pane` match;
2. proves the source absent with that descriptor's `server` (R11);
3. takes the session id from it;
4. saves the hc intent, then opens and launches as R10 does.

Classic replacement code is not called, and the classic intent store is not written. On
success, the verb appends the `ReplacementEvent` and then the `DispatchEvent` in one write.
A Claude batch dispatched under classic herdr has no recorded session id unless an earlier
replacement wrote a Claude descriptor. Without one, it starts fresh from `managed.reconstruct`
with the HOLD brief.

### D. Measurements owed by phase 1

Phase 1 records each answer as a plan-journal discovery and captures fixtures under
`tests/fixtures/hc/`:

1. That a harness started from the terminal's shell reports status to hc (the shell-hosted
   claim of Approaches), for each of the three harnesses. If one does not, the run stops
   and the operator gets a spec defect.
2. `hc get` JSON for a shell-hosted Claude, OpenCode and omp: at the shell, ready, working,
   blocked, and with a working subagent record.
3. The `hc send` reply when a turn starts and when it does not.
4. `hc read` text of OpenCode's ready and draft screens, for the plain-text readiness check
   that replaces the ANSI fingerprint.
5. The clear keys each harness takes, and whether they can end the harness on an empty box.
6. A stable hc server identity.
7. Claude's `--resume <id>` keeping the id.
8. omp's session file location for an id.

Experiments use only terminals the run starts, and the run kills and removes them.

### Non-goals

- No change to hc itself (an ANSI read, a session-id report or a focus command would each be
  an upstream request).
- No change to the omp extension defects #2041 found.
- No automatic choice of runner: `defaults.launch.runner` stays the operator's setting.

## Design shape

```
packages/fr-dispatch/src/fr_dispatch/
  protocols.py                   ~    RestartSummary.drafts_unknown;                  (R7)
                                      ReplacementRequest.discard_omp_draft -> discard_draft
packages/fr-herdr/
  pyproject.toml                 + fr.runners: herdr-core = fr_herdr.hc_runner:HerdrCoreRunner
  README.md                      ~    the herdr-core runner                           (R14)
  src/fr_herdr/
    _hc.py                       NEW  the one hc seam: _run_hc, HcError(kind)        (R1)
    host.py                      NEW  host_from_env(): herdr | hc | none             (R2, R12, R13)
    hc_runner.py                 NEW  HerdrCoreRunner: dispatch, status, notes,       (R1-R6)
                                      activity, message, close, adopt, restart, replace
    hc_session.py                NEW  observe / to-shell / launch / submit over hc;   (R3, R4, R8)
                                      identity from argv + session file
    hc_restart.py                NEW  restart_idle under hc, draft-ack gate           (R7, R8)
    hc_replacement.py            NEW  replace, recover, CrossHostRecovery            (R9-R11)
    managed.py                   ~    Descriptor.host; server_identity(host)          (R4)
    runner.py                    ~    preflight names herdr-core when host is hc      (R2)
    recovery.py                  ~    absence by a named socket / server_not_running  (R11)
    cli.py                       ~    --host, --discard-drafts (alias --omp-…)       (R13, R7)
    restart.py / opencode.py / omp.py / replacement.py
                                 ~    herdr env reads become parameters; behaviour same
packages/fr/src/fr/
  commands/triage_batch_cmd.py   ~    replace/recover: herdr-core, --to, --source-gone, (R7, R9-R12)
                                      --discard-drafts; claude recover for herdr-core;
                                      cross-host success appends Replacement + Dispatch;
                                      adopt --list default by host
  triage/fresh_sessions.py       ~    drafts_unknown_line                              (R7)
  triage/wave_driver_execute.py  ~    reports drafts_unknown once per runner           (R7)
tests/
  fixtures/hc/                   NEW  captured hc JSON and screens (phase 1)
  unit/test_hc_*.py              NEW  over a faked _run_hc
  unit/test_fr_herdr_cli.py      ~    the refusal R13 replaces
  scenarios/herdr-core-*.sh      NEW  stub hc on PATH replaying captures (candidate)
docs/herdr-control-sessions.md   ~    the herdr-core runner                           (R14)
```

```
dispatch(item)                                   restart (ack only)
  hc run --bg (login shell, labels)                re-read: harness still foreground?
  descriptor: prepared + session id                hc keys <t> <exit keys> (drop draft)
  hc send "<harness> <session/model args>"           (first: not foreground -> repair, stop)
  wait status ready (harness foreground)           wait foreground.pid == shell pid
  descriptor: submission-started                   hc keys eval `printf '<octal line>'` (relaunch)
  hc send <brief> -> started: true                 wait ready; argv + session file match
  descriptor: active -> return tNN                 descriptor: active

recover --to herdr-core (batch on herdr)
  classic descriptor by item+pane -> server, session id
  socket gone | server_not_running  (none found: default server down + --source-gone)
  hc intent saved -> hc run (labels) -> launch (restore | fresh + HOLD brief)
  judgements: + ReplacementEvent(herdr -> herdr-core) + DispatchEvent(herdr-core, tNN)
```

## Verification

strategy: candidate
gate: herdr-core-live=tester
- herdr-core-live: client-live — only a real hc shows a batch dispatched, its status read, restarted, replaced on a new model and recovered after its terminal is lost, for each harness
- herdr-classic-intact: none — the unchanged `fr_herdr` unit tests and the existing `herdr-*` scenarios, run in CI, verify that classic herdr behaves as before
- herdr-core-docs: none — `fr docs check` (CI `docs-check`) and the `docs-accuracy` lens verify the pages

The candidate scenarios put a stub `hc` on `PATH` that replays phase 1's captures with a state
file, as the herdr scenarios do. They drive dispatch, status, close, restart with and without
the acknowledgement, replacement, recovery and cross-host recovery through `fr triage batch`
and `fr-herdr` against the installed candidate.

## Test Plan

1. Unit: `HerdrCoreRunner` passes `check_run_unit_contract`, `check_close_contract` and
   `check_adopt_contract` over a faked `_run_hc`; `from_env` builds it; preflight refuses
   without `hc` or `HC_TERMINAL_ID`; `host_from_env()` answers herdr, hc and none in each
   environment, with both set answering herdr; the `herdr` runner's refusal names
   `herdr-core` when the host is hc.
2. Unit: dispatch argv: the `hc run` flags and labels; the where label from a group and from
   the caller's space; the launch command per harness, shell-quoted, with fr's session id
   (a model string holding spaces or quotes stays one argument); the brief sent only after a
   ready status; the handle returned only on `started: true`; and the terminal killed and
   removed on each failure.
3. Unit: status mapping for every hc state and status, including `error`, `finished`,
   `not_found`, a live terminal with no status and an unknown status value; notes from
   `kind`/`msg`; background work from `records`; lookup by name and label, never a terminal
   labelled for another item.
4. Unit: `restart_idle` under hc restarts nothing and counts every eligible session in
   `drafts_unknown`; the driver prints its line once. With the acknowledgement, restart
   handles each harness, keeps the address, checkpoints each step, and refuses on a
   foreground mismatch, a missing session id, a fresh process or a working record. OpenCode
   gets a second `ctrl+c` only while still the foreground; the relaunch is typed with
   `hc keys` in the typable form (an OpenCode `ses_…` id and a model with `"` round-trip),
   never `hc send`; a shell other than bash or zsh leaves a repair checkpoint.
5. Unit: replacement under hc, with its pending and `--repair` paths; omp only to omp; an hc
   replacement without `--discard-drafts` refused for each harness; `--discard-omp-draft`
   accepted as the alias; an in-place change of runner refused.
6. Unit: hc recovery for each harness. R10's absence predicate is refused by a live terminal
   holding the item's name or label. A `finished` source is removed. omp without a session
   id is refused. Classic `--recover --harness claude` is still refused.
7. Unit: cross-host recovery from herdr finds the classic descriptor, proves absence by its
   socket and by `server_not_running`, and refuses with no descriptor unless `--source-gone`
   is given. After success, the batch's `last_dispatch` names `herdr-core` and the new
   address, so the board, status, close and idle reads ask herdr-core; a later in-place
   replace uses herdr-core.
8. Unit: descriptor keys: a classic key is unchanged; an hc key never equals a classic one;
   a descriptor written before `host` existed reads as `herdr`; an hc process with
   `HC_TERMINAL_ID` set still keys classic descriptors as herdr when its runner says herdr.
9. Unit: `adopt --list` defaults to herdr-core on an hc host and herdr otherwise, and a
   driver's `adopt_runner` wins; `fr-herdr restart-idle` picks its host from the environment
   or `--host`, refuses with neither, and accepts `--omp-discard-drafts` as the alias.
10. Unit: every existing `fr_herdr` test passes unchanged in what it asserts, except the
    assertions on the texts R2 and R13 change, which are updated to the new texts.
11. Scenario (candidate): `tests/scenarios/herdr-core-*.sh` through the installed candidate.
12. client-live: `herdr-core-live`, the operator's walk on a real hc before merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-herdr-core-runner--herdr-core-runner | `derio-net/super-fr` | `2026-12-herdr-core-runner--herdr-core-runner` | — |
