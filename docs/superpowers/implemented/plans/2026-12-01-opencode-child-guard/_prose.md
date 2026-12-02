# OpenCode child sessions gated by their ancestors' sentinel

One agentic phase (spec 2026-12-01-opencode-child-guard, R1–R8): the asks are one reviewable
change to the OpenCode plugin's session handling, so a single phase is the right size.

Task 1 builds the ancestry walk in `session.ts` and lets the existing directory lookup feed its
cache, so the event's own session is fetched once. Task 2 uses it in `execute.before` to pick
the gating session for the shell gate and the push guard, leaving their decisions (and the captured
verdict table) untouched. Task 3 keys the sentinel writer by the root for a child. Task 4 updates the
parity notes, the install page the plugin source is covered by, the change fragment and the rows.

Everything fails open: a lookup that fails, times out or answers wrongly ends the walk, and the
guards then allow unless an ancestor found so far is armed.
