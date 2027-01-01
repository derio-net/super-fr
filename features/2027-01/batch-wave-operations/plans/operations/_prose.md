# Operations

Two agentic phases over the S1 shell and the S2 inspector. Phase 1 turns the Batches page into
Operations: the model of Flow, the two views and the folded summaries. Phase 2 opens batches in the
inspector, makes the published copy free of sessions and brings the docs up to date.

They are split for review size: the model with its two tables and the page is one large read, and the
inspector's tabs and the published copy are another, with browser evidence of their own.

Things to keep in mind:

- The board decides; Flow reads. A stage, a party and a time come from the spec's tables in
  `operations.py` and nowhere else. `wait_of`, the lanes and the stored ledger do not change.
- What fr does not know is said (`not known`, `unknown`, `step not read`), never filled in.
- PR CI and queue CI are never one thing.
- The page's own script runs before the shell's; `ADDRESS_SCRIPT` runs before both and owns the
  address. Every script is a constant.
- The same inputs give the same bytes, and with scripts off the page is complete.
- The live scope's state is read from a copy; evidence that is kept is redacted.
- Until phase 2 is done the published copy must leak no more than it does today.
