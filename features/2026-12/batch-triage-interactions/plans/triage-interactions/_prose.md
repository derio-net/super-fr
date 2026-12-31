# Issue inspector, keys and filters

Two agentic phases over the S1 shell. Phase 1 puts one inspector on all six pages, with the one
owner of the address after `#` and the keys. Phase 2 replaces the four filters with one bar, adds
saved views and brings the docs up to date.

They are split for review size: each is a large script with its own browser evidence, and the bar
uses the address code of phase 1.

Things to keep in mind:

- Every script is a constant. Nothing from the facts, the ranking, the address or the browser's
  storage is parsed as HTML or put in a selector.
- The page's own script runs before the shell's. `ADDRESS_SCRIPT` is the exception: it is first.
- The same inputs give the same bytes, and with scripts off every page is complete.
- Every existing anchor keeps working.
- The live scope's state is read from a copy; evidence that is kept is redacted.
