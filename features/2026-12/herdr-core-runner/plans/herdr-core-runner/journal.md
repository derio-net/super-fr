<!-- fr:journal-schema=5 -->
# Journal: 2026-12-herdr-core-runner--herdr-core-runner

<!-- fr:journal kind=discovery scope=plan id=hc-d1 created=2026-12-16T10:39:10+00:00 phase=1 -->
### hc-d1 · discovery · D1 true: claude, opencode and omp started from a terminal's login shell all report status to hc (phase 1)

Measured on hc 0.1.23 with real claude 2.1.x (haiku), opencode 2.x and omp 19.7.0, each
started by `hc send <t> '<launch command>'` into a shell terminal fr started with
`hc run --bg --no-notify`. `hc get --json` shows `status.app` = `claude-code`,
`opencode`, `omp` and `status.state` idle/working/done/blocked, `foreground.argv` the
launched argv (it carries the session id), and `foreground.pid != pid` (the shell's).
Status clears and `foreground.pid == pid` again when the harness exits to the shell.
Claude in an untrusted folder reports `blocked` / `kind: permission` / `msg: trust this
folder`; a launch into such a folder never reaches ready. OpenCode never reports
`done` (idle after a turn); Claude and omp report `done`. Captures: tests/fixtures/hc.

<!-- fr:journal kind=discovery scope=plan id=hc-d2 created=2026-12-16T10:39:10+00:00 phase=1 -->
### hc-d2 · discovery · D2 `hc get --json` captured at shell, ready, working, blocked and with a working subagent record (phase 1)

Captures for Claude at the shell, ready, working, done, blocked (trust dialog) and with
a working subagent record (`records: {<id>: {app, state: working, title}}`); OpenCode
ready, working and done (its `records` is keyed by the OpenCode session id, so hc
does expose it for OpenCode, while omp has no `records`); omp ready, working and done.
A blocked OpenCode or omp could not be elicited: OpenCode with its default approvals
and omp wrote and ran outside the folder without asking. The error states and a
Claude `kind: question` are not captured; the status map is tested on the captured
kinds and on synthetic edits of captured state values.

<!-- fr:journal kind=discovery scope=plan id=hc-d3 created=2026-12-16T10:39:10+00:00 phase=1 -->
### hc-d3 · discovery · D3 hc send reply, and a terminal that has ever run a reporting harness wraps plain sends in a note (phase 1)

A send that starts a turn replies `{started: true, status: <state at send>, turn: n}`
for all three harnesses, also while the harness is working (queued, `started: true`).
A send to a shell that never ran a reporting program is typed plain and replies
`{started: null, status: null, turn: 0}`. **After a harness has reported once in a
terminal (`reported: true`), a send to its shell (`started: false`) is typed as
`<hc from="t.. name">text</hc>` and the shell fails to parse it; `--force` does the
same and `--if idle` refuses `status_mismatch`.** So `hc send` can type a launch
command only into a terminal that has not yet run a harness (dispatch, recovery into
a new terminal). R8's restart and R9's in-terminal replacement must type their
relaunch with `hc keys` instead (see hc-d9). Sends to a harness are shown to it
wrapped in `<hc from=...>`.

<!-- fr:journal kind=discovery scope=plan id=hc-d4 created=2026-12-16T10:39:10+00:00 phase=1 -->
### hc-d4 · discovery · D4 OpenCode plain-text readiness: the input rows between the ┃ bars are empty when ready (phase 1)

`hc read --json` is `{complete, how, text}`. OpenCode's ready screen ends with a block
of rows starting `┃` (blank input rows, then the model line `Build auto · <model> ...`),
then a `╹▀▀▀` rule and a footer. A draft shows as text on one of the `┃` rows above the
model line. `hc_session.opencode_input_empty` reads exactly that (None when no box).
Claude's faint prompt suggestion (e.g. `check on the subagent`) appears after `❯` and
cannot be told from typed text in `hc read`, as the spec says.

<!-- fr:journal kind=discovery scope=plan id=hc-d5 created=2026-12-16T10:39:10+00:00 phase=1 -->
### hc-d5 · discovery · D5 clear keys: ctrl+c clears a draft in all three; a second ctrl+c (one call) exits the harness even on an empty box (phase 1)

Claude: with a draft, `ctrl+c` clears the box; `ctrl+c ctrl+c` sent in ONE `hc keys`
call exits Claude to the shell on a draft or an empty box (the same two presses a
second apart did not exit it while a subagent record was live). OpenCode: one `ctrl+c`
clears a draft and one `ctrl+c` on an EMPTY box exits it. omp: `ctrl+c` clears a
draft, a lone `ctrl+c` on an empty box does nothing, and `ctrl+c ctrl+c` in one call
exits it. So no clear key is safe on an empty box: a restart must not press a clear
key and then re-read before the exit command (R8 step 2 reads the foreground after
clearing; for OpenCode that read finds the shell already).

<!-- fr:journal kind=discovery scope=plan id=hc-d6 created=2026-12-16T10:39:10+00:00 phase=1 -->
### hc-d6 · discovery · D6 stable hc server identity: the core id of `hc server status`, not HC_SCOPE (phase 1)

`HC_SCOPE` differs between two terminals of the same core (`<ms>-<hash>`), so it is
no server identity. `HC_TERMINAL_SOCKET` (the core's socket path) and `hc server
status`'s `core.id` are the same for every terminal. `managed.server_identity("hc")`
is `hc:<core.id>`. Not measured: whether `core.id` survives a core restart (it would
have ended every terminal of the operator's session).

<!-- fr:journal kind=discovery scope=plan id=hc-d7 created=2026-12-16T10:39:10+00:00 phase=1 -->
### hc-d7 · discovery · D7 true: Claude `--resume <id>` keeps the session id (phase 1)

Started `claude --session-id <uuid>`, exited, relaunched `claude --resume <uuid>`: the
foreground argv carries the same id and the projects folder holds one transcript,
`<id>.jsonl`, with both turns. Capture: claude-resumed.json.

<!-- fr:journal kind=discovery scope=plan id=hc-d8 created=2026-12-16T10:39:10+00:00 phase=1 -->
### hc-d8 · discovery · D8 omp session file: ~/.omp/agent/sessions/<folder>/<time>_<id>.jsonl (phase 1)

With `omp --session-id <uuid>` and a first turn, the file is
`~/.omp/agent/sessions/<folder>/<ISO time>_<uuid>.jsonl`. `<folder>` for a cwd below
the home directory is `-<path below home, each non-alphanumeric as ->`
(`-Docs-projects-super-fr`), elsewhere `--<path as ->--`. The file appears with the
first turn, not at launch. `hc_session.omp_session_file` globs `*_<id>.jsonl` there.

<!-- fr:journal kind=discovery scope=plan id=hc-d9 created=2026-12-16T10:39:10+00:00 phase=1 -->
### hc-d9 · discovery · hc keys types one character a key: no double quote and no underscore; hc send cannot type into a used shell (phase 1)

`hc keys <t> -- <char>...` types a literal single character: letters, digits, space
(`space`), `-`, `/`, `'`, `\`, `$` work; `"` and `_` are refused (`unknown key`). With
hc-d3 this decides R8's relaunch: the command typed into a used shell must be built of
typable characters. `shlex.quote` uses `"` (for an embedded `'`) and a session id may
hold `_` (OpenCode's `ses_...`), so the restart code needs its own quoting, e.g.
`$'...'` with `\x22` and `\x5f` for those two. A claude/omp uuid and a plain model are
all typable. hc-d1..d8 hold; D1 is true for every harness.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-16T10:39:10+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

one new class and one entry point; nothing existing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t2 created=2026-12-16T10:39:10+00:00 phase=1 -->
### no-refactor-p1-t2 · discovery · no-refactor-because P1.T2 (phase 1)

measurement and captures only; no code

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-16T10:39:10+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

new modules (hc_session, hc_runner) built from the classic helpers by import; no classic code was duplicated or needed reshaping

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t5 created=2026-12-16T10:39:10+00:00 phase=1 -->
### no-refactor-p1-t5 · discovery · no-refactor-because P1.T5 (phase 1)

methods added to the new class; the only classic edits are one preflight branch and adopt_list_runner, both minimal

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-16T10:39:10+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

scenario scripts and a stub only
