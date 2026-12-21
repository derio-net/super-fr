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
