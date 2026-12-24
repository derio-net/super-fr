<!-- fr:journal-schema=6 -->
# Journal: 2026-12-batch-reviewed-note-conflicts--reviewed-note-conflicts

<!-- fr:journal kind=discovery scope=plan id=stamps-batch-reader created=2026-12-24T17:09:41+00:00 phase=1 -->
### stamps-batch-reader · discovery · The stamp files are read through fr.artifacts.view's _ls and _cat_each (phase 1)

`fr.docs.load.stamps_at` imports `_ls` (one `ls-tree` per commit) and `_cat_each` (one
`cat-file --batch` for both commits) lazily, as `fr.config.space` already does, so no
import cycle arises. `ViewUnreachable` becomes a `DocsEnvError`. The git process count is
the same for 1 and 50 stamp files (test_docs_cmd.py).

<!-- fr:journal kind=discovery scope=plan id=stamps-unquoted-bad-date created=2026-12-24T17:09:41+00:00 phase=1 -->
### stamps-unquoted-bad-date · discovery · An unquoted impossible date is unreadable YAML, not a `reviewed` error (phase 1)

`load_foreign(text, StrictLoader)` turns the constructor's ValueError for an unquoted
`2026-02-30` into a `yaml.YAMLError`, so that file is a `bad-stamp` whose message says
"unreadable YAML: ValueError: day is out of range for month". A quoted one names
`reviewed`. A repeated page names the page through the loader's duplicate-key problem.

<!-- fr:journal kind=decision scope=plan id=status-json-reviewed-in created=2026-12-24T17:09:41+00:00 phase=1 -->
### status-json-reviewed-in · decision · `fr docs status --json` adds `reviewed_in` beside `reviewed` (phase 1)

`reviewed` stays the `<date> <note>` string (null with no stamp), so a reader of the old
shape keeps working; `reviewed_in` names the stamp file the latest stamp came from, or the
page itself for its own line. One function, `fr.docs.stamps.latest`, picks it for the text,
the JSON and the deliver digest.

<!-- fr:journal kind=decision scope=plan id=merge-base-span created=2026-12-24T17:09:41+00:00 phase=1 -->
### merge-base-span · decision · `fr.docs.load.Span` holds the merge base and HEAD, resolved once per evaluation (phase 1)

`changed_paths(root, span)` and `stamps_at(root, [span.merge_base, span.head])` read the
same two commits; `Outcome.merge_base` carries it to `docs_witness`, which no longer calls
`merge_base_of` a second time.

<!-- fr:journal kind=finding scope=plan id=ruff-ts-bundle-digest created=2026-12-24T17:09:41+00:00 phase=1 state=open review_scope=out -->
### ruff-ts-bundle-digest · finding [open] (reviewer: out of scope) · `ruff check .` fails on scripts/ts_bundle_digest.py line 2 (E501), on origin/main too (phase 1)

The docstring's first line is 101 characters. The file is untouched by this branch
(`git diff origin/main -- scripts/ts_bundle_digest.py` is empty); every file this branch
changed passes ruff check and ruff format --check.

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t1 created=2026-12-24T17:09:41+00:00 phase=1 -->
### no-refactor-p1-t1 · discovery · no-refactor-because P1.T1 (phase 1)

a new pure module and one optional field: written once to the shape the tests ask, nothing duplicated to fold

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t4 created=2026-12-24T17:09:41+00:00 phase=1 -->
### no-refactor-p1-t4 · discovery · no-refactor-because P1.T4 (phase 1)

the change deletes one front matter line per page and adds one assertion: no structure to clean

<!-- fr:journal kind=discovery scope=plan id=no-refactor-p1-t6 created=2026-12-24T17:09:41+00:00 phase=1 -->
### no-refactor-p1-t6 · discovery · no-refactor-because P1.T6 (phase 1)

text edits, regenerated mirrors and one entry in each of two denylists: no code shape to change
