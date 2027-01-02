# Roadmap lifecycle and dependencies

Three agentic phases. Phase 1 (super-fr#2316, S7) decides what stage a workstream
is at and what proves it, lets a held gate keep an initiative open, and draws the breakdown and the
Lifecycle view. Phase 2 (super-fr#2317, S8) shows what each initiative waits on and what waits on it,
with the evidence, on the workstreams phase 1 made. Phase 3 (super-fr#2317 too) draws those links as
the Dependencies view of mockup 24; it was added after phase 1, when the mockups were recovered.

Things to keep in mind:

- Merged is not verified. Only a pass that counts is.
- What was not read is unknown, with its reason: never none, never satisfied, never completed.
- `merged_work` is the one reading of merge evidence, and `fr.epic.links` the one rule for a link.
- Counts of initiatives count initiatives, whatever is expanded, filtered or shown twice.
- A suggestion, a wave, an overview or a batch order is no prerequisite.
- A chart nobody ranked or published is named on Roadmap only, as the far end of a link too.
- The same inputs give the same bytes, and with scripts off the page is complete.
- No new facts from the forge, no schema bump, no fetch and no write outside the state directory.
- The live scope's state is read from a copy and never written. Evidence that is kept is redacted.
