<!-- fr:journal-schema=5 -->
# Journal: 2026-12-09-opencode-dispatch-reader

<!-- fr:journal kind=repro scope=debug id=e7a7309aa400 created=2026-12-09T15:48:38+00:00 -->
### e7a7309aa400 · repro · OpenCode subagent dispatch invisible to fr: reviewer rejected as 'names no subagent this session dispatched'

Reported on fr 9.1.0 (OpenCode host): --evidence reviewer=<child> refused although the child session_v2 row has the right parent_id and was created after review opened. Reproduced against a local OpenCode 2.4.4 store: every assistant message created after OpenCode migration 20261029002625_session_part has data.content == [] (54 such messages, 133 parts); OpenCodeSession._parts() therefore yields no tool items, dispatches() returns [] while _children() lists the child.

<!-- fr:journal kind=ruled-out scope=debug id=cb0726fe0f60 created=2026-12-09T15:48:42+00:00 -->
### cb0726fe0f60 · ruled-out · Not the fr-opencode-plugin, not a new tool name, not the timestamps

The subagent part keeps name 'subagent' and state.metadata.sessionID, exactly what dispatch_child reads. Message time_updated is >= every part's time_updated (0/133 exceed), so the MESSAGES_OF_SINCE / ACTIVE_SINCE filters stay correct. No message holds both inline content and parts (0).
