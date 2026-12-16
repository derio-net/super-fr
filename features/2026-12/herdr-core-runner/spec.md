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
| R1 | `fr-herdr` registers a second runner, `herdr-core` (`fr.runners: herdr-core`), that takes `unit="run"` items for `claude`, `opencode` and `omp`, passes `fr_dispatch.testing`'s run-unit, close and adopt contracts, and is built by `from_env()`. The `herdr` runner's behaviour, its JSON reads and its tests are unchanged. |
| R2 | `herdr-core`'s `preflight` refuses, naming what is missing, unless `hc` is on `PATH` and `HC_TERMINAL_ID` is set. When `HC_TERMINAL_ID` is set and `HERDR_ENV` is not, the `herdr` runner's refusal names `herdr-core` as the runner to use. |
| R3 | Dispatch opens one hc terminal per item: a login shell, named `agent_name(item id)`, in the item's stable primary checkout, started `--outlive-parent --no-notify` with the labels `fr_item=<item id>` and `where="<space> / <tab>"`. The space is the item's `group` when it has one, else the space of the caller's own `where` label. The tab is the item id's run segment. It then starts the harness in that shell on the batch's model, waits for the harness's own status report to read ready, submits the brief, and returns the terminal's address as the handle only once hc reports the turn started. A failure after the terminal exists kills and removes it before the error is raised. |
| R4 | fr chooses every session id: a uuid passed to Claude as `--session-id`, to omp as `--session-id`, and an OpenCode session created through its API as today. The id is recorded in a managed descriptor for all three harnesses. Descriptors are keyed by host kind, the host's server identity and the handle, so a herdr pane id and an hc address never share a key. |
| R5 | The item's terminal is found by its name and confirmed by its `fr_item` label. An adopted terminal with another name is found by a scan for that label. A terminal whose label is not the item's is never the item's. |
| R6 | `herdr-core` implements `SessionInspector`, `SessionNotes`, `SessionActivity`, `SessionMessenger`, `SessionCloser`, `SessionAdopter`, `SessionRestarter` and `SessionReplacer`, and not `SessionFocuser`. Status maps hc's `state` and `status.state` to the six `SessionStatus` values: a missing terminal or `finished` is `absent`, and `error` is `blocked`. A notes entry says what a blocked session needs (`status.kind`, `status.msg`). A session counts as idle with background work while a `records` entry is working. A message is sent only to an idle or done session. Close refuses a working or blocked session and otherwise kills and removes the terminal. Adopt sets the `fr_item` label and returns the address. |
| R7 | Under hc no restart or replacement exits a session without an explicit acknowledgement that a draft in its input box would be discarded, because hc cannot show whether the box holds one. The driver's automatic post-merge restart skips every hc session and reports it as skipped for that reason. `fr-herdr restart-idle` and `fr triage batch replace` act on an hc session only with a discard-drafts flag. With the flag, fr clears the input box with the harness's own clear keys before it types the exit command. |
| R8 | A restart under hc keeps the terminal and its address. It needs a descriptor with a recorded session id, a status of idle or done, no working `records`, the harness as the foreground process with the argv fr launched, and a process older than the fresh-session grace. It exits the harness to the terminal's shell and reopens the recorded session on the same model: Claude with `--resume <id>`, omp with `--restore <id>`, and OpenCode fresh with the reconstructed brief, as under herdr. A Claude or omp restart submits no brief. Each step is checkpointed in the descriptor. |
| R9 | `fr triage batch replace` replaces an hc session in its own terminal on a new model or harness, with the same checkpoints, ownership, pending detection and `--repair` as under herdr. omp is replaced only by omp. |
| R10 | `fr triage batch replace --recover` recovers a batch whose session is positively absent into a new hc terminal (R3's labels, the recovery HOLD brief, the durable intent saved before the terminal is opened) for all three harnesses. It reopens the recorded session id where fr recorded one, and otherwise starts fresh from the reconstructed brief. Positively absent under hc means `hc get` reports the handle `not_found` or `finished`, and no live terminal carries the item's `fr_item` label. |
| R11 | `--recover --to herdr-core` may move a batch dispatched under the `herdr` runner onto herdr-core, and only through `--recover`. Its source counts as positively absent when classic herdr answers `server_not_running`, or when herdr's global rosters prove the pane absent as today. The replacement event records both runners, and later reads of the batch use the new runner and handle. An in-place replacement never changes runner. |
| R12 | `fr triage batch adopt --list` with no `--to` reads `herdr-core` when `HC_TERMINAL_ID` is set and `HERDR_ENV` is not, and `herdr` otherwise. |
| R13 | `fr-herdr restart-idle` acts on the host its environment names (classic herdr under `HERDR_ENV=1`, hc under `HC_TERMINAL_ID`), or on the one `--host herdr\|hc` names, and refuses when neither is present. `--discard-drafts` is R7's acknowledgement under hc and replaces `--omp-discard-drafts`, which stays an alias. |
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
from "gone" by comparing `foreground.pid` with the terminal's `pid`. The cost: fr types the
launch command into a shell, so the command is shell-quoted by fr.

## Design

### A. Layout (R1, R4)

`fr_herdr` keeps its classic modules and gains a host-neutral layer and an hc layer:

- `_hc.py` is the one hc subprocess seam, `_run_hc(args, *, timeout)`. It runs
  `hc <args> --json`, parses the JSON, and raises `HcError(message, kind=…)` from hc's
  error envelope. Tests replace it as they replace `_run_herdr`.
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

**Descriptor identity.** `managed.Descriptor` gains `host: Literal["herdr", "hc"]`,
defaulting to `herdr`, so existing files read unchanged. `server_identity()` becomes
host-aware: classic keeps `HERDR_SOCKET_PATH`, and hc uses `hc:` plus the core's scope
(`HC_SCOPE`, or what phase 1 measures as stable). The key hashes host, server and handle,
and a classic key is computed exactly as today. Claude joins the managed harnesses under
hc only: its descriptor records the `--session-id` fr chose.

### B. Dispatch (R3, R5)

`hc run --bg --json --name <agent_name(item)> --cwd <checkout> --outlive-parent
--no-notify --label fr_item=<item id> --label where=<space> / <tab>` starts a login shell.
Then:

1. Under `pane_lock`, fr saves the descriptor (`prepared`, with the session id).
2. `hc send <t> <quoted launch command>` starts the harness:
   - `claude <model args> --session-id <uuid>`
   - `opencode --session <id> --auto`
   - `omp --session-id <uuid> --model <m>`
3. fr waits, within the dispatch budget, for `status.state` ∈ {idle, done} with the harness
   as the foreground process.
4. fr checkpoints `submission-started`.
5. `hc send <t> <brief>` submits the brief. Its reply must say `started: true`. A stall is
   never retried blindly: fr reads the terminal and refuses, as classic does for OpenCode
   and omp.
6. fr checkpoints `active` and returns the address.

Any failure after step 1 kills and removes the terminal. `existing_dispatches`, status,
close and message find the terminal by R5's rule: `hc get <name>`, confirmed by its label,
else one `hc ls --json` plus an `hc get` of each live terminal, looking for the label.

### C. Restart, replacement and recovery (R7-R11)

**`restart_idle` under hc** returns every hc session as skipped with the draft reason,
unless the caller passes the acknowledgement. The driver never passes it. The CLI
(`--discard-drafts`) and `batch replace` do.

With the acknowledgement, R8's eligibility is checked twice: once outside `pane_lock` and
once inside it, as classic does. Then:

1. fr presses the harness's clear keys: `hc keys <t> ctrl+c` for Claude and OpenCode, the
   keys phase 1 measures, and `ctrl+c ctrl+c` for omp as today.
2. fr types the harness's exit command and waits until `foreground.pid` equals the
   terminal's `pid` (back at the shell), with the cwd checked.
3. fr relaunches with the resume arguments.
4. fr waits until the status reads ready with the recorded session.

Each step writes the descriptor checkpoint that the classic code writes for it.

**Replacement and recovery** reuse the request, the event and the triage command. In
`triage_batch_cmd.py`:

- The `"herdr"` checks at `:1317`/`:1360` become membership of `{"herdr", "herdr-core"}`.
- In-place replacement needs `new.runner == original.runner`.
- `--recover` takes `--to <runner>`. A change of runner is allowed only from `herdr` to
  `herdr-core`, and the source's absence is proven by the source runner:
  `HerdrRunner.replacement_pending`/`recovery.absent` gains the `server_not_running`
  answer as proof.
- `ReplacementEvent` already records `old` and `new` as `Launch`es with a runner. The
  readers that pick a batch's current runner (`_session_runner`, `wave_driver_recovery.py:
  320-332`, and `last_dispatch` users) take the runner of the latest successful replacement
  event's `new` when there is one. A ReplacementEvent from before this change already holds
  `runner: herdr` on both sides, so no judgements schema change is needed. If phase 1 finds
  a reader the claim misses, that reader is fixed in the same phase.

A cross-host recovery of Claude has no recorded session id (classic kept no Claude
descriptor), so it starts fresh from `managed.reconstruct` with the HOLD brief, as OpenCode
recovery does today.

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
5. The clear keys each harness takes, and a stable hc server identity.

Experiments use only terminals the run starts, and the run kills and removes them.

### Non-goals

- No change to hc itself (an ANSI read, a session-id report or a focus command would each be
  an upstream request).
- No change to the omp extension defects #2041 found.
- No automatic choice of runner: `defaults.launch.runner` stays the operator's setting.

## Design shape

```
packages/fr-herdr/
  pyproject.toml                 + fr.runners: herdr-core = fr_herdr.hc_runner:HerdrCoreRunner
  src/fr_herdr/
    _hc.py                       NEW  the one hc seam: _run_hc, HcError(kind)        (R1)
    hc_runner.py                 NEW  HerdrCoreRunner: dispatch, status, notes,       (R1-R6, R12)
                                      activity, message, close, adopt, restart, replace
    hc_session.py                NEW  observe / to-shell / launch / submit over hc    (R3, R8)
    hc_restart.py                NEW  restart_idle under hc, draft-ack gate           (R7, R8)
    hc_replacement.py            NEW  replace + recover operations, cross-host        (R9-R11)
    managed.py                   ~    Descriptor.host; host-aware server identity     (R4)
    runner.py                    ~    preflight names herdr-core when only hc is here (R2)
    recovery.py                  ~    server_not_running proves absence               (R11)
    cli.py                       ~    --host, --discard-drafts (alias --omp-…)       (R13)
    restart.py / opencode.py / omp.py / replacement.py
                                 ~    herdr env reads become parameters; behaviour same
packages/fr/src/fr/
  commands/triage_batch_cmd.py   ~    replace/recover accept herdr-core, --to;        (R9-R12)
                                      adopt --list default by environment
  triage/wave_driver_recovery.py ~    current runner from the latest replacement      (R11)
tests/
  fixtures/hc/                   NEW  captured hc JSON and screens (phase 1)
  unit/test_hc_*.py              NEW  over a faked _run_hc
  scenarios/herdr-core-*.sh      NEW  stub hc on PATH replaying captures (candidate)
docs/herdr-control-sessions.md   ~    the herdr-core runner                           (R14)
```

```
dispatch(item)                                   restart (ack only)
  hc run --bg (login shell, labels)                hc keys <t> <clear>
  descriptor: prepared + session id                send exit -> foreground.pid == shell pid
  hc send "<harness> <session/model args>"         send "<harness> --resume|--restore <id>"
  wait status ready (harness foreground)           wait ready with recorded session
  descriptor: submission-started                   descriptor: active
  hc send <brief> -> started: true
  descriptor: active -> return tNN
```

## Verification

strategy: candidate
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
   without `hc` or `HC_TERMINAL_ID`; the `herdr` runner's refusal names `herdr-core`.
2. Unit: dispatch argv: the `hc run` flags and labels, the where label from a group and from
   the caller's space, the launch command per harness with fr's session id, the brief sent
   only after a ready status, the handle returned only on `started: true`, and the terminal
   killed and removed on each failure.
3. Unit: status mapping for every hc state and status (including `error`, `finished` and
   `not_found`), notes from `kind`/`msg`, background work from `records`, lookup by name and
   label, never a terminal labelled for another item.
4. Unit: restart_idle under hc skips every session without the acknowledgement, and with it
   restarts each harness, keeps the address, checkpoints each step, and refuses on a
   foreground mismatch, a missing session id, a fresh process or a working record.
5. Unit: replacement under hc, with its pending and `--repair` paths; omp only to omp.
6. Unit: recovery under hc, and cross-host recovery from herdr on `server_not_running`; the
   runner change refused for an in-place replacement.
7. Unit: descriptor keys: a classic key is unchanged; herdr and hc keys never collide; a
   descriptor written before `host` existed reads as `herdr`.
8. Unit: every existing `fr_herdr` test passes unchanged in what it asserts.
9. Scenario (candidate): `tests/scenarios/herdr-core-*.sh` through the installed candidate.
10. client-live: `herdr-core-live`, the operator's walk on a real hc before merge.
