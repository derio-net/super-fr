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

<!-- fr:journal kind=finding scope=plan id=p1-r1 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r1 · finding [open] (reviewer: in scope) · find_terminal's label scan did an hc get per live terminal; hc ls --label makes it one call per item (phase 1)

find_terminal's label scan did an hc get per live terminal; hc ls --label makes it one call per item

<!-- fr:journal kind=finding scope=plan id=p1-r2 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r2 · finding [open] (reviewer: in scope) · server_identity('hc') ran hc server status on every key; cache it per process (phase 1)

server_identity('hc') ran hc server status on every key; cache it per process

<!-- fr:journal kind=finding scope=plan id=p1-r3 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r3 · finding [open] (reviewer: in scope) · classic descriptors gained "host": "herdr", no longer byte-identical (phase 1)

classic descriptors gained "host": "herdr", no longer byte-identical

<!-- fr:journal kind=finding scope=plan id=p1-r4 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r4 · finding [open] (reviewer: in scope) · the brief-after-ready test passed without wait_ready (phase 1)

the brief-after-ready test passed without wait_ready

<!-- fr:journal kind=finding scope=plan id=p1-r5 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r5 · finding [open] (reviewer: in scope) · checkpoint order not asserted (phase 1)

checkpoint order not asserted

<!-- fr:journal kind=finding scope=plan id=p1-r6 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r6 · finding [open] (reviewer: in scope) · a finished name lookup failed the whole status read (phase 1)

a finished name lookup failed the whole status read

<!-- fr:journal kind=finding scope=plan id=p1-r7 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r7 · finding [open] (reviewer: in scope) · the /fr-goal brief sent by hc send arrives wrapped and may not run as a slash command (phase 1)

the /fr-goal brief sent by hc send arrives wrapped and may not run as a slash command

<!-- fr:journal kind=finding scope=plan id=p1-r8 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r8 · finding [open] (reviewer: in scope) · scenarios called runner methods instead of fr triage batch dispatch --to herdr-core (phase 1)

scenarios called runner methods instead of fr triage batch dispatch --to herdr-core

<!-- fr:journal kind=finding scope=plan id=p1-r9 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r9 · finding [open] (reviewer: in scope) · check_adopt_contract ran on an empty fake (phase 1)

check_adopt_contract ran on an empty fake

<!-- fr:journal kind=finding scope=plan id=p1-r10 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r10 · finding [open] (reviewer: in scope) · claude-working-subagent.json re-serialised without a note (phase 1)

claude-working-subagent.json re-serialised without a note

<!-- fr:journal kind=finding scope=plan id=p1-r11 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r11 · finding [open] (reviewer: in scope) · message checked status then sent unconditionally (phase 1)

message checked status then sent unconditionally

<!-- fr:journal kind=finding scope=plan id=p1-r12 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r12 · finding [open] (reviewer: in scope) · a stalled submit refused without reading the terminal (phase 1)

a stalled submit refused without reading the terminal

<!-- fr:journal kind=finding scope=plan id=p1-r13 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=in -->
### p1-r13 · finding [open] (reviewer: in scope) · host rule written twice with no agreement test (phase 1)

host rule written twice with no agreement test

<!-- fr:journal kind=finding scope=plan id=p1-r14 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=out -->
### p1-r14 · finding [open] (reviewer: out of scope) · a failed dispatch leaves a stale prepared descriptor (phase 1)

a failed dispatch leaves a stale prepared descriptor

<!-- fr:journal kind=finding scope=plan id=p1-r15 created=2026-12-16T11:00:14+00:00 phase=1 state=open review_scope=out -->
### p1-r15 · finding [open] (reviewer: out of scope) · Test Plan 9's restart-idle half untested in phase 1 (phase 1)

Test Plan 9's restart-idle half untested in phase 1

<!-- fr:journal kind=review scope=plan id=review-phase-1 created=2026-12-16T11:00:14+00:00 phase=1 -->
### review-phase-1 · review · phase 1 review: 13 in scope fixed, 2 out of scope (phase 1)

Independent reviewer over 4a2ea23e1e51..887b02afe1 against spec R1-R6, R12. 13 in-scope findings fixed in b0bfff01cf and 08bec9fd1a (with tests), 2 out of scope. An automated security review of the new launch line added control-character and option-looking-brief refusals plus `--` before the positional prompt (08bec9fd1a).

<!-- fr:journal kind=finding scope=plan id=p1-r1-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r1 -->
### p1-r1-resolved · finding [fixed] · resolves p1-r1: find_terminal's label scan did an hc get per live terminal; hc ls --label makes it one call per item (phase 1)

b0bfff01cf: one `hc ls --label fr_item=<id>` and one `hc get`; test_the_label_fallback_is_one_ls_and_one_get_not_a_get_per_terminal.

<!-- fr:journal kind=finding scope=plan id=p1-r2-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r2 -->
### p1-r2-resolved · finding [fixed] · resolves p1-r2: server_identity('hc') ran hc server status on every key; cache it per process (phase 1)

b0bfff01cf: core id cached per process (managed._hc_core, reset by an autouse fixture); test_the_core_id_is_asked_once_per_process.

<!-- fr:journal kind=finding scope=plan id=p1-r3-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r3 -->
### p1-r3-resolved · finding [fixed] · resolves p1-r3: classic descriptors gained "host": "herdr", no longer byte-identical (phase 1)

b0bfff01cf: a model_serializer omits host for herdr; test_a_classic_descriptor_serialises_byte_identically_to_before_host_existed pins the literal bytes.

<!-- fr:journal kind=finding scope=plan id=p1-r4-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r4 -->
### p1-r4-resolved · finding [fixed] · resolves p1-r4: the brief-after-ready test passed without wait_ready (phase 1)

b0bfff01cf: fake answers not-ready states first; test_the_handle_returns_only_after_the_turn_started and test_opencode_enter_is_pressed_only_after_the_box_holds_the_brief (mutation-checked: 6 fail without the wait).

<!-- fr:journal kind=finding scope=plan id=p1-r5-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r5 -->
### p1-r5-resolved · finding [fixed] · resolves p1-r5: checkpoint order not asserted (phase 1)

b0bfff01cf: test_the_checkpoints_are_saved_in_order_around_the_launch_send.

<!-- fr:journal kind=finding scope=plan id=p1-r6-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r6 -->
### p1-r6-resolved · finding [fixed] · resolves p1-r6: a finished name lookup failed the whole status read (phase 1)

b0bfff01cf: finished falls through like not_found; test_a_finished_name_answer_falls_through_like_not_found.

<!-- fr:journal kind=finding scope=plan id=p1-r7-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r7 -->
### p1-r7-resolved · finding [fixed] · resolves p1-r7: the /fr-goal brief sent by hc send arrives wrapped and may not run as a slash command (phase 1)

Measured on probe terminals (Claude runs a launch-line prompt as the command; OpenCode --prompt + enter runs it; omp positional goes to the model; omp accepts --). Spec R3/Design B amended (ffad1830ef): the brief rides the launch command. b0bfff01cf + 08bec9fd1a implement it; test_the_brief_rides_the_launch_command_and_no_separate_send_follows, test_the_brief_is_one_quoted_argument_in_each_harness_form, test_opencode_waits_for_the_prefilled_brief_not_an_empty_box. omp's model must start the skill itself: the herdr-core-live walk confirms it.

<!-- fr:journal kind=finding scope=plan id=p1-r8-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r8 -->
### p1-r8-resolved · finding [fixed] · resolves p1-r8: scenarios called runner methods instead of fr triage batch dispatch --to herdr-core (phase 1)

08bec9fd1a: tests/unit/test_hc_dispatch_cli.py runs `fr triage batch dispatch … --to herdr-core --yes` in process with the real runner and a capture-backed hc, asserting DispatchEvent.runner and handle, then status, message and close. The installed-candidate scenarios cannot drive dispatch (it needs the forge and clone fakes that live only in tests.unit); they drive the installed runner and `adopt --list` CLI.

<!-- fr:journal kind=finding scope=plan id=p1-r9-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r9 -->
### p1-r9-resolved · finding [fixed] · resolves p1-r9: check_adopt_contract ran on an empty fake (phase 1)

b0bfff01cf: test_adopt_contract_with_a_labelled_harness_and_a_plain_shell_present.

<!-- fr:journal kind=finding scope=plan id=p1-r10-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r10 -->
### p1-r10-resolved · finding [fixed] · resolves p1-r10: claude-working-subagent.json re-serialised without a note (phase 1)

b0bfff01cf: rewritten in hc's compact form with unchanged values, and tests/fixtures/hc/README.md says so.

<!-- fr:journal kind=finding scope=plan id=p1-r11-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r11 -->
### p1-r11-resolved · finding [fixed] · resolves p1-r11: message checked status then sent unconditionally (phase 1)

b0bfff01cf: idle sends with --if idle; done re-reads before sending; docstring names the remaining race; two tests.

<!-- fr:journal kind=finding scope=plan id=p1-r12-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r12 -->
### p1-r12-resolved · finding [fixed] · resolves p1-r12: a stalled submit refused without reading the terminal (phase 1)

b0bfff01cf: both stall errors carry the last 12 lines of hc read, taken before cleanup; test_a_stalled_start_is_an_error_with_the_terminals_tail_and_no_terminal_left.

<!-- fr:journal kind=finding scope=plan id=p1-r13-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=fixed resolves=p1-r13 -->
### p1-r13-resolved · finding [fixed] · resolves p1-r13: host rule written twice with no agreement test (phase 1)

b0bfff01cf: test_adopt_list_runner_follows_the_host_rule over every env combination.

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=open resolves=p1-r14 out_of_scope=true -->
### p1-r14-resolved · finding [out-of-scope] · resolves p1-r14: a failed dispatch leaves a stale prepared descriptor (phase 1)

Classic dispatch (runner.py:431-510) leaves the same descriptor; not caused by this change.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved created=2026-12-16T11:00:14+00:00 phase=1 state=open resolves=p1-r15 out_of_scope=true -->
### p1-r15-resolved · finding [out-of-scope] · resolves p1-r15: Test Plan 9's restart-idle half untested in phase 1 (phase 1)

It is R13's, planned in phase 2 (02.yaml task 3); not a defect of phase 1.

<!-- fr:journal kind=discovery scope=plan id=hc-d10 created=2026-12-16T11:33:49+00:00 phase=2 -->
### hc-d10 · discovery · D10 hc keys types NO `$`, `(`, `)`, `<`, `"`, `_` (hc-d9 was wrong about `$`); the relaunch is typed as eval of a backtick printf of octal escapes (phase 2)

Measured on hc 0.1.23, every printable ASCII character sent as one key
(`hc keys <t> -- <c>`): typable are letters, digits and `' , - . / ; = [ \ ] ` ` plus
the key name `space`. Refused (`unknown key`): ``! " # $ % & ( ) * + : < > ? @ ^ _ { | } ~``.
`shift+4` is accepted and types `4`, not `$`; no key name (`dollar`, `underscore`) exists.
hc-d9's claim that `$` types is false, so R8's `$'...'` words cannot be typed. What can
be typed is `eval ` + a backtick, `printf`, a single-quoted run of `\NNN` octal escapes
(every byte of the line) and a backtick: the shell expands it to any line at all, `"`,
`$`, `(`, `<` and `_` included. Unquoted, the substitution is word-split and re-joined
by eval, so the evaluated line holds no run of spaces and no glob character: each
argument is a bare `[A-Za-z0-9/.-]+` word or a `$'\xNN...'` word (spec R8's own words),
which survive that. Round-tripped through real bash and zsh in
tests/unit/test_hc_restart.py, and typed through real hc into real zsh with Claude
(`--resume`) and OpenCode (`--prompt "$p"`, brief from a file holding `"`, `$`, backtick,
`(`, `<`, `_`, `;` and a newline: arrived as one argument, byte for byte).
OpenCode's brief needs none of the keys the spec listed (`=`, `(`, `<`, `)`, `;`, `.`)
typed: `p=$(<file);opencode ... --prompt "$p"` is inside the octal layer. The spec's
R8 wording ("one `$'...'` word per argument ... typed") should say the line is typed as
the octal `eval` form.

<!-- fr:journal kind=discovery scope=plan id=hc-d11 created=2026-12-16T11:33:49+00:00 phase=2 -->
### hc-d11 · discovery · D11 `_run_hc` put `--json` after the key separator, where hc reads it as a key; and a live restart under hc, measured (phase 2)

`hc keys <t> -- a b --json` fails (`unknown key "--json"`); `hc keys <t> --json -- a b`
works. `_run_hc` appended `--json` last, so every typed relaunch would have failed live;
it now inserts it before `--` (tests/unit/test_hc_seam.py). The unit fake sees the args
before the flag is added; the scenario's stub hc (which sees the real argv) caught it.
Live, with real Claude (claude-haiku-5-5) and OpenCode (github-copilot/claude-haiku-5.5)
in terminals this run started and removed: `hc_restart.restart_idle(discard_drafts=True)`
pressed `ctrl+c ctrl+c` (Claude) / one `ctrl+c` (OpenCode, box empty), typed the
relaunch, and the same address came back ready: Claude on `--resume <same id>` with its
earlier turn kept (turn 1); OpenCode on a new `ses_...` id with the prompt filled from
the file, enter pressed once, turn taken. Without the acknowledgement nothing was pressed.
A zsh test harness must run `zsh -f -c`: `~/.zshenv` rebuilds PATH and hides a stub.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t1 created=2026-12-16T11:33:49+00:00 phase=2 -->
### no-refactor-p2-t1 · discovery · no-refactor-because P2.T1 (phase 2)

one new int field, one line function and one report branch beside the existing age_unreadable ones; nothing existing to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p2-t3 created=2026-12-16T11:33:49+00:00 phase=2 -->
### no-refactor-p2-t3 · discovery · no-refactor-because P2.T3 (phase 2)

cli.py gained a host branch and one renamed flag with its old spelling as an alias; the classic path is unchanged

<!-- fr:journal kind=finding scope=plan id=p2-r1 created=2026-12-16T11:44:37+00:00 phase=2 state=open review_scope=in -->
### p2-r1 · finding [open] (reviewer: in scope) · opencode_line's `;` launched OpenCode even when cd or the brief read failed (phase 2)

opencode_line's `;` launched OpenCode even when cd or the brief read failed

<!-- fr:journal kind=finding scope=plan id=p2-r2 created=2026-12-16T11:44:37+00:00 phase=2 state=open review_scope=in -->
### p2-r2 · finding [open] (reviewer: in scope) · OpenCode's second ctrl+c was pressed without checking the foreground (phase 2)

OpenCode's second ctrl+c was pressed without checking the foreground

<!-- fr:journal kind=finding scope=plan id=p2-r3 created=2026-12-16T11:44:37+00:00 phase=2 state=open review_scope=in -->
### p2-r3 · finding [open] (reviewer: in scope) · the .brief file was removed only on full success (phase 2)

the .brief file was removed only on full success

<!-- fr:journal kind=finding scope=plan id=p2-r4 created=2026-12-16T11:44:37+00:00 phase=2 state=open review_scope=in -->
### p2-r4 · finding [open] (reviewer: in scope) · vacuous assertions in test_hc_restart.py (phase 2)

vacuous assertions in test_hc_restart.py

<!-- fr:journal kind=finding scope=plan id=p2-r5 created=2026-12-16T11:44:37+00:00 phase=2 state=open review_scope=in -->
### p2-r5 · finding [open] (reviewer: in scope) · create_session could refuse after the exit keys (phase 2)

create_session could refuse after the exit keys

<!-- fr:journal kind=finding scope=plan id=p2-r6 created=2026-12-16T11:44:37+00:00 phase=2 state=open review_scope=in -->
### p2-r6 · finding [open] (reviewer: in scope) · no shell-in-front re-check before typing the relaunch (phase 2)

no shell-in-front re-check before typing the relaunch

<!-- fr:journal kind=finding scope=plan id=p2-r7 created=2026-12-16T11:44:37+00:00 phase=2 state=open review_scope=out -->
### p2-r7 · finding [open] (reviewer: out of scope) · interactive aliases/functions named claude/opencode/omp change the eval'd argv (phase 2)

interactive aliases/functions named claude/opencode/omp change the eval'd argv

<!-- fr:journal kind=finding scope=plan id=p2-r8 created=2026-12-16T11:44:37+00:00 phase=2 state=open review_scope=out -->
### p2-r8 · finding [open] (reviewer: out of scope) · R8's --prompt "$p" puts the OpenCode brief in its process argv (phase 2)

R8's --prompt "$p" puts the OpenCode brief in its process argv

<!-- fr:journal kind=review scope=plan id=review-phase-2 created=2026-12-16T11:44:37+00:00 phase=2 -->
### review-phase-2 · review · phase 2 review: 6 in scope fixed, 2 out of scope (phase 2)

Independent reviewer over 08bec9fd1a..c2d4d736d5 against R7, R8, R13; it ran the octal relaunch line through real bash and zsh with hostile arguments (no injection, byte-for-byte). 6 in-scope findings fixed in 347613780a with tests; 2 out of scope. herdr-core scenarios: 3 passed through tests/integration/test_scenarios.py.

<!-- fr:journal kind=finding scope=plan id=p2-r1-resolved created=2026-12-16T11:44:37+00:00 phase=2 state=fixed resolves=p2-r1 -->
### p2-r1-resolved · finding [fixed] · resolves p2-r1: opencode_line's `;` launched OpenCode even when cd or the brief read failed (phase 2)

347613780a: chained with &&; test_an_opencode_line_launches_nothing_when_cd_or_the_brief_read_fails, test_the_opencode_relaunch_goes_to_the_checkout_when_the_shell_is_elsewhere.

<!-- fr:journal kind=finding scope=plan id=p2-r2-resolved created=2026-12-16T11:44:37+00:00 phase=2 state=fixed resolves=p2-r2 -->
### p2-r2-resolved · finding [fixed] · resolves p2-r2: OpenCode's second ctrl+c was pressed without checking the foreground (phase 2)

347613780a: one read; second key only while OpenCode is foreground, else foreground-mismatch; test_opencode_second_ctrl_c_branches, test_opencode_second_ctrl_c_reads_once_and_presses_when_it_is_still_in_front.

<!-- fr:journal kind=finding scope=plan id=p2-r3-resolved created=2026-12-16T11:44:37+00:00 phase=2 state=fixed resolves=p2-r3 -->
### p2-r3-resolved · finding [fixed] · resolves p2-r3: the .brief file was removed only on full success (phase 2)

347613780a: removed in a finally on every path; written O_EXCL 0600 after unlink; test_a_failed_relaunch_leaves_no_brief_file, test_the_brief_file_is_private_even_when_one_was_left_behind.

<!-- fr:journal kind=finding scope=plan id=p2-r4-resolved created=2026-12-16T11:44:37+00:00 phase=2 state=fixed resolves=p2-r4 -->
### p2-r4-resolved · finding [fixed] · resolves p2-r4: vacuous assertions in test_hc_restart.py (phase 2)

347613780a: both tests now assert the per-address report lines.

<!-- fr:journal kind=finding scope=plan id=p2-r5-resolved created=2026-12-16T11:44:37+00:00 phase=2 state=fixed resolves=p2-r5 -->
### p2-r5-resolved · finding [fixed] · resolves p2-r5: create_session could refuse after the exit keys (phase 2)

347613780a: created under the lock before the exit keys (an unused session accepted, commented); test_a_session_that_cannot_be_created_presses_no_key.

<!-- fr:journal kind=finding scope=plan id=p2-r6-resolved created=2026-12-16T11:44:37+00:00 phase=2 state=fixed resolves=p2-r6 -->
### p2-r6-resolved · finding [fixed] · resolves p2-r6: no shell-in-front re-check before typing the relaunch (phase 2)

347613780a: re-checked immediately before type_line, repair checkpoint otherwise; test_nothing_is_typed_when_the_shell_is_no_longer_in_front.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved created=2026-12-16T11:44:37+00:00 phase=2 state=open resolves=p2-r7 out_of_scope=true -->
### p2-r7-resolved · finding [out-of-scope] · resolves p2-r7: interactive aliases/functions named claude/opencode/omp change the eval'd argv (phase 2)

Reviewer-tagged out: phase 2's restart inherits the launch-line form phase 1's dispatch introduced; the security lens reviews the whole feature diff and owns it.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved created=2026-12-16T11:44:37+00:00 phase=2 state=open resolves=p2-r8 out_of_scope=true -->
### p2-r8-resolved · finding [out-of-scope] · resolves p2-r8: R8's --prompt "$p" puts the OpenCode brief in its process argv (phase 2)

Reviewer-tagged out: a spec-level choice (R8), the same exposure classic OpenCode relaunch has; the brief holds batch text already in the triage state on this host.

<!-- fr:journal kind=discovery scope=plan id=p3-fixture-commit-from-red-run created=2026-12-16T12:13:40+00:00 phase=3 -->
### p3-fixture-commit-from-red-run · discovery · The fixture guard's red run left a fourth empty `fixture` commit on the branch (phase 3)

Running the new guard test against the OLD `_checkout` (the RED step) executed `git commit
--allow-empty -m fixture` in the test's cwd, which for the refusal test was still the
worktree: commit f77a0f762b, on top of the three earlier ones (11e327aaeb, 06f77df464,
adf7abdc96). History was not rewritten; the orchestrator removes all four. The test now
chdirs into its own temp repo first, so it cannot reach the suite's checkout against
either version of the code. `_checkout` now `git init`s a fresh temp dir (local
user.name/email, GIT_* stripped), refuses a toplevel other than that dir, commits only
there and chdirs into it; tests/unit/test_herdr_core_fixture_checkout.py proves a run
inside a checkout leaves its HEAD unchanged.

<!-- fr:journal kind=decision scope=plan id=p3-hc-replacement-shape created=2026-12-16T12:13:40+00:00 phase=3 -->
### p3-hc-replacement-shape · decision · hc replacement: Claude and OpenCode start fresh, omp restores; the brief rides the typed line from a file (phase 3)

In-place replacement under hc follows classic replacement: Claude gets a fresh session id
(`--session-id <new uuid>`) and OpenCode a fresh API session, each on the reconstructed
brief; omp restores its recorded session on the new model with no brief unless HOLD. The
brief is never typed: `hc_restart.brief_line` types `p=$(<file) && <argv> -- "$p"`
(`--prompt` for OpenCode) as R8's `eval printf` line, the file in fr's cache, removed in
`finally`. Checkpoints: prepared, source-exited, launch-started, then for a brief on the
line submission-started and uptake-confirmed (OpenCode: target-ready, submission-started,
enter, uptake-confirmed), then batch-committed, active. The shell (bash/zsh), the
foreground argv, status and records are checked at inspect, so an ineligible source is
refused before prepare writes anything.

<!-- fr:journal kind=decision scope=plan id=p3-hc-recovery-sessions created=2026-12-16T12:13:40+00:00 phase=3 -->
### p3-hc-recovery-sessions · decision · hc recovery reopens a recorded Claude or omp session; OpenCode starts fresh (phase 3)

R10's "reopens the recorded session id where fr recorded one" is applied to Claude
(`--resume <id>`) and omp (`--restore <id>`) when the source descriptor's harness equals
the target's; OpenCode starts fresh, as R8 and classic recovery do. A Claude source with no
recorded id (or another harness) starts fresh on a new uuid with the HOLD brief. The
launch line, HOLD brief included, goes by one `hc send` into the new terminal's fresh
shell, as dispatch sends it.

<!-- fr:journal kind=discovery scope=plan id=p3-cross-host-request-fields created=2026-12-16T12:13:40+00:00 phase=3 -->
### p3-cross-host-request-fields · discovery · ReplacementRequest gains from_runner and source_gone; the verb's runner choice lives in fr/triage/replace_runner.py (phase 3)

Cross-host recovery needs the source runner and the operator's --source-gone to reach the
runner, so `ReplacementRequest` gained `from_runner: str | None` and `source_gone: bool`
(defaults keep every existing caller). `HerdrCoreRunner.replacement_session` routes on
them (`hc_replacement.operation`). The verb's runner rules (in place keeps the latest
dispatch's runner; only --recover or --repair may move herdr -> herdr-core; --source-gone
only with that move; --recover --harness claude only onto herdr-core) are pure functions
in `fr/triage/replace_runner.py`. triage_batch_cmd.py still grew 18 lines (new options,
the two-event write), so its module budget moved 2972 -> 2995 with the reason in
tests/unit/test_tripwire_module_budget.py; the PR should say so.

<!-- fr:journal kind=discovery scope=plan id=p3-herdr-server-not-running-capture created=2026-12-16T12:13:40+00:00 phase=3 -->
### p3-herdr-server-not-running-capture · discovery · herdr 0.9.5 answers `server_not_running` on stderr, exit 1, for a socket with no server (phase 3)

Captured live from `herdr pane list` with HERDR_SOCKET_PATH at a path with no server, and
with it unset (the default socket): `{"id":"cli:pane:list","error":{"code":
"server_not_running","message":"no herdr server is running at <socket>; ..."}}` on
stderr, exit 1. Saved redacted as tests/fixtures/herdr/server-not-running.json; the
unit tests' and the scenario's stub herdr replay it. CrossHostRecovery asks herdr only
when the classic descriptor's socket path still exists (or for the default server under
--source-gone), and never reads herdr's rosters.

<!-- fr:journal kind=discovery scope=plan id=p3-docs-currency created=2026-12-16T12:13:40+00:00 phase=3 -->
### p3-docs-currency · discovery · Phase 3 docs: the herdr-core section plus stamps on every page the branch made stale (phase 3)

docs/herdr-control-sessions.md gained a herdr-core section (choosing it, labels, the brief
on the launch line, the draft rule and flags, restart-idle --host, replacement, recovery,
cross-host recovery) and packages/fr-herdr/README.md a herdr-core paragraph. fr docs check
also named fr-dispatch, fr-triage, fr-wave-driver, omp, cli, components and
dispatch-lifecycle for the branch's earlier phases: fr-dispatch, components, fr-wave-driver
and omp were edited (a fourth adapter, the driver restarting no hc session, the renamed
draft flags), the rest stamped. scripts/check-writing-standards.sh against the pinned
blog-craft passes (WRITING STANDARD OK).

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t1 created=2026-12-16T12:13:40+00:00 phase=3 -->
### no-refactor-p3-t1 · discovery · no-refactor-because P3.T1 (phase 3)

a field and flag rename across its readers; the only shape left to clean was the refusal text, which now names --discard-drafts beside its alias

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t2 created=2026-12-16T12:13:40+00:00 phase=3 -->
### no-refactor-p3-t2 · discovery · no-refactor-because P3.T2 (phase 3)

hc_restart's OpenCode line became brief_line, shared by restart and replacement, in the same commit; hc_runner's run argv became run_args for recovery to reuse

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t3 created=2026-12-16T12:13:40+00:00 phase=3 -->
### no-refactor-p3-t3 · discovery · no-refactor-because P3.T3 (phase 3)

recovery reuses Operation's _take, _checkpoint and _pending and hc_runner.run_args/where_for; nothing duplicated remained after green

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p3-t5 created=2026-12-16T12:13:40+00:00 phase=3 -->
### no-refactor-p3-t5 · discovery · no-refactor-because P3.T5 (phase 3)

a scenario and two docs; no code to clean

<!-- fr:journal kind=finding scope=plan id=p3-r1 created=2026-12-16T12:42:19+00:00 phase=3 state=open review_scope=in -->
### p3-r1 · finding [open] (reviewer: in scope) · renaming discard_omp_draft broke loading every persisted recovery Intent (phase 3)

renaming discard_omp_draft broke loading every persisted recovery Intent

<!-- fr:journal kind=finding scope=plan id=p3-r2 created=2026-12-16T12:42:19+00:00 phase=3 state=open review_scope=in -->
### p3-r2 · finding [open] (reviewer: in scope) · cross-host repair line lacked --to and a crash after the move made repair write a duplicate success (phase 3)

cross-host repair line lacked --to and a crash after the move made repair write a duplicate success

<!-- fr:journal kind=finding scope=plan id=p3-r3 created=2026-12-16T12:42:19+00:00 phase=3 state=open review_scope=in -->
### p3-r3 · finding [open] (reviewer: in scope) · hc recovery labelled where from the caller's space, dropping the group (phase 3)

hc recovery labelled where from the caller's space, dropping the group

<!-- fr:journal kind=finding scope=plan id=p3-r4 created=2026-12-16T12:42:19+00:00 phase=3 state=open review_scope=in -->
### p3-r4 · finding [open] (reviewer: in scope) · docs contradicted themselves about hc send (phase 3)

docs contradicted themselves about hc send

<!-- fr:journal kind=finding scope=plan id=p3-r5 created=2026-12-16T12:42:19+00:00 phase=3 state=open review_scope=in -->
### p3-r5 · finding [open] (reviewer: in scope) · classic_source accepted a stale descriptor not tied to the current dispatch (phase 3)

classic_source accepted a stale descriptor not tied to the current dispatch

<!-- fr:journal kind=finding scope=plan id=p3-r6 created=2026-12-16T12:42:19+00:00 phase=3 state=open review_scope=in -->
### p3-r6 · finding [open] (reviewer: in scope) · the move's DispatchEvent reset hand-back budget, held conflict and dispatch age (phase 3)

the move's DispatchEvent reset hand-back budget, held conflict and dispatch age

<!-- fr:journal kind=review scope=plan id=review-phase-3 created=2026-12-16T12:42:19+00:00 phase=3 -->
### review-phase-3 · review · phase 3 review: 6 in scope, all fixed (phase 3)

Independent reviewer over f77a0f762b..87a2f4918c against R7, R9-R11, R14. Six in-scope findings fixed with tests (4f438edfe4..08fce617a3); 4e37dbd859 also fixed the herdr-restart-idle scenario's stale refusal text. Scenarios -k herdr: 12 passed; fr docs check: 36 current.

<!-- fr:journal kind=finding scope=plan id=p3-r1-resolved created=2026-12-16T12:42:19+00:00 phase=3 state=fixed resolves=p3-r1 -->
### p3-r1-resolved · finding [fixed] · resolves p3-r1: renaming discard_omp_draft broke loading every persisted recovery Intent (phase 3)

4f438edfe4: Intent maps the old key (both keys with different values refused); tests/unit/test_herdr_intent_compat.py (classic and hc stores, pending, keep_history, restart_admission).

<!-- fr:journal kind=finding scope=plan id=p3-r2-resolved created=2026-12-16T12:42:19+00:00 phase=3 state=fixed resolves=p3-r2 -->
### p3-r2-resolved · finding [fixed] · resolves p3-r2: cross-host repair line lacked --to and a crash after the move made repair write a duplicate success (phase 3)

549c32f2ea: repair_line and refusal name --to <runner>; replace_runner.continued_move takes the committed success; test_a_move_whose_activation_failed_is_repaired_with_one_success_event, test_a_failed_move_prints_a_repair_line_that_names_the_new_runner.

<!-- fr:journal kind=finding scope=plan id=p3-r3-resolved created=2026-12-16T12:42:19+00:00 phase=3 state=fixed resolves=p3-r3 -->
### p3-r3-resolved · finding [fixed] · resolves p3-r3: hc recovery labelled where from the caller's space, dropping the group (phase 3)

8b7415e55d: the group is read from the finished source's where label; a removed source falls back to the caller's space, documented; two tests in test_hc_replacement.py.

<!-- fr:journal kind=finding scope=plan id=p3-r4-resolved created=2026-12-16T12:42:19+00:00 phase=3 state=fixed resolves=p3-r4 -->
### p3-r4-resolved · finding [fixed] · resolves p3-r4: docs contradicted themselves about hc send (phase 3)

f9ebd7eb6a: both pages say the brief is part of the launch command sent once to a fresh shell, never hc-sent to a running harness.

<!-- fr:journal kind=finding scope=plan id=p3-r5-resolved created=2026-12-16T12:42:19+00:00 phase=3 state=fixed resolves=p3-r5 -->
### p3-r5-resolved · finding [fixed] · resolves p3-r5: classic_source accepted a stale descriptor not tied to the current dispatch (phase 3)

f384ac0d4f, e1664f7543: ReplacementRequest carries dispatched_at and replaced_sessions; older opencode/omp descriptors and unreplaced Claude descriptors are no source; three tests.

<!-- fr:journal kind=finding scope=plan id=p3-r6-resolved created=2026-12-16T12:42:19+00:00 phase=3 state=fixed resolves=p3-r6 -->
### p3-r6-resolved · finding [fixed] · resolves p3-r6: the move's DispatchEvent reset hand-back budget, held conflict and dispatch age (phase 3)

063483b497, 08fce617a3: a move's dispatch continues the batch's dispatch (handbacks_since, held_conflict, idle age, running mark, and the batch's PR lookup); tests/unit/test_triage_move_continuation.py (7 tests); docs say what carries over.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r1 · finding [open] (reviewer: in scope) · host rule read as choosing the runner; it picks the host only for restart-idle, adopt --list and the classic refusal

host rule read as choosing the runner; it picks the host only for restart-idle, adopt --list and the classic refusal

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r2 · finding [open] (reviewer: in scope) · tldr named classic herdr only

tldr named classic herdr only

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-docs-accuracy-r3 · finding [open] (reviewer: in scope) · shape file left out changed docs and modules

shape file left out changed docs and modules

<!-- fr:journal kind=finding scope=plan id=l-errors-r1 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-errors-r1 · finding [open] (reviewer: in scope) · dispatch cleanup hid a terminal it could not remove

dispatch cleanup hid a terminal it could not remove

<!-- fr:journal kind=finding scope=plan id=l-errors-r2 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-errors-r2 · finding [open] (reviewer: in scope) · hc run outside cleanup: timeout left a labelled terminal, non-JSON reply a bare KeyError

hc run outside cleanup: timeout left a labelled terminal, non-JSON reply a bare KeyError

<!-- fr:journal kind=finding scope=plan id=l-errors-r3 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-errors-r3 · finding [open] (reviewer: in scope) · restart wrote prepared before no-key refusals and nothing could repair it

restart wrote prepared before no-key refusals and nothing could repair it

<!-- fr:journal kind=finding scope=plan id=l-errors-r4 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-errors-r4 · finding [open] (reviewer: in scope) · restart_idle collapsed unreadable and pending terminals into a count

restart_idle collapsed unreadable and pending terminals into a count

<!-- fr:journal kind=finding scope=plan id=l-errors-r5 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-errors-r5 · finding [open] (reviewer: in scope) · a failed chunk left a half-typed line

a failed chunk left a half-typed line

<!-- fr:journal kind=finding scope=plan id=l-errors-r6 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-errors-r6 · finding [open] (reviewer: in scope) · HcError dropped hc's hint

HcError dropped hc's hint

<!-- fr:journal kind=finding scope=plan id=l-errors-r7 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-errors-r7 · finding [open] (reviewer: in scope) · unreadable classic descriptors read as absent and offered --source-gone

unreadable classic descriptors read as absent and offered --source-gone

<!-- fr:journal kind=finding scope=plan id=l-errors-r8 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-errors-r8 · finding [open] (reviewer: in scope) · where_for swallowed errors reading the caller's terminal

where_for swallowed errors reading the caller's terminal

<!-- fr:journal kind=finding scope=plan id=l-security-r1 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-security-r1 · finding [open] (reviewer: in scope) · dispatch and recovery typed the brief into the shell, keeping it in shell history

dispatch and recovery typed the brief into the shell, keeping it in shell history

<!-- fr:journal kind=finding scope=plan id=l-security-r2 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-security-r2 · finding [open] (reviewer: in scope) · a TAB in a typed brief triggers completion

a TAB in a typed brief triggers completion

<!-- fr:journal kind=finding scope=plan id=l-tests-r1 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-tests-r1 · finding [open] (reviewer: in scope) · session-id half of harness_in_foreground untested

session-id half of harness_in_foreground untested

<!-- fr:journal kind=finding scope=plan id=l-tests-r2 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-tests-r2 · finding [open] (reviewer: in scope) · omp session folder computed by the code under test

omp session folder computed by the code under test

<!-- fr:journal kind=finding scope=plan id=l-tests-r3 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-tests-r3 · finding [open] (reviewer: in scope) · session-file check only in restart

session-file check only in restart

<!-- fr:journal kind=finding scope=plan id=l-tests-r4 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-tests-r4 · finding [open] (reviewer: in scope) · dispatch quoting never through a real shell

dispatch quoting never through a real shell

<!-- fr:journal kind=finding scope=plan id=l-tests-r5 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-tests-r5 · finding [open] (reviewer: in scope) · only Claude captures replayed

only Claude captures replayed

<!-- fr:journal kind=finding scope=plan id=l-tests-r6 created=2026-12-16T13:12:06+00:00 state=open review_scope=in -->
### l-tests-r6 · finding [open] (reviewer: in scope) · _run_hc timeout and non-JSON paths untested

_run_hc timeout and non-JSON paths untested

<!-- fr:journal kind=review scope=plan id=lens-review-1 created=2026-12-16T13:12:06+00:00 -->
### lens-review-1 · review · lens review: docs-accuracy 3, errors 8, security 2, tests 6; all in scope, all fixed

One reviewer per lens over 4a2ea23e1e..HEAD. All 19 findings fixed with tests (9fd8f6b665..b5466cd9d8). Scenarios -k herdr: 12 passed; fr docs check: 36 current; fast tier 1872 passed.

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r1-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-docs-accuracy-r1 -->
### l-docs-accuracy-r1-resolved · finding [fixed] · resolves l-docs-accuracy-r1: host rule read as choosing the runner; it picks the host only for restart-idle, adopt --list and the classic refusal

83822344c0: both pages say dispatch and drive use launch.runner or --to

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r2-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-docs-accuracy-r2 -->
### l-docs-accuracy-r2-resolved · finding [fixed] · resolves l-docs-accuracy-r2: tldr named classic herdr only

83822344c0: tldr names herdr-core (hc) and the herdr-core runner

<!-- fr:journal kind=finding scope=plan id=l-docs-accuracy-r3-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-docs-accuracy-r3 -->
### l-docs-accuracy-r3-resolved · finding [fixed] · resolves l-docs-accuracy-r3: shape file left out changed docs and modules

fr worktree a11c773fb2 and this commit: the shape names every changed doc and module

<!-- fr:journal kind=finding scope=plan id=l-errors-r1-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-errors-r1 -->
### l-errors-r1-resolved · finding [fixed] · resolves l-errors-r1: dispatch cleanup hid a terminal it could not remove

183f7a23cf: each refused cleanup step is a note naming address, fr_item and hc kill/rm; test_a_cleanup_failure_is_attached_to_the_error_with_the_hand_commands

<!-- fr:journal kind=finding scope=plan id=l-errors-r2-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-errors-r2 -->
### l-errors-r2-resolved · finding [fixed] · resolves l-errors-r2: hc run outside cleanup: timeout left a labelled terminal, non-JSON reply a bare KeyError

183f7a23cf: _open finds and removes the labelled terminal or raises naming the reply; test_a_failed_or_unreadable_hc_run_removes_the_terminal_it_opened

<!-- fr:journal kind=finding scope=plan id=l-errors-r3-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-errors-r3 -->
### l-errors-r3-resolved · finding [fixed] · resolves l-errors-r3: restart wrote prepared before no-key refusals and nothing could repair it

0b43dcab71: a refusal before any key restores active; after a key `fr-herdr repair <address>` (named in the failure, the replace refusal and the docs); four repair tests in test_hc_restart.py

<!-- fr:journal kind=finding scope=plan id=l-errors-r4-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-errors-r4 -->
### l-errors-r4-resolved · finding [fixed] · resolves l-errors-r4: restart_idle collapsed unreadable and pending terminals into a count

0b43dcab71: reported in RestartSummary.failed with address and reason, hc ls failure caught; two tests

<!-- fr:journal kind=finding scope=plan id=l-errors-r5-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-errors-r5 -->
### l-errors-r5-resolved · finding [fixed] · resolves l-errors-r5: a failed chunk left a half-typed line

0b43dcab71: ctrl+u when the shell is in front, and the error says a partial line may remain; test parametrized

<!-- fr:journal kind=finding scope=plan id=l-errors-r6-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-errors-r6 -->
### l-errors-r6-resolved · finding [fixed] · resolves l-errors-r6: HcError dropped hc's hint

9fd8f6b665: HcError.hint appended; test_run_hc_keeps_the_envelopes_hint

<!-- fr:journal kind=finding scope=plan id=l-errors-r7-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-errors-r7 -->
### l-errors-r7-resolved · finding [fixed] · resolves l-errors-r7: unreadable classic descriptors read as absent and offered --source-gone

559b168951: refuses naming the files; two tests

<!-- fr:journal kind=finding scope=plan id=l-errors-r8-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-errors-r8 -->
### l-errors-r8-resolved · finding [fixed] · resolves l-errors-r8: where_for swallowed errors reading the caller's terminal

183f7a23cf: non-not_found errors propagate, not_found warns; two tests

<!-- fr:journal kind=finding scope=plan id=l-security-r1-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-security-r1 -->
### l-security-r1-resolved · finding [fixed] · resolves l-security-r1: dispatch and recovery typed the brief into the shell, keeping it in shell history

183f7a23cf, 83822344c0, b5466cd9d8: 0600 brief file read by `p=$(<file)`, removed once the turn starts and in finally; three tests

<!-- fr:journal kind=finding scope=plan id=l-security-r2-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-security-r2 -->
### l-security-r2-resolved · finding [fixed] · resolves l-security-r2: a TAB in a typed brief triggers completion

183f7a23cf: the brief is no longer typed; test_the_brief_arrives_byte_for_byte_through_a_real_shell sends TAB and newline

<!-- fr:journal kind=finding scope=plan id=l-tests-r1-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-tests-r1 -->
### l-tests-r1-resolved · finding [fixed] · resolves l-tests-r1: session-id half of harness_in_foreground untested

183f7a23cf: tests on the real captures, dispatch with another session in front gives no handle; recovery holds at submission-uncertain for --repair by design

<!-- fr:journal kind=finding scope=plan id=l-tests-r2-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-tests-r2 -->
### l-tests-r2-resolved · finding [fixed] · resolves l-tests-r2: omp session folder computed by the code under test

64f73f4f80: pinned to hc-d8's literal folders; the omp 19.6.1 fixtures used --session-dir, so no contradiction

<!-- fr:journal kind=finding scope=plan id=l-tests-r3-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-tests-r3 -->
### l-tests-r3-resolved · finding [fixed] · resolves l-tests-r3: session-file check only in restart

183f7a23cf: in-place inspect refuses before any key; Claude recovery starts fresh, omp refused; recover scenario creates transcripts; three tests

<!-- fr:journal kind=finding scope=plan id=l-tests-r4-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-tests-r4 -->
### l-tests-r4-resolved · finding [fixed] · resolves l-tests-r4: dispatch quoting never through a real shell

183f7a23cf: FakeHc runs fresh-shell lines through zsh -f and bash, parametrized over harnesses

<!-- fr:journal kind=finding scope=plan id=l-tests-r5-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-tests-r5 -->
### l-tests-r5-resolved · finding [fixed] · resolves l-tests-r5: only Claude captures replayed

64f73f4f80: status/message parametrized over omp and OpenCode, claude-resumed used, scenario stub per harness with an OpenCode dispatch; unused capture dropped

<!-- fr:journal kind=finding scope=plan id=l-tests-r6-resolved created=2026-12-16T13:12:06+00:00 state=fixed resolves=l-tests-r6 -->
### l-tests-r6-resolved · finding [fixed] · resolves l-tests-r6: _run_hc timeout and non-JSON paths untested

9fd8f6b665: three tests in test_hc_seam.py

<!-- fr:journal kind=finding scope=plan id=t8-r1 created=2026-12-16T14:14:20+00:00 state=open review_scope=in -->
### t8-r1 · finding [open] (reviewer: in scope) · hc_runner._open: on a failed hc run (e.g. --name taken by the item's live terminal) cleanup kills and removes the batch's working session; only remove a terminal this call created

Operator's independent adversarial review of #2059 at fbc543f2eb (relayed from t8). hc_runner._open: on a failed hc run (e.g. --name taken by the item's live terminal) cleanup kills and removes the batch's working session; only remove a terminal this call created

<!-- fr:journal kind=finding scope=plan id=t8-r2 created=2026-12-16T14:15:22+00:00 state=open review_scope=in -->
### t8-r2 · finding [open] (reviewer: in scope) · non-JSON hc output and a missing state read as absent, so find_terminal sees none and the driver starts a second session; only explicit not_found/finished mean absent

Operator's independent adversarial review of #2059 at fbc543f2eb (relayed from t8). non-JSON hc output and a missing state read as absent, so find_terminal sees none and the driver starts a second session; only explicit not_found/finished mean absent

<!-- fr:journal kind=finding scope=plan id=t8-r3 created=2026-12-16T14:16:57+00:00 state=open review_scope=in -->
### t8-r3 · finding [open] (reviewer: in scope) · dispatch and Recovery.execute send a bash/zsh-only line without checking the new terminal's shell; a recovery refused there must not stay at submission-started

Operator's independent adversarial review of #2059 at fbc543f2eb (relayed from t8). dispatch and Recovery.execute send a bash/zsh-only line without checking the new terminal's shell; a recovery refused there must not stay at submission-started

<!-- fr:journal kind=finding scope=plan id=t8-r4 created=2026-12-16T14:18:25+00:00 state=open review_scope=in -->
### t8-r4 · finding [open] (reviewer: in scope) · Recovery._absent takes a finished source and later hc rm's it without checking labels.fr_item == item

Operator's independent adversarial review of #2059 at fbc543f2eb (relayed from t8). Recovery._absent takes a finished source and later hc rm's it without checking labels.fr_item == item

<!-- fr:journal kind=finding scope=plan id=t8-r5 created=2026-12-16T14:19:47+00:00 state=open review_scope=in -->
### t8-r5 · finding [open] (reviewer: in scope) · the brief also sits in the hc descriptor (0644) and in the harness argv; store it privately or not at all, say exactly what is private in the docs, refuse an oversized brief by name

Operator's independent adversarial review of #2059 at fbc543f2eb (relayed from t8). the brief also sits in the hc descriptor (0644) and in the harness argv; store it privately or not at all, say exactly what is private in the docs, refuse an oversized brief by name

<!-- fr:journal kind=finding scope=plan id=t8-r6 created=2026-12-16T14:21:43+00:00 state=open review_scope=in -->
### t8-r6 · finding [open] (reviewer: in scope) · an in-place dispatch that fails after the submission-started save leaves an orphaned descriptor

Operator's independent adversarial review of #2059 at fbc543f2eb (relayed from t8). an in-place dispatch that fails after the submission-started save leaves an orphaned descriptor

<!-- fr:journal kind=finding scope=plan id=t8-r7 created=2026-12-16T14:23:53+00:00 state=open review_scope=in -->
### t8-r7 · finding [open] (reviewer: in scope) · close() should treat finished/not_found during kill/rm as already closed, not raise

Operator's independent adversarial review of #2059 at fbc543f2eb (relayed from t8). close() should treat finished/not_found during kill/rm as already closed, not raise

<!-- fr:journal kind=finding scope=plan id=ci-zsh created=2026-12-16T14:26:08+00:00 state=open review_scope=in -->
### ci-zsh · finding [open] (reviewer: in scope) · tests and the herdr-core scenario stub start zsh unconditionally; CI's runners have none, so 159 tests failed there

Operator's independent adversarial review of #2059 at fbc543f2eb (relayed from t8). tests and the herdr-core scenario stub start zsh unconditionally; CI's runners have none, so 159 tests failed there

<!-- fr:journal kind=finding scope=plan id=ci-zsh-resolved created=2026-12-16T14:50:44+00:00 state=fixed resolves=ci-zsh -->
### ci-zsh-resolved · finding [fixed] · resolves ci-zsh: tests and the herdr-core scenario stub start zsh unconditionally; CI's runners have none, so 159 tests failed there

df0d15e989: tests/unit/hc_shells.py; zsh cases skip without zsh, FakeHc, World and the scenario stub fall back to a real bash; scenarios pass with and without zsh

<!-- fr:journal kind=finding scope=plan id=t8-r1-resolved created=2026-12-16T14:51:12+00:00 state=fixed resolves=t8-r1 -->
### t8-r1-resolved · finding [fixed] · resolves t8-r1: hc_runner._open: on a failed hc run (e.g. --name taken by the item's live terminal) cleanup kills and removes the batch's working session; only remove a terminal this call created

58881c5c5b: _open removes nothing on name_taken and only a terminal created at or after the call; FakeHc keeps live names unique (live capture error-name-taken.json); test_hc_refusing_a_taken_name_removes_nothing, test_a_failed_hc_run_never_removes_a_terminal_older_than_the_call

<!-- fr:journal kind=finding scope=plan id=t8-r2-resolved created=2026-12-16T14:51:35+00:00 state=fixed resolves=t8-r2 -->
### t8-r2-resolved · finding [fixed] · resolves t8-r2: non-JSON hc output and a missing state read as absent, so find_terminal sees none and the driver starts a second session; only explicit not_found/finished mean absent

e21b336896: non-JSON output raises HcError(unreadable); _hc.terminals() for every hc ls; only no terminal or finished reads absent, a missing or unknown state reads unknown and counts as existing; four tests

<!-- fr:journal kind=finding scope=plan id=t8-r3-resolved created=2026-12-16T14:51:57+00:00 state=fixed resolves=t8-r3 -->
### t8-r3-resolved · finding [fixed] · resolves t8-r3: dispatch and Recovery.execute send a bash/zsh-only line without checking the new terminal's shell; a recovery refused there must not stay at submission-started

7ab2ffbd7d: hc_session.wrong_shell; dispatch refuses before any descriptor or send and removes the terminal; recovery refuses before any checkpoint moves and --repair aborts it; tests for fish and sh

<!-- fr:journal kind=finding scope=plan id=t8-r4-resolved created=2026-12-16T14:52:22+00:00 state=fixed resolves=t8-r4 -->
### t8-r4-resolved · finding [fixed] · resolves t8-r4: Recovery._absent takes a finished source and later hc rm's it without checking labels.fr_item == item

8fd673489b: Recovery._absent refuses a finished source labelled another item and never hc rm's one whose labels hc does not show; three tests

<!-- fr:journal kind=finding scope=plan id=t8-r5-resolved created=2026-12-16T14:52:49+00:00 state=fixed resolves=t8-r5 -->
### t8-r5-resolved · finding [fixed] · resolves t8-r5: the brief also sits in the hc descriptor (0644) and in the harness argv; store it privately or not at all, say exactly what is private in the docs, refuse an oversized brief by name

727090e5e0: the descriptor is read back (pickup, handback, recovery), so it is written 0600 in a 0700 directory; a brief over 131072 bytes with its NUL is refused by name before any terminal; docs say what is private and what argv exposes; two tests

<!-- fr:journal kind=finding scope=plan id=t8-r6-resolved created=2026-12-16T14:53:18+00:00 state=fixed resolves=t8-r6 -->
### t8-r6-resolved · finding [fixed] · resolves t8-r6: an in-place dispatch that fails after the submission-started save leaves an orphaned descriptor

b2095195bd: a dispatch that fails after the launch deletes its descriptor once the terminal stopped, else keeps it and names fr-herdr repair; tests per harness

<!-- fr:journal kind=finding scope=plan id=t8-r7-resolved created=2026-12-16T14:53:51+00:00 state=fixed resolves=t8-r7 -->
### t8-r7-resolved · finding [fixed] · resolves t8-r7: close() should treat finished/not_found during kill/rm as already closed, not raise

8b36cb8394: close() treats finished or not_found from kill or rm as closed; an unknown state raises and kills nothing; tests

<!-- fr:journal kind=finding scope=plan id=p1-r14-resolved-2 created=2026-12-16T15:37:50+00:00 phase=1 state=open resolves=p1-r14 tracked_by=https://github.com/derio-net/super-fr/issues/2065 -->
### p1-r14-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2065] · resolves p1-r14: a failed dispatch leaves a stale prepared descriptor (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2065.

<!-- fr:journal kind=finding scope=plan id=p1-r15-resolved-2 created=2026-12-16T15:37:50+00:00 phase=1 state=open resolves=p1-r15 tracked_by=https://github.com/derio-net/super-fr/issues/2066 -->
### p1-r15-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2066] · resolves p1-r15: Test Plan 9's restart-idle half untested in phase 1 (phase 1)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2066.

<!-- fr:journal kind=finding scope=plan id=p2-r7-resolved-2 created=2026-12-16T15:37:50+00:00 phase=2 state=open resolves=p2-r7 tracked_by=https://github.com/derio-net/super-fr/issues/2067 -->
### p2-r7-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2067] · resolves p2-r7: interactive aliases/functions named claude/opencode/omp change the eval'd argv (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2067.

<!-- fr:journal kind=finding scope=plan id=p2-r8-resolved-2 created=2026-12-16T15:37:50+00:00 phase=2 state=open resolves=p2-r8 tracked_by=https://github.com/derio-net/super-fr/issues/2068 -->
### p2-r8-resolved-2 · finding [deferred → https://github.com/derio-net/super-fr/issues/2068] · resolves p2-r8: R8's --prompt "$p" puts the OpenCode brief in its process argv (phase 2)

Filed at deliver as https://github.com/derio-net/super-fr/issues/2068.
