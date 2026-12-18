<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-harness-vocabulary--batch-harness-vocabulary

<!-- fr:journal kind=hypothesis scope=debug id=dispatch-spelling created=2026-12-18T17:00:21+00:00 -->
### dispatch-spelling · hypothesis · The scanner and dispatch instructions still use the OpenCode 1.x name

The scanner builds its lookup from TOOL_VOCABULARY. It assigns task tool to OpenCode, omits subagent tool, and matches each phrase literally even though the shipped rule uses inline code for the tool id. Exercise both spellings and neutral plan nouns through scan_prose.
