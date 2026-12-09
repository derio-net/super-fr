<!-- fr:journal-schema=5 -->
# Journal: 2026-12-09-opencode-dispatch-reader

<!-- fr:journal kind=repro scope=debug id=e7a7309aa400 created=2026-12-09T15:48:38+00:00 -->
### e7a7309aa400 · repro · OpenCode subagent dispatch invisible to fr: reviewer rejected as 'names no subagent this session dispatched'

Reported on fr 9.1.0 (OpenCode host): --evidence reviewer=<child> refused although the child session_v2 row has the right parent_id and was created after review opened. Reproduced against a local OpenCode 2.4.4 store: every assistant message created after OpenCode migration 20261029002625_session_part has data.content == [] (54 such messages, 133 parts); OpenCodeSession._parts() therefore yields no tool items, dispatches() returns [] while _children() lists the child.

<!-- fr:journal kind=ruled-out scope=debug id=cb0726fe0f60 created=2026-12-09T15:48:42+00:00 -->
### cb0726fe0f60 · ruled-out · Not the fr-opencode-plugin, not a new tool name, not the timestamps

The subagent part keeps name 'subagent' and state.metadata.sessionID, exactly what dispatch_child reads. Message time_updated is >= every part's time_updated (0/133 exceed), so the MESSAGES_OF_SINCE / ACTIVE_SINCE filters stay correct. No message holds both inline content and parts (0).

<!-- fr:journal kind=root-cause scope=debug id=4eb6850c4a05 created=2026-12-09T15:48:47+00:00 -->
### 4eb6850c4a05 · root-cause · OpenCode moved message items from session_message.data.content to the session_part table; fr's store adapter reads only the former

session_part(message_id, session_id, ordinal, type, call_id, time_created, time_updated, data): one row per item, data the same {type, id, name, state, time} object the content list used to hold, ordered by ordinal. Older messages keep inline content and have no parts. fr.run.opencode_store.StoredMessage.content reads data.content only, so tool_items/final_text see nothing for current messages — the shared reader behind every OpenCode gate (dispatches, question rounds, reads, shell windows, returned findings) and the usage reader.

<!-- fr:journal kind=finding scope=debug id=session-part-reader created=2026-12-09T15:58:43+00:00 state=fixed -->
### session-part-reader · finding [fixed] · opencode_store.read_messages joins session_part rows; every OpenCode reader goes through it

Fix: StoredMessage.parts (ordinal order) and read_messages/messages in fr.run.opencode_store; observed._messages and the usage reader call them. A message with part rows reads them, else inline data.content (older records). A part whose data does not parse marks its message unreadable (observation None, usage unavailable, rows_state partial); a session_part fr cannot query (renamed column) is sqlite3.Error -> unreadable. Pinned by tests/unit/test_opencode_session_parts.py (13 tests: the review gate's dispatches_since on parts, ordinal order, parent/child and since checks, inline sessions in a part-table store, mixed parent/child, resumed subagent = one dispatch latest wins, unparseable/unqueryable parts, usage parity). Live check against a read-only OpenCode 2.4.4 store: fr 9.1.0 returns [] for a session with a subagent dispatch in session_part; this branch returns the child, agent general, start = time.ran, and its returned text.

<!-- fr:journal kind=finding scope=debug id=d-r1 created=2026-12-09T16:02:35+00:00 state=open review_scope=in -->
### d-r1 · finding [open] (reviewer: in scope) · fr docs check fails: docs/explainers/fr-audit.md and docs/reference/workflow-shapes.md cover touched paths and were not updated or re-stamped

<!-- fr:journal kind=finding scope=debug id=d-r2 created=2026-12-09T16:02:39+00:00 state=open review_scope=in -->
### d-r2 · finding [open] (reviewer: in scope) · parity.yaml:429/436 scope_note still says shell tool items live in opencode.db's session_message; current items are session_part rows

<!-- fr:journal kind=review scope=debug id=review-1 created=2026-12-09T16:05:36+00:00 -->
### review-1 · review · Independent review of the session_part reader fix: correct; two in-scope findings (d-r1, d-r2)

A separately dispatched reviewer checked commit f9ea6e9d4 against a read-only open of a live OpenCode 2.4.4 store.
Verdict: root cause and the per-message rule (part rows if any, else inline content) are correct for every message the store holds;
parent/child, since, latest-wins dedup for resumed subagents and the returned text are preserved; unreadable parts and an unqueryable
part table stay unobservable (None), never []; no other session_message reader was missed; IN-list chunking is under SQLite's limit.
Findings: d-r1 (docs-currency gate red on two covering pages), d-r2 (parity.yaml shell note named only session_message).

<!-- fr:journal kind=finding scope=debug id=d-r1-resolved created=2026-12-09T16:05:36+00:00 state=fixed resolves=d-r1 -->
### d-r1-resolved · finding [fixed] · resolves d-r1: fr docs check fails: docs/explainers/fr-audit.md and docs/reference/workflow-shapes.md cover touched paths and were not updated or re-stamped

Both pages stay true (neither describes the store's tables); dated reviewed notes added in 1d5eba9e7. `fr docs check --base origin/main` now reports 35 pages current.

<!-- fr:journal kind=finding scope=debug id=d-r2-resolved created=2026-12-09T16:05:36+00:00 state=fixed resolves=d-r2 -->
### d-r2-resolved · finding [fixed] · resolves d-r2: parity.yaml:429/436 scope_note still says shell tool items live in opencode.db's session_message; current items are session_part rows

parity.yaml's shell scope_note now names session_part rows (since OpenCode's part-table migration) and inline session_message content (before it), in 1d5eba9e7; parity/harness tests pass.
