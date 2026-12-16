<!-- fr:journal-schema=5 -->
# Journal: 2026-12-herdr-core-runner

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-16T09:50:50+00:00 input=true -->
### brief · discovery · The operator's brief, verbatim, and issue

Goal as typed (/fr-goal):

Support herdr-core (hc) as a batch session runner: derio-net/super-fr#2049 (read it with fr triage issue show derio-net/super-fr#2049). Part of #1934; put a closing keyword only on #2049.

Context:
- The operator runs herdr-core (hc, $HC_TERMINAL_ID) as the session host. The classic herdr server isn't running, so fr-herdr cannot dispatch, restart, replace or recover a batch here.
- The bridge audit rule applies: read fr_dispatch.*, fr_herdr.*, fr_cncd.* and fr_claude_cloud.* end to end before brainstorming (AGENTS.md).
- Run `hc --skill` to learn hc's model. You are running inside herdr-core, so experiments must use terminals you start yourself, and you close them afterwards. Never send to, kill or relabel a terminal you did not start.

Constraints:
- The wave driver and merge queue stay stopped: no fr triage queue add, no fr triage batch drive, and no fr triage batch merge against super-fr's scope.
- No fr ops gate/attest/prove/trust.
- Search only inside the repo and ~/.cache/fr/worktrees/super-fr/.
- Ask your question round through your question tool, so the operator answers it.

Report to t8 with hc send:
- when the question round is waiting for the operator;
- when the draft PR is open.
Never mark it ready and never merge it.

Issue #2049, "Support herdr-core (hc) as a batch session runner" (Part of #1934):

## Problem
The `herdr` runner (`packages/fr-herdr`, entry point `fr.runners: herdr`) drives the original herdr terminal multiplexer. It goes through one subprocess seam, `fr_herdr/_herdr.py` (`_run_herdr`: `herdr workspace|tab|pane|agent …`, JSON replies), plus the `HERDR_ENV`, `HERDR_PANE_ID`, `HERDR_WORKSPACE_ID` and `HERDR_SOCKET_PATH` environment variables. Batch dispatch, `restart-idle`, `batch replace` and `--recover` all depend on it.
The operator now runs herdr-core (CLI `hc`, `$HC_TERMINAL_ID`) as the session host instead. It has a different model: terminals with addresses (`t8`), a parent/child tree, `hc run --bg --name … --cwd …`, `hc send`, `hc wait`, `hc read`, `hc kill`, and `where` labels that place a terminal in a Herdr space and tab. Under herdr-core: the classic herdr server is not running (`herdr workspace list` gives `server_not_running`); `HERDR_ENV` is unset.
So fr cannot dispatch, restart, replace or recover a batch session on this host. #2041's `herdr-omp-live` walk found this.

## Ask
Support herdr-core as a runner backend for `unit="run"` batch work, alongside classic herdr: dispatch: start the harness in a new terminal on the batch's model, and submit the brief; identity and liveness: which terminal holds which item, and whether its agent is idle, working or blocked; restart and model replacement, including omp's draft handling; recovery after a lost terminal.
It must not break the classic `herdr` runner.

## Constraints
- The bridge audit rule applies. Read `fr_dispatch.*`, `fr_herdr.*`, `fr_cncd.*` and `fr_claude_cloud.*` end to end before designing (see AGENTS.md).
- `fr_dispatch.testing`'s run-unit contract is the bar a new backend passes.
- `fr` never imports a runner package, and a runner never imports `fr.triage` (`tests/unit/test_import_direction.py`).
- Decide whether this is a second runner (`fr.runners: herdr-core`) or a backend switch inside `fr-herdr`. The design decides, not this issue.

## Out of scope
- The two omp extension defects that #2041's walk also found. They have their own fix PR.

<!-- fr:journal kind=decision scope=spec id=d-runner-shape created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-runner-shape · decision · A second runner, herdr-core, in the fr-herdr package

Operator (Round 1, question 1): a second entry point `herdr-core` in fr-herdr with a host seam under the shared harness and descriptor code, over a new package or a backend switch inside `herdr`. Recorded runner names keep each handle's host unambiguous.

<!-- fr:journal kind=decision scope=spec id=d-draft-safety created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-draft-safety · decision · Every hc restart or replacement needs an explicit discard-drafts acknowledgement

Operator (Round 1, question 2): always need the flag. The driver's automatic idle restart never touches an hc session; an operator restart or replace refuses without the acknowledgement. Chosen over proving an empty box from hc's reports, and over trusting idle status.

<!-- fr:journal kind=decision scope=spec id=d-harness-depth created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-harness-depth · decision · Full lifecycle for Claude, OpenCode and omp under hc

Operator (Round 1, question 3): all three harnesses get dispatch, status, message, close, adopt, restart, replace and recover. OpenCode readiness is re-grounded on hc's status reports plus a plain-text screen check measured in phase 1.

<!-- fr:journal kind=decision scope=spec id=d-cross-host created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-cross-host · decision · --recover may move a stranded herdr batch onto herdr-core

Operator (Round 1, question 4): yes, via `--recover --to herdr-core` only; in-place replacement never changes runner.

<!-- fr:journal kind=decision scope=spec id=d-placement created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-placement · decision · where label is the batch's group space and the run segment as tab

Operator (Round 1, question 5): space = the batch's group, else the driver terminal's own space; tab = the batch's run segment. fr keeps its own fr_item label for identity.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-verification · decision · candidate strategy plus a client-live herdr-core-live walk before merge

Operator (Round 1, question 6): candidate scenarios with a stub hc, one client-live row walked by the operator on a real hc before merge; no post-merge gate holds the close-out.

<!-- fr:journal kind=decision scope=spec id=d-shell-hosted created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-shell-hosted · decision · Batch terminals host the harness in a login shell (author's call)

Author's call, recorded in the spec's Approaches: the harness runs inside the terminal's login shell so restart and replacement keep the address, and 'back at the shell' is foreground.pid == the terminal's pid. Phase 1 measures that a shell-hosted harness still reports status to hc; if not, the run stops as a spec defect.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-16T09:50:50+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Every hc call can fail mid-sequence; checkpoints and cleanup must leave no labelled terminal or half-written descriptor behind

<!-- fr:journal kind=finding scope=spec id=s1 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s1 · finding [open] (reviewer: in scope) · Cross-host recovery cannot reach classic herdr's stores on an hc host, and server_not_running does not identify the batch's server

managed.server_identity raises without HERDR_SOCKET_PATH (managed.py:68-72); recovery.Operation needs the classic intent store, source lock, source descriptor and HERDR_WORKSPACE_ID (recovery.py:99-212); herdr with no socket answers only for the default server.

<!-- fr:journal kind=finding scope=spec id=s2 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s2 · finding [open] (reviewer: in scope) · The current-runner rule misses most last_dispatch readers and contradicts the in-place rule

original = last DispatchEvent (triage_batch_cmd.py:1306); status/close/idle reads group by dispatch.runner (wave_driver_reads.py:506,567); 30 last_dispatch call sites.

<!-- fr:journal kind=finding scope=spec id=s3 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s3 · finding [open] (reviewer: in scope) · Design confirms 'the recorded session' but hc reports no session id

Classic confirmation reads herdr's agent_session (recovery.py:344-376, replacement.py:86, restart.py:640).

<!-- fr:journal kind=finding scope=spec id=s4 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s4 · finding [open] (reviewer: in scope) · Claude recovery under hc needs the CLI guard relaxed for herdr-core only; 'no Claude descriptor' claim inaccurate

triage_batch_cmd.py:1523 requires --harness opencode|omp; recovery.py:136-142; replacement writes Claude descriptors (replacement.py:109-119).

<!-- fr:journal kind=finding scope=spec id=s5 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s5 · finding [open] (reviewer: in scope) · The replace discard-drafts flag and ReplacementRequest field are not named

Today --discard-omp-draft (triage_batch_cmd.py:1514) and ReplacementRequest.discard_omp_draft (protocols.py:295-297).

<!-- fr:journal kind=finding scope=spec id=s6 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s6 · finding [open] (reviewer: in scope) · RestartSummary carries counts only, so the driver cannot report the hc skip reason

protocols.py:209-221; wave_driver_execute.py:392-401.

<!-- fr:journal kind=finding scope=spec id=s7 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s7 · finding [open] (reviewer: in scope) · Clear keys can exit a shell-hosted harness and the exit command then lands in the login shell

Design C restart steps 1-2; re-check the foreground between keystroke steps.

<!-- fr:journal kind=finding scope=spec id=s8 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s8 · finding [open] (reviewer: in scope) · R4's key wording contradicts 'classic key unchanged'; host must be passed explicitly

managed.py:79-80 key sha256(server\0pane); recovery.py:99 intent key.

<!-- fr:journal kind=finding scope=spec id=s9 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s9 · finding [open] (reviewer: in scope) · R10's absence check omits the terminal name R3 needs free; finished source handling

Classic absence also requires no agent with the item's name (recovery.py:82-85).

<!-- fr:journal kind=finding scope=spec id=s10 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s10 · finding [open] (reviewer: in scope) · The R6 status map leaves live-with-no-status and unknown values undefined

SessionStatus six values (protocols.py:144); shell-hosting clears status at the shell.

<!-- fr:journal kind=finding scope=spec id=s11 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s11 · finding [open] (reviewer: in scope) · Test Plan omits R11 readers, R12 and R13; R13 precedence with both environments unspecified

triage_batch_cmd.py:1704 precedence.

<!-- fr:journal kind=finding scope=spec id=s12 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s12 · finding [open] (reviewer: in scope) · R1 and Test Plan 8 say classic is unchanged while R2, R11 and R13 change classic paths

tests/unit/test_fr_herdr_cli.py:126 asserts the refusal R13 replaces.

<!-- fr:journal kind=finding scope=spec id=s13 created=2026-12-16T09:59:19+00:00 state=open review_scope=in -->
### s13 · finding [open] (reviewer: in scope) · Design shape omits README.md, triage readers and the fr-dispatch protocol change; hc_runner mis-tagged R12

Shape vs Design disagreement.

<!-- fr:journal kind=review scope=spec id=spec-review created=2026-12-16T09:59:19+00:00 -->
### spec-review · review · independent spec review: 13 findings, all in scope, all fixed in the spec

Reviewer fr-spec-reviewer checked the spec against the seven recorded decisions and the code (each file:line verified); 13 in-scope findings s1-s13, each fixed in the spec's Requirements, Design, Design shape and Test Plan. It suggested the security and tests lenses.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2026-12-16T09:59:19+00:00 lens=security step=spec-review -->
### lens-security-1 · lens · fr types shell-quoted launch commands (model strings from triage config) into a login shell: a new injection surface

<!-- fr:journal kind=lens scope=spec id=lens-tests-1 created=2026-12-16T09:59:19+00:00 lens=tests step=spec-review -->
### lens-tests-1 · lens · A stub hc replays captures and several identity checks become recorded-not-observed under hc

<!-- fr:journal kind=finding scope=spec id=s1-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s1 -->
### s1-resolved · finding [fixed] · resolves s1: Cross-host recovery cannot reach classic herdr's stores on an hc host, and server_not_running does not identify the batch's server

R11 and Design C: the source server comes from the classic descriptor found by item+pane in the classic cache; absence = that socket gone or server_not_running there; no descriptor needs default server down plus --source-gone; CrossHostRecovery uses the hc intent store and drops HERDR_WORKSPACE_ID and the omp integration check; omp without a session is refused; Test Plan 7.

<!-- fr:journal kind=finding scope=spec id=s2-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s2 -->
### s2-resolved · finding [fixed] · resolves s2: The current-runner rule misses most last_dispatch readers and contradicts the in-place rule

R11: a cross-host success appends a ReplacementEvent then a DispatchEvent (runner herdr-core, new address), as adoption does (batch_adopt.py:459), so every last_dispatch reader follows; R9 and Design C state the in-place rule against last_dispatch; Approaches records why; Test Plan 7 covers the readers.

<!-- fr:journal kind=finding scope=spec id=s3-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s3 -->
### s3-resolved · finding [fixed] · resolves s3: Design confirms 'the recorded session' but hc reports no session id

R4 and Design A 'Session identity': ids are fr's choice, recorded; identity is confirmed from the foreground argv and the harness's session file per harness; these replace omp.session_of/require_integration under hc; phase 1 measures --resume keeping the id and omp's session file location.

<!-- fr:journal kind=finding scope=spec id=s4-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s4 -->
### s4-resolved · finding [fixed] · resolves s4: Claude recovery under hc needs the CLI guard relaxed for herdr-core only; 'no Claude descriptor' claim inaccurate

R10 and Design C: the :1523 guard admits claude only for a herdr-core target; recovery.Operation's guard stays, so classic Claude recovery stays refused (Test Plan 6); the inaccurate descriptor claim is replaced by 'no recorded session id unless an earlier replacement wrote a Claude descriptor'.

<!-- fr:journal kind=finding scope=spec id=s5-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s5 -->
### s5-resolved · finding [fixed] · resolves s5: The replace discard-drafts flag and ReplacementRequest field are not named

R7 and Design C name --discard-drafts on batch replace (alias --discard-omp-draft) and restart-idle (alias --omp-discard-drafts), and rename ReplacementRequest.discard_omp_draft to discard_draft; protocols.py is in the Design shape; Test Plan 5.

<!-- fr:journal kind=finding scope=spec id=s6-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s6 -->
### s6-resolved · finding [fixed] · resolves s6: RestartSummary carries counts only, so the driver cannot report the hc skip reason

R7: RestartSummary gains drafts_unknown (int, default 0, like age_unreadable); fresh_sessions.drafts_unknown_line and the driver report it once per runner; Design shape and Test Plan 4.

<!-- fr:journal kind=finding scope=spec id=s7-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s7 -->
### s7-resolved · finding [fixed] · resolves s7: Clear keys can exit a shell-hosted harness and the exit command then lands in the login shell

R8 and Design C step 2: the foreground is re-read before each keystroke step, a mismatch writes a repair checkpoint and stops, and only the launch command is ever typed at the shell; phase 1 decides the clear keys; Test Plan 4.

<!-- fr:journal kind=finding scope=spec id=s8-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s8 -->
### s8-resolved · finding [fixed] · resolves s8: R4's key wording contradicts 'classic key unchanged'; host must be passed explicitly

R4 and Design A: classic key stays sha256(server\0pane); hc key sha256('hc:<scope>\0<address>'), disjoint; same for the intent key; the host is passed explicitly, never inferred from HC_*; Test Plan 8.

<!-- fr:journal kind=finding scope=spec id=s9-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s9 -->
### s9-resolved · finding [fixed] · resolves s9: R10's absence check omits the terminal name R3 needs free; finished source handling

R10: absence also needs no live terminal with the item's name; a finished source terminal is removed before the new one opens; Test Plan 6.

<!-- fr:journal kind=finding scope=spec id=s10-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s10 -->
### s10-resolved · finding [fixed] · resolves s10: The R6 status map leaves live-with-no-status and unknown values undefined

R6: a live terminal with no status and an unknown status value map to unknown; Test Plan 3.

<!-- fr:journal kind=finding scope=spec id=s11-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s11 -->
### s11-resolved · finding [fixed] · resolves s11: Test Plan omits R11 readers, R12 and R13; R13 precedence with both environments unspecified

R2 defines host_from_env() (HERDR_ENV=1 wins, then HC_TERMINAL_ID) used by R2, R12 and R13; Test Plan 1, 7 and 9 cover the readers, adopt --list and restart-idle.

<!-- fr:journal kind=finding scope=spec id=s12-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s12 -->
### s12-resolved · finding [fixed] · resolves s12: R1 and Test Plan 8 say classic is unchanged while R2, R11 and R13 change classic paths

R1 names the classic changes (R2's text, R11's absence proof, R13's host choice, R7's aliased flag); Test Plan 10 updates only those texts.

<!-- fr:journal kind=finding scope=spec id=s13-resolved created=2026-12-16T09:59:19+00:00 state=fixed resolves=s13 -->
### s13-resolved · finding [fixed] · resolves s13: Design shape omits README.md, triage readers and the fr-dispatch protocol change; hc_runner mis-tagged R12

Design shape adds protocols.py, README.md, host.py, fresh_sessions.py, wave_driver_execute.py and test_fr_herdr_cli.py; hc_runner no longer tagged R12.

<!-- fr:journal kind=decision scope=spec id=exit-baseline created=2026-12-16T09:59:36+00:00 -->
### exit-baseline · decision · exit when spec-review resolved

The exit when spec-review resolved; `fr verification set` and `deliver` compare against it.

```yaml
row_gates:
  herdr-classic-intact: none
  herdr-core-dispatch: none
  herdr-core-docs: none
  herdr-core-draft-guard: none
  herdr-core-live: none
  herdr-core-recover: none
  herdr-core-restart-replace: none
  herdr-core-sessions: none
row_kinds:
  herdr-classic-intact: none
  herdr-core-dispatch: candidate
  herdr-core-docs: none
  herdr-core-draft-guard: candidate
  herdr-core-live: client-live
  herdr-core-recover: candidate
  herdr-core-restart-replace: candidate
  herdr-core-sessions: candidate
run_gate: none
run_kind: candidate
```

<!-- fr:journal kind=decision scope=spec id=phase-split-herdr-core-runner-p2 created=2026-12-16T10:02:01+00:00 -->
### phase-split-herdr-core-runner-p2 · decision · ask: restart under hc behind the discard-drafts acknowledgement (R7, R8, R13) is its own reviewable ask

<!-- fr:journal kind=decision scope=spec id=phase-split-herdr-core-runner-p3 created=2026-12-16T10:02:19+00:00 -->
### phase-split-herdr-core-runner-p3 · decision · ask: replacement, recovery and cross-host recovery under hc (R9-R11) plus the operator docs (R14) are their own reviewable ask

<!-- fr:journal kind=decision scope=spec id=tier-herdr-core-runner-p3 created=2026-12-16T10:02:35+00:00 -->
### tier-herdr-core-runner-p3 · decision · hard: phase 3 changes the replacement and recovery checkpoint paths every replace/recover caller relies on, and adds a cross-host ownership proof

<!-- fr:journal kind=decision scope=spec id=spec-amend-hc-measurements created=2026-12-16T10:43:07+00:00 -->
### spec-amend-hc-measurements · decision · Spec amended after phase 1's measurements: restart exits with exit keys (no clear step), relaunches with hc keys in a $'..' typable form, and keys hc descriptors by core.id

hc-d3: hc send into a shell that has run a harness is wrapped in <hc from=…> and fails to parse, so R8/R9 type with hc keys. hc-d9: hc keys refuses " and _, so arguments holding other characters are typed as $'…' with \xNN escapes, in bash or zsh only. hc-d5: every clear key exits a harness on an empty box, so there is no separate clear step; the acknowledged exit keys discard the draft (OpenCode gets a second ctrl+c only while still foreground). hc-d6: HC_SCOPE differs per terminal; the server identity is hc:<core.id>. Changed: R4, R8, R9, Design A, B, C, Design shape, Test Plan 4.

<!-- fr:journal kind=decision scope=spec id=spec-amend-hc-keys-octal created=2026-12-16T11:33:33+00:00 -->
### spec-amend-hc-keys-octal · decision · R8 amended after hc-d10: hc keys cannot type $ ( ) < > so the relaunch is typed as eval `printf '\NNN…'` of the whole line

Phase 2 measured hc 0.1.23's hc keys: only letters, digits, space and ' , - . / ; = [ \ ] ` type. hc-d9's $ was wrong, so the $'…' words could not be typed; printf's octal form carries every byte. Verified live in bash and zsh, with Claude and OpenCode.

<!-- fr:journal kind=decision scope=spec id=exit-change-1 created=2026-12-16T15:28:53+00:00 -->
### exit-change-1 · decision · exit change: row herdr-core-live -> gate tester

only a real hc shows each harness dispatched, restarted, replaced and recovered; the operator chose client-live for it (question 6)

before: kinds ['candidate', 'client-live', 'none'], gates ['none']
after: kinds ['candidate', 'client-live', 'none'], gates ['tester']

```yaml
answered_by: none
lowered: []
```
