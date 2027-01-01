# Issue filters: two sides, one grouped list, explicit counts

One agentic phase over S2's filter bar. The list, the sides, the groupings and the counts share the
same rows and the same script, so none can be reviewed without the others.

Order: first what the page holds (every issue once, with its group and values), then the bars, then the
groupings, then the counts, then the scenario, the browser and the docs.

Things to keep in mind:

- Every script is a constant. Nothing from the facts, the ranking, the address or the browser's
  storage is parsed as HTML or put in a selector.
- The page's own script runs before the shell's, except `ADDRESS_SCRIPT`, which is first.
- The same inputs give the same bytes, and with scripts off the page is complete.
- Every existing anchor, address, saved view and remembered filter keeps working.
- `total (matching)`: the total is always everything, done work included.
- Rows are moved, never copied: a key has one row.
- The live scope's state is read from a copy; evidence that is kept is redacted.
