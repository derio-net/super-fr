# History page UX — plan

Spec: `2026-11-30-history-page-ux-design.md` (R1–R11). Three agentic phases, one per ask.

**Phase 1 (skeleton): finished waves move.** The Batches page stops printing finished waves'
merge-queue reports and time; History shows them as one table, a row per wave, each
expanding to its batch table, its queue report and its time per column. `dwell.wave_time`
loses its `Board` parameter so History can call it; `history_waves.py` holds the one
definition of a batch's end and wall time, which phase 2 reuses.

**Phase 2: the board replay.** `replay.py` rebuilds each batch's columns from its events
(spec §C's table) and overlays the dwell ledger's exact intervals; History embeds the result
as one escaped JSON block and a script draws it with a slider, play/pause and a step
selector. The snapshot timeline goes, its panels shown on the slider's ticks; the manifest's
old `timeline` entry is renamed in place. The Archive section lists `history/archive/*.html`.
Docs, help text, the four merged rows' amendments and the candidate scenario land here.

**Phase 3: the archive data.** The three 2026-10-02 fragments become one frozen page under
`docs/triage/derio-net--super-fr/history/archive/`, the fragments and their stale copies
are deleted, and the private `claude.ai` link is scrubbed from every copy.

After merge (spec § Rollout): on the driver's host, `fr triage state import --from docs/triage
--repo derio-net/super-fr --only history --only architecture --only authored-src`.
