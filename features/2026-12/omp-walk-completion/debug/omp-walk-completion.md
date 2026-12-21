<!-- fr:journal-schema=6 -->
# Journal: 2026-12-omp-walk-completion--omp-walk-completion

<!-- fr:journal kind=repro scope=debug id=repro-1 created=2026-12-21T13:56:00+00:00 -->
### repro-1 · repro · A non-PTY omp bash call longer than 60 s never forms a run window, so its walk log is refused

#2155: a candidate walk (~110 s CLI) passed install, smoke and every row, yet `fr run resolve` refused `walk=` with "no command of yours ran it".

Reproduced on omp 19.8.6 in this session with a harmless `sleep 66; echo shape-probe-done` bash call (non-PTY). The session JSONL holds, for one toolCallId:
1. `custom/tool_execution_start` (data.toolCallId, toolName bash, startedAt, args.command);
2. at +60 s a `message/toolResult` (toolName bash, isError false) whose `details.async = {state: running, jobId, type: bash}` and whose `details.trace` has NO `status` — the launch acknowledgement;
3. at command end a `custom/job_result` with data.toolCallId and toolName equal to the call's, `data.result.details.async = {state: completed, jobId (same), type: bash}`, `data.result.details.trace.status = 0` (integer) and a later top-level ISO `timestamp`.

`fr.run.omp_store.OmpFile.tool_items` builds the bash ToolItem from (2) only: `_item` reads its trace (no status -> exit_code None) and `ended` = the ack's timestamp. `observed._call_windows` drops every call whose exit_code is not 0, so a long walk yields no window: `walk_provenance` says "no command of yours ran it". The same holds for `tests=` (`wrote_windows`).

<!-- fr:journal kind=root-cause scope=debug id=rc-1 created=2026-12-21T13:56:22+00:00 -->
### rc-1 · root-cause · omp_store builds a backgrounded bash call from its launch acknowledgement and never joins its job_result

`OmpFile.tool_items` pairs each toolCall with the last `toolResult` of its id (`_results`) and `_item` reads exit status and end time from that result alone. For a non-PTY bash call omp backgrounds after 60 s, that result is the acknowledgement (`details.async.state: running`, no `trace.status`), so the item has `exit_code=None` and `ended` = acknowledgement time; the command's real end (`custom/job_result`, same toolCallId, toolName and async.jobId, `state: completed`, integer `trace.status`) is read only for `task` children (`_job_statuses`). The observed gate rightly requires an explicit 0 and a log mtime inside the call window, so every long walk or suite is refused. Foreground PTY results carry no `trace.status` at all and must stay uncredited (separate concern).

<!-- fr:journal kind=finding scope=debug id=fix-1 created=2026-12-21T14:02:58+00:00 state=fixed -->
### fix-1 · finding [fixed] · omp_store joins a backgrounded bash acknowledgement to its own proven job_result

Commit 5064f4c752. `OmpFile.tool_items` sends a `bash` call whose `toolResult` carries `details.async` to `_joined`, which ends it at its `job_result` only when: the ack is not an error, `async.state: running`, non-empty `jobId`, `type: bash`; exactly one `job_result` names the call id, later in the file, same `toolName`, `jobId` and `type`, `async.state: completed`, not an error, integer non-boolean `trace.status`; start <= ack <= completion, all readable aware stamps. Anything else stays `running` (no end, no exit), so nothing credits it. Foreground `_item`, PTY (no status) and `task` dispatch handling unchanged; `observed` (explicit 0, log inside window, command allowlist, unit opening) untouched.

Failing test first: `tests/unit/test_run_observed_omp_async.py` over a captured omp 19.8.6 fixture (`tests/fixtures/omp/sessions/async-bash.jsonl`, redacted): 6 tests failed on f71445081's `omp_store.py` (the window/accept tests), all 34 pass with the fix — incl. 26 fail-closed controls (ids, tool, type, states, status absent/string/bool/float/nonzero, error results, duplicates, order, timing), a status-less PTY walk refused, and a `job_result` in another session file not crediting the main session.

<!-- fr:journal kind=discovery scope=debug id=live-1 created=2026-12-21T14:05:26+00:00 -->
### live-1 · discovery · Live: a real 66 s non-PTY omp walk is refused by f71445081's reader and witnessed by the fix

Disposable fixture: a scratch git repo under /tmp (the shape of `tests.unit.test_verification_walk._repo`: fake `.fr/candidate-install`, `strategy: candidate` spec, one row whose scenario runs `sleep 65`, run `fr2155-live-walk`), no remote, nothing installed globally. Unit opened 14:03:32Z; this omp 19.8.6 session (non-PTY bash) ran exactly `cd <fixture> && fr verification walk --run fr2155-live-walk --model anthropic/claude-opus-5-5`: install, smoke, row ok, 66.65 s, log `20261221T140441Z.log` (mtime 14:04:41.828Z).

Native reader over this session file, `verify_walk` (deliver's walk witness) on that log:
- f71445081 `fr/run`: the call ended 14:04:35.298Z (the ack), exit None; `orchestrator_ran_since` -> `[]`; refused "no command of yours ran it" (the #2155 symptom).
- fix 5064f4c752: began 14:03:35.277Z, ended 14:04:41.926Z (its job_result), exit 0; one window; the log mtime lies after the ack and before the completion; witness `20261221T140441Z.log@ed5e19a9c6ae`.
The ack had `async.state: running` and no `trace.status`. No evidence or transcript was edited; only windows, stamps and verdicts were printed.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-21T14:09:54+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · async-bash.jsonl fixture leaks the operator's home path/username base64-encoded in trace.units[].syntax on lines 3-4, contrary to the README's redaction claim

Reviewer Review2155: the readable script/command fields were rewritten to /opt/fr but the raw parse buffer `trace.units[].syntax` of the acknowledgement and the job_result still decodes to the unredacted pin path. No test reads `syntax`.

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-21T14:11:35+00:00 -->
### review-1 · review · Independent review (Review2155, anthropic/claude-opus-5-5) of the #2155 fix: one in-scope finding (d-r1)

Reviewer Review2155 read the diff of the fix against f71445081f and its consumers
(observed.py `_calls`/`_call_windows`/`walks_run`, evidence/walk.py `walk_provenance`,
telemetry `orchestrator_ran_since`/`orchestrator_wrote_since`, usage/readers/omp.py) and ran
test_run_observed_omp_async/omp/omp_ask, test_usage_omp and test_run_evidence_walk (220 passed).
Join and every fail-closed branch confirmed; no way found for an unproven end, another call or
another session to be credited; foreground, ask, task/dispatch and usage unaffected; walk
allowlist, explicit-zero, slack and unit-opened checks intact.
Raised d-r1 (in): the fixture leaked the operator's home path base64-encoded in
trace.units[].syntax.

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-21T14:11:35+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: async-bash.jsonl fixture leaks the operator's home path/username base64-encoded in trace.units[].syntax on lines 3-4, contrary to the README's redaction claim

The extractor now drops every `trace.units[].syntax` (omp's raw parse buffer) and asserts that no
quoted base64 string decodes to a host path; the fixture was regenerated from the same captured
records and the README row says what was dropped. The leaking commit was never pushed: the branch
was re-committed from f71445081f (fix 659e5b61f1, docs 184906f07d; omp_store.py and the tests are
byte-identical to 5064f4c752), and `git log -p f71445081f..HEAD` holds no host path or `syntax`
key. The touched omp/walk tests pass (268 passed).
