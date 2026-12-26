# Claude Code transcript fixtures — capture note

Captured live 2026-09-20 from two real Claude Code transcript files in this
operator's own `super-fr` project directory (`derio-net/super-fr`, no
third-party repo involved):

- `claude-code-session.jsonl` — 9 records selected from an orchestrator
  session's own `<session-id>.jsonl`
- `claude-code-subagent.jsonl` — 3 records selected from one of its dispatched
  `super-fr:fr-phase-executor` subagents
- `claude-code-subagent.meta.json` — that subagent's companion metadata file,
  captured whole

**Two transcript files, not one.** An earlier draft of this fixture merged all
12 records into a single `.jsonl`. That was wrong and was corrected in the
phase-1 review: no file the harness writes contains both `isSidechain: true`
and `isSidechain: false` records — that is precisely the finding below. A
merged fixture would have been a shape the harness never emits, and a phase-4
parser written against it would pass its tests while reading zero subagent
tokens from every real transcript on disk.

## Where these live on a real machine

```
~/.claude/projects/<cwd-slug>/
    <session-id>.jsonl                                  # the orchestrator stream
    <session-id>/
        subagents/
            agent-<agentId>.jsonl                       # one per dispatched subagent
            agent-<agentId>.meta.json                   # its companion metadata
```

Note the per-session **directory** sitting beside the `<session-id>.jsonl`
file, and that the metadata file is `agent-<agentId>.meta.json` — not a bare
`meta.json`. A glob written from a wrong reading of this finds nothing.

## What was selected

Whole records only, by line index, never edited in shape:

- from the orchestrator stream: `last-prompt` (line 0), two `user` records,
  two `assistant` records carrying `message.usage`, one `system` record
  (`turn_duration`, carrying `cwd`/`gitBranch`/`sessionId`/`version` but no
  usage), the `assistant` record whose `Agent` tool_use `id` matches the
  subagent's metadata `toolUseId`, and the `mode` / `permission-mode` /
  `atis-latch` records — which are **near the end** of the source file (lines
  980–982 of 984), not session-start metadata despite their names;
- from the subagent stream: the dispatch prompt, a `thinking` turn, and the
  final turn (`isSidechain: true` throughout).

## Redaction (per `.claude/rules/third-party-privacy.md`)

The operator's absolute home path was replaced with `/home/user`, and the bare
username wherever it appeared outside that path with `user`. The strings
themselves are deliberately not quoted here, and the companion test asserts the
*property* — that no real macOS home path survives and no unexpected
`/home/<name>` appears — rather than naming them. Naming them in a public
repo's source would reintroduce exactly what the redaction removed, and the
test scans this note too, so even the explanation has to obey the rule.

Two candidate records carrying a **third-party** client path (an `environment`
attachment's `additionalWorkingDirectories`, naming an employer and a client
outside the `derio-net` org) were **excluded from the selection entirely**
rather than redacted in place, since they added nothing the assertions need.

**Method, stated accurately:** each selected record was parsed, redacted and
re-serialized with Python's `json.dumps`. JSON whitespace therefore differs
from the source bytes (the harness emits compact separators); object content
is unchanged, and every record canonicalises equal to its source record. An
earlier version of this note called it a pure substring replacement, which the
artifact itself disproves.

## What the shape turned out to be — findings, not smoothed over

Recorded in the plan journal (`fr journal add --scope plan --phase 1`) as part
of P1.T2; summarized here because it directly contradicts §2 and §5.C of the
spec, and phase 4 depends on the corrected version.

1. **Subagent turns are NOT interleaved in the orchestrator's own session
   file.** Every record in the orchestrator stream carries
   `isSidechain: false` (or omits it); `isSidechain: true` appears only in the
   separate per-agent file. §5.C's B1 ("attributed by walking `parentUuid` back
   to the `Agent` tool_use that started it") assumes one shared stream. The
   real correlation is file-to-file, via the orchestrator's `Agent` tool_use
   `id` matching the subagent's `agent-<agentId>.meta.json` `toolUseId`;
   `parentUuid` inside the subagent file chains only that subagent's own turns
   and starts at `null`.
2. **`sessionId` is shared, not per-agent.** A subagent record's `sessionId` is
   the *orchestrator's*. The subagent's own identity is `agentId`, a field
   absent from orchestrator records.
3. **`cwd` reflects the harness's launch directory, not the worktree the agent
   worked in.** The captured subagent was dispatched with instructions to `cd`
   into an fr-isolation worktree and did all its work there, yet every one of
   its records carries the orchestrator's base-clone launch path. A V2 reader
   cannot use `cwd` to tell which worktree or phase a record belongs to.
4. **`message.usage` carries far more than the four columns §2 names.**
   `input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens` and
   `output_tokens` are always present (§2 holds), but the object also carries
   `cache_creation` (a nested `ephemeral_5m`/`ephemeral_1h` breakdown),
   `output_tokens_details`, `server_tool_use`, `service_tier`, `inference_geo`,
   `speed`, and sometimes an `iterations` list repeating a subset of the same
   fields. A V2 parser must **project** onto the four named keys rather than
   assume the object's shape.
5. **A session file interleaves many record types with no usage** —
   `last-prompt`, `mode`, `permission-mode`, `atis-latch`, `attachment`,
   `file-history-snapshot`, `file-history-delta`, `system`, `queue-operation`
   were all observed. A V2 parser must select on `type == "assistant"` before
   reading `message.usage`.
6. **The metadata file also carries `agentType` and `model`.** So the tier
   binding a dispatch actually used is recoverable from the transcript without
   asking the harness anything — useful to `fr models` reporting, beyond
   telemetry.

## `claude-code-askuserquestion.jsonl` (added 2026-09-21)

Captured live 2026-09-21 from this operator's own `super-fr` orchestrator
session (Claude Code 2.1.278, no third-party content), for the operator-gate
verification of debug journal `2026-09-21-fr-goal-first-run-contracts` (C1).
Two records, selected verbatim and paired by tool_use id:

- line 0 — the `assistant` record carrying an `AskUserQuestion` tool_use;
- line 1 — the `user` record carrying its `tool_result`. Its top-level
  `toolUseResult` is an OBJECT with `questions`, `answers` and `annotations`;
  `answers` maps each question to the chosen label.

Only redaction: absolute home paths rewritten to `/home/user`, like the files
above. A declined or failed tool call is NOT captured here; in the same
transcript, failed calls of other tools carry `toolUseResult` as a plain
STRING, which is the shape `asked_at(..., answered=False)` substitutes — the one
field the helper varies beyond timestamps.

## `claude-code-bash.jsonl` (added 2026-09-21)

Captured live 2026-09-21 from the same session, for `deliver`'s `tests=<log>`
evidence (debug journal C5). Two records paired by tool_use id: line 0 a
main-thread `assistant` record whose `Bash` tool_use runs the test suite with
its output redirected into a log, line 1 the `user` record carrying its
`tool_result` (`is_error: false`; `toolUseResult` an object with
`stdout`/`stderr`/`interrupted`/...). Redactions: home paths → `/home/user`, the
session scratchpad → `/tmp/scratchpad` (so the log is `/tmp/scratchpad/c1.log`,
`transcript_sessions.CAPTURED_LOG`). Helpers vary only the timestamps and that
one log path.

## `claude-code-background.jsonl` (added 2026-09-26)

Captured live from this operator's own `super-fr` orchestrator sessions
(Claude Code 2.1.280, no third-party content), for `deliver`'s backgrounded
`tests=<log>` window (spec `2026-09-26-tests-window-background-design.md`).
Six whole records, in this order:

0. an `assistant` record whose `Bash` tool_use has `run_in_background: true`;
1. its ack `tool_result` (`Command running in background with ID: ...`;
   `toolUseResult.backgroundTaskId` set);
2. the later `type: user` record with `origin.kind: task-notification`;
3. a `type: attachment` record, `attachment.type: queued_command`,
   `commandMode: task-notification` — the OTHER shape a finished background
   command arrives in (about 45 of ~240 real notifications had only this one);
   taken from a different session than 0-2, so its ids do not pair with them;
4. an `assistant` `Bash` tool_use with `timeout: 600000` and no
   `run_in_background`;
5. its `tool_result`: `Command did not complete within its 600s timeout and was
   moved to the background (ID: ...)`, with `backgroundTaskId` and
   `timedOutAfterMs` set. Across 187 real background acks of both kinds
   `backgroundTaskId` was set on every one.

Redactions: home paths -> `/home/user`, the worktree/repo -> `/home/user/repo`,
the session scratchpad and task-output dir -> `/tmp/scratchpad[/tasks]`, session
ids -> `00000000-0000-0000-0000-00000000000N`, a plan path -> `plan`. The
`serverClassifierContext` key (harness classifier telemetry, carrying git
remotes) is dropped from records 1 and 5; nothing reads it.

`transcript_sessions.background_rows` COPIES these and re-keys ids, timestamps
and the command. The variants are EDITED from the captured success record, not
captured: `nonzero` (`completed (exit code 1)`), `failed`/`killed` status with
`failed with exit code N` (the wording seen on real failures, put into the
success record), a model-written label naming an exit code, a sidechain flag
and text-block content. No real notification of those kinds was committed.

## `claude-code-bash-background.jsonl` (added 2026-09-26)

Four records captured live from a Claude Code 2.1.283 orchestrator session and
redacted (the local home directory → `/home/user`; the project slug → `-home-user-repo`):
a `Bash` tool_use with `run_in_background: true` that writes a full-suite log,
its `tool_result`, the `queue-operation` enqueue and the `user` record carrying
the `<task-notification>`.

What it shows, and why the gate needs it: a backgrounded command's `tool_result`
is only the LAUNCH ack (`toolUseResult.backgroundTaskId`, "Command running in
background with ID: …", about a second after the call). Its completion arrives
much later as a `user` record whose string content is a `<task-notification>`
naming the same `<tool-use-id>` and a `<status>` (`completed` | `failed` |
`killed`). The `queue-operation` record is the enqueue of that same notice.

## The parent-side result of a dispatch (added 2026-09-29)

No captured record carries the `tool_result` that answers an `Agent`
tool_use in the orchestrator's stream — the selection above kept the
dispatch, not its answer. `fr.run.observed.ClaudeCodeSession` reads that
answer as `ChildDispatch.returned` (spec `2026-10-02-opencode-observe-2` §A),
because the subagent's own last text block is a one-line handback stub
(`claude-code-subagent.jsonl`, line 2), not what the orchestrator received.

`tests/unit/transcript_sessions.py::agent_result_row` therefore builds it
from the captured `Bash` result (`claude-code-bash.jsonl`, line 1): the
record is copied whole, re-keyed to the dispatch's `tool_use_id`, its content
re-shaped to the form an `Agent` result carries — a `user` record whose
`message.content` holds `{type: tool_result, tool_use_id, content: [{type:
text, text}]}` — and its Bash-specific `toolUseResult` dropped. That content
shape is the one stated, not a new capture.

## A backgrounded dispatch: the launch ack and the handback (added 2026-09-29)

Review p1-r3. Claude Code runs a dispatch with `run_in_background` (and every
fr-goal phase executor or reviewer is one) asynchronously, and the two ends of
it do not look like a foreground dispatch:

- the PARENT-side `tool_result` answering the `Agent` tool_use is only a launch
  ack: its record's `toolUseResult` carries `isAsync: true` and
  `status: "async_launched"` (with `agentId`, `description`, `resolvedModel`,
  `prompt`, `outputFile`, `canReadOutputFile`);
- the subagent's report is its OWN final `tool_use` named `SubagentHandback`,
  `input: {"message": <report>}`, in `subagents/agent-<agentId>.jsonl`
  (`isSidechain: true`); the file then ends with the tool's result and a short
  assistant `text`.

Both shapes were read KEYS ONLY on 2026-09-29 from this operator's own live
Claude Code session transcripts of the super-fr repo; no content was copied.
`claude-code-agent-launch-ack.jsonl` (one record) and
`claude-code-subagent-handback.jsonl` (four records) are built to those shapes
with fictional ids and text throughout — composed from the key capture, not
copied records.

## A subagent resumed with `SendMessage` (added 2026-12-26)

`claude-code-resume/` is laid out as Claude Code keeps it
(`<session>.jsonl` beside `<session>/subagents/agent-<id>.jsonl` and its
`.meta.json`). Captured from a 2026-12-07 orchestrator session of this repo's own
`metadata-off-product-branch` run (Claude Code 2.1.336, `derio-net/super-fr` only):
a backgrounded `super-fr:fr-phase-executor` that reported with `SubagentHandback`,
was sent back to work with `SendMessage` five minutes later, and reported again.

- From the orchestrator stream, 7 whole records: the assistant `Agent` tool_use, its
  launch ack (`toolUseResult.isAsync`, `status: async_launched`), the
  `<task-notification>` the first run left, both `agent-message` user records that
  carried a hand-back (`[Subagent hand-back]`), and the `SendMessage` tool_use with its
  result (`toolUseResult.resumedAgentId`).
- From the subagent stream, 11 whole records: the dispatch prompt and the system
  reminder, its first tool round, the first `SubagentHandback` and its result, the
  user record `The coordinator sent a message while you were working: ...` that resumed
  it (plain string content, no tool_result), the first tool round after it, and the
  second `SubagentHandback` with its result. Every attachment, `api-request*` and
  `data-flow-records` record between them is cut.
- The metadata file, whole.

Redaction as above, plus: thinking blocks and signatures dropped, and every string over
400 characters shortened to its first words and ` [... cut]`. What a reader needs from
it is when each hand-back was made and when the message that woke the agent arrived:
the timestamps and the record types are the capture's.
