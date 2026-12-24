---
fr_schema: 4
---
# Review stamps in their own files

`fr docs check` asks a pull request that changes a covered path to change the page too: to edit
it, or, when it is still true, to update its `reviewed:` stamp. That stamp is one front matter
line, and every pull request writes to it. So any two open pull requests that touch what one page
covers conflict on that line, and resolving it moves both heads and voids their approvals
(super-fr#2182). The lines have also grown: the longest is about 11,000 characters.

This feature moves the stamp out of the page, into one small file per pull request. Two pull
requests then add two different files, which git and the forge merge without a conflict. The check
asks for as much as before.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A pull request says that pages are still true in one file, `.docs-reviews/<name>.yaml` in the product repo, `<name>` being the branch's slug by convention (`feat/foo` gives `feat-foo`), with a suffix (`feat-foo-2`) when the repo already holds a file of that name. It has exactly two keys: `reviewed`, an ISO date, and `pages`, a non-empty mapping from a page's repo-relative path to a one-line, non-empty note. The path is the same under every placement, and `.fr/docs.yaml` gains no key. |
| R2 | A covered change without a change of the page is satisfied by a new stamp for that page, and by nothing less. A stamp (page, date, note) is new when a stamp file that is absent at the merge base holds it at HEAD, and no stamp file held it at the merge base. So a stamp that was already there never counts, whether it is untouched, its file was renamed or copied, or only its YAML spelling changed. A stamp written into a file that was already there does not count either: two pull requests that edit one old file would conflict again. The `stale` finding says which of these it is when that is the only reason a page is stale. |
| R3 | Any change of the page file still satisfies the check, as before. |
| R4 | Two branches that each change a path one page covers, and each only stamp that page, merge without a conflict, in either order, and the combination passes the check. |
| R5 | A pull request that deletes or renames a stamp file that was there at the merge base and also adds one is refused, with a `mixed-stamps` finding that names the files and says to delete old stamps in a pull request of their own. Two such pull requests can conflict, because git reads the pair as a rename. A revert of a merged pull request deletes that one's stamp file, so it can be refused here: its author restores the deleted file and adds a stamp of the revert's own, or edits the page, and the finding's message says so. The finding judges one pull request's diff: `fr docs check --base <ref>` and `deliver`. Without `--base` it is not reported, because that is how the check runs on a merge queue's combination, where one pull request may delete and another add. Every text that tells an author to run the check before a pull request gives the `--base` form. |
| R6 | A tracked `.docs-reviews/*.yaml` that is unreadable or breaks R1's shape is a `bad-stamp` finding in every mode, naming the file and the field. A new stamp whose path is not a page of the config is a `bad-stamp` finding too, in the runs that judge one pull request (R5): in a combination, another pull request may have moved the page. A stamp already there for a page that has since moved or gone is not reported. |
| R7 | `reviewed:` in a page's front matter is optional. A page that has it is read as before, and a malformed one is still a `bad-page`, so a repo that uses it migrates nothing. |
| R8 | No page of this repo carries `reviewed:`, and a test fails one that does. The old notes stay in git history only. |
| R9 | `fr docs status` prints for each page its latest stamp, by date, from the stamp files and the page's own line, and `(none)` (JSON `null`) for a page that has neither. Of two on one date the later file name wins, and a file wins over the page's line, so the answer is the same on every machine. `deliver`'s `docs` evidence hashes this listing together with the stamps the change adds. |
| R10 | `fr docs` stays read-only, and nothing deletes old stamp files automatically. The guide says that a merged stamp is inert and how to delete old ones. |
| R11 | The texts that tell an author how to stamp a page name the stamp file: the check's own output, the docs-currency guide and shipped rule, the explainers-currency rule, the fr-goal and fr-debugging skills, their generated mirrors, `AGENTS.md`, and any page that describes the stamp. The check's output and the guide tell the author to use a file name that `.docs-reviews/` does not hold yet, and to name the change in the note, so that two pull requests do not write the same one. The guide says what to do in a revert (R5). The texts that say a covered change always needs a changed page (the `docs` entry of a run's derived evidence, the comments of the shipped workflows and the step name of `ci.yml`'s pull request `docs-check`) say a page edit or a new stamp. |
| R12 | A pull request that touches only stamp files changes nothing installable: it takes the light CI lane and owes no release. |

## Design

### Reading stamps (R1, R6)

A new pure module `packages/fr/src/fr/docs/stamps.py` holds `STAMPS_DIR` (`.docs-reviews`),
`Stamp` (page, date, note, file), `StampError` and `parse_stamps(path, text)`, strict and with
the message style of `parse_page`. Whoever opens a pull request writes this file, so it is read
through `fr.yamlio.load_foreign(text, StrictLoader)`: aliases that expand without end, an
oversized file and an impossible date (`2026-02-30`) are a `bad-stamp`, never a crash. A repeated
key is an error, because a repeated page would otherwise lose a note in silence. Only files directly in the
directory that end in `.yaml` are stamp files. Dates and notes are compared as parsed and
stripped, so quoting changes nothing.

Under quiet and stealth fr keeps its own records off the product branch. A stamp is not one of
them: it is a statement about a product page, it takes the place of a line of that page, and the
reviewer must see it in the pull request's diff. So it is product content under every placement,
like the page.

`fr.docs.load` gains the git half. The stamp files at HEAD and at the merge base are read from
those commits, with one `git ls-tree` and one `git cat-file --batch` per commit however many files
there are: files accumulate, so a `git show` each would not do. Structure-only runs and
`fr docs status` read the tracked files of the checkout, as they read the pages.

### What is new (R2, R5)

`new = stamps(files at HEAD that are absent at the merge base) - stamps(merge base)`,
comparing page, date and note. No rename detection is involved, so its threshold decides nothing.
Two honest stamps are refused, and the finding says how to fix each. One is a stamp written into a
file that a past branch of the same name left behind: the author takes a new file name. The other
is the same note for the same page on the same day in two pull requests: after the first lands and the second merges `main`, the second's is not new. Today's line behaves the same, since it would leave the page unchanged. The finding names the
file that already holds the stamp, and any other note fixes it. A note that names its change, as the
texts advise, does not repeat.

`mixed-stamps`: a stamp path at the merge base is absent at HEAD, and a stamp path at HEAD was
absent at the merge base.

`check()` stays pure: it takes the new stamps and skips a stale page that has one. `evaluate`
takes `one_change: bool`, which `deliver` sets and `fr docs check` sets when `--base` was given.
CI's pull request job passes `--base`; its queue push and `merge_group` runs do not, so `ci.yml`'s
commands stay as they are and only the step name changes (R11).

### CI and releases (R12)

`scripts/installable.py` counts a path nobody named as installable. `.docs-reviews/`, with the
slash, joins its `NOT_INSTALLED_DIRS`, which holds prefixes. `.docs-reviews`, without it, joins
`OWN_ARTIFACT_DIRS` in `tests/fr_scope.py`, which is compared with a path's first part. The
docstrings that list the entries follow.

### Pages (R7, R8)

`Page.reviewed` becomes `str | None`. All pages of this repo lose the line in this change. That
edits every page once, which is why the batch runs while no other pull request is open.

The wave queue's own resolution of a `reviewed:` conflict (`fr.triage.regen`) stays: other repos
may still use the line (R7).

### An fr older than this change

fr 11.4 reports a page without `reviewed:` as `bad-page` and does not know stamp files. Until the
release is installed, this repo's own docs check and `deliver` need `uv run fr` from the worktree,
which `AGENTS.md` already requires there. CI runs `uv run fr` and is not affected.

## Design shape

```diff
+ .docs-reviews/<branch-slug>.yaml   # one per pull request that only stamps
  packages/fr/src/fr/docs/
+   stamps.py       # the file's strict shape; which stamps are new; mixed deletes and adds
~   model.py        # Page.reviewed is optional
~   load.py         # stamp files at HEAD and at the merge base, one batch read each
~   check.py        # stale: a page edit or a new stamp; kinds bad-stamp, mixed-stamps
~   gate.py         # evaluate(..., one_change)
~   render.py       # the fix text names the stamp file; status shows the latest stamp
~ packages/fr/src/fr/commands/docs_cmd.py        # one_change = --base was given
~ packages/fr/src/fr/run/evidence/{derived,target}.py  # deliver judges one change; the rule's text
~ plugins/super-fr/defaults/workflows/*.yaml     # their `docs` comment, and the wheel copy
~ scripts/installable.py, tests/fr_scope.py      # .docs-reviews/ is not installable
~ .github/workflows/ci.yml                       # a step name
~ docs/**/*.md                                   # every page loses `reviewed:`
~ plugins/super-fr/{rules,skills}, .claude/rules # and the generated mirrors
~ AGENTS.md
+ tests/scenarios/docs-review-stamps.sh
```

```text
covered path changed, page p unchanged:
  p has a new stamp            -> current
  p has only an old stamp      -> stale, naming the file that already holds it
  p has none                   -> stale, naming both fixes
```

## Verification

strategy: candidate

The scenario `tests/scenarios/docs-review-stamps.sh` drives the installed fr over real git
branches. That the forge agrees follows from R1: two pull requests that add different paths leave
it no content to merge. No row waits for a live run.

## Out of scope

- A command that writes or deletes stamp files.
- Migrating other repos' pages.
- Conflicts between two pull requests that both edit a page's prose.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-reviewed-note-conflicts--reviewed-note-conflicts | `derio-net/super-fr` | `2026-12-batch-reviewed-note-conflicts--reviewed-note-conflicts` | — |
