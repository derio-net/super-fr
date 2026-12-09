---
fr_schema: 3
epic: metadata-off-product-branch#S2
---
# Epics under the quiet and stealth placements

Sub-feature S2 of the epic `metadata-off-product-branch` (issue derio-net/super-fr#1950,
parent derio-net/super-fr#1934). It settles the epic's question Q1: where an epic's file and
its journal live when the placement is not `repo`, and how `fr epic status` and `close` find
and archive them. It builds on S1's single artifact view (`fr.artifacts.view`) and its
reader space (`fr.artifacts.paths.read_space`).

## Background

`fr epic create|check|status|close` refuse outside the `repo` placement
(`fr.commands.epic_cmd._repo_placement_only`). The reason is stated there: an epic is edited
by many branches over its life, and under quiet and stealth every artifact lives in a
feature root (`features/<feature-id>/` on `fr`), which freezes when its feature merges.
S3 moves this repo to quiet, so its own epic would have no home.

What the code already does under quiet and stealth, and what it does not:

- The readers walk every feature root (`fr.acceptance.logical.feature_roots_of`, through
  `read_space`), so `check`, `status` and the spec links (`fr.epic.speclink`) would find an
  epic in any feature root. Only the refusal stops them. `read_space`'s snapshot already
  copies the whole artifact tree (`ArtifactView.materialise`), `epics/` included.
- The writers do not. `fr epic create` writes `kind_dir("epic", space_for(root))`, the
  caller's own feature root, and `fr journal add --scope epic` writes `journal_path`, which
  is `artifact_root(root)`: the same feature root. Both freeze at that feature's merge.
- "Delivered" for a sub-feature with no issue is "the spec that names it is archived", which
  `speclink` reads as a file below `implemented/specs/`. Under quiet nothing moves below
  `implemented/`: S1 made "archived" a `merged:` record in the feature's `merged.yaml`, and
  only `fr closeout feature` writes `closeout: true` (`fr.placement.merged`).
- `fr placement move --to quiet|stealth` (S3's cut-over runs it) groups every artifact into
  a feature root (`fr.placement.move._owner`). An epic and its journal fall through to the
  catch-all `moved/repo`, frozen at once. Archived artifacts keep their `implemented/`
  paths, and the synthesised `merged:` record carries no `closeout: true`, so a moved repo
  has two ways of saying "done".
- A defect from S1's close-out: `fr archive --branch` moved this live epic's journal to
  `implemented/journals/epics/` (put back by hand in PR #1957). `fr.closeout.branch_artifacts`
  classifies every journal a branch touched by its scope directory (`journal_scope_and_slug`),
  `epics` included, and the archive moves each one.
- A quiet push replays local `fr` commits on a moved tip (`fr.git_policy.push.atomic_push`,
  up to three times). That never conflicted, because feature roots never share a path. A
  ledger write whose push is refused stays committed as "push pending". A shared root
  cannot keep that rule: a pending commit that conflicts would make every later quiet push
  on the host refuse.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Every `fr epic` verb works under the quiet and stealth placements. Under `repo` every verb behaves as before this change. |
| R2 | Under quiet and stealth an epic's file and its journal live in the **epic root**: one shared directory `epics/` at the top of the placement branch (`fr` under quiet; `<target-dir>/epics/` on the tracking branch under stealth), beside `features/` and `ledger/`. Below it the layout is a feature root's: the epic at the `epic` kind directory, its journal at the epic journal directory. The epic root belongs to no feature, never freezes, and holds none of a feature root's bookkeeping files (`OWNER`, `BASE`, `HEADS`, `merged.yaml`). |
| R3 | Every write fr makes to the epic root fetches the placement branch, brings the placement worktree to its tip, makes its change on that tip, and commits and pushes it under the placement's lock. When the push is refused, the commit is taken back, so the local placement branch is as it was. A write fr builds itself (create, a journal entry, close) is then rebuilt on the new tip and pushed again when the remote branch moved, at most three attempts in all. Any other refusal, or a third refused attempt, refuses the command with nothing written. This holds under quiet and stealth alike. |
| R4 | `fr epic create <slug>` under quiet and stealth checks the slug against the fetched tip (live or closed, R8), then writes the empty epic and its journal header into the epic root in one commit (R3). |
| R5 | `fr journal add --scope epic` and `fr journal resolve --scope epic` under quiet and stealth write the epic root's journal through R3. Each attempt runs the checks the command runs today (the epic exists unless the entry is an input, a duplicate id, a `--resolves` target) against the tip it builds on, so a retry never writes an entry the command would have refused. |
| R6 | A hand edit of an epic under quiet and stealth is made on a copy outside every git checkout. `fr epic edit <slug>` writes that copy and records the commit it was taken from, then prints the copy's path. `fr epic save <slug>` runs the epic's own checks on the copy (structure, decisions and journal, cross-file; not the ready check and not the repo-wide spec-key check). It refuses on any problem. It also refuses when the epic file changed on the fetched tip since the recorded commit, naming that commit. Otherwise it writes the copy into the epic root and commits and pushes it (R3), with no retry. Whatever happens, `save` never changes or removes the copy, except that it deletes the copy once the commit is on the remote. Under `repo` both verbs refuse, saying to edit and commit the epic on the branch. |
| R7 | Every reader of an epic finds it in the epic root under quiet and stealth: `fr epic check` (with or without a slug), `status` and `close`, the `epic:<slug>#<anchor>` logical reference, `fr journal render` and `check --scope epic`, `fr validate artifacts` and the migration locators. A reader resolves the epic root through the reader space (`read_space`, never creating a worktree; the snapshot in a detached checkout); a writer resolves it through the writer space (`space_for`). |
| R8 | Under quiet and stealth "closed" has one representation: a record `{epic: <slug>, closed: <ISO timestamp>}` in `epics/closed.yaml` in the epic root, a list appended to and never rewritten. `fr epic close <slug>` refuses an undelivered sub-feature, an open question, a slug already closed, and an epic file whose last change is not yet on the remote. Its preview prints the record it would append. With `--yes` it appends the record through R3 and moves no file. A closed epic: `fr epic check` with no slug skips it, `status` says it is closed, `create` refuses its slug, and `close` refuses it again. A `closed.yaml` that does not parse refuses every verb that reads it, naming the file. |
| R9 | Under quiet and stealth a sub-feature with no issue is delivered when the feature root holding the spec that names it has a `merged:` record with `closeout: true`, read at the placement branch's fetched ref and in the placement worktree. `fr epic status` marks such a spec closed out where it marks an archived spec today. A `merged.yaml` that does not parse refuses, naming the file: unreadable is never "not closed out". |
| R10 | No archive or close-out path moves an epic file or an epic-scope journal, under any placement; only `fr epic close` changes an epic's state. In particular `fr archive --branch` and `fr archive <plan>` leave every epic and epic journal where they are, whatever the branch touched. |
| R11 | `fr placement move` into quiet or stealth copies every epic and every epic journal of the repo, live or archived, into the epic root at their live paths, and writes a closed record (R8) for each epic that was archived, all in one commit that belongs to no feature. Its verify step reads the epic root and compares it with the source; its remove step deletes each source path, archived ones included. |
| R12 | `fr placement move` into quiet or stealth writes every archived artifact of a feature (below `implemented/`, or the legacy `archived-plans/` and `archived-specs/`) at the matching live path. A feature root is closed out, with `closeout: true` in its synthesised `merged:` record, when it holds at least one file of a kind that has an archived form and every such file came from an archived path; files of a kind with no archived form (an acceptance fragment) do not count. Two files of one feature that map to the same path refuse the move before anything is written. Archived audits, which have no live kind, keep their path. The move stays one-way (epic decision D24). |
| R13 | A feature root whose record carries `closeout: true` is frozen history, as `implemented/` was under `repo`: `fr validate artifacts`, the migration runner and the CLI-entry gate skip its files, and every state reader (the acceptance fold, spec links, logical references, `fr status`) still reads them. A `merged.yaml` that cannot be read leaves the root in scope for validation. |
| R14 | The epic root is no checkout's own: the CLI-entry migration gate never migrates or commits a file in it. `fr migrate artifacts --yes` migrates it and commits the result through R3. |
| R15 | A `README.md` at the top of the placement branch (the root of `fr` under quiet; `<target-dir>/README.md` on the tracking branch under stealth) explains the layout (`features/`, `ledger/`, `epics/`), says that a `closeout: true` record and an epic's closed record are what "done" means there, and lists the `fr` commands that show every feature's state, the unfinished ones and how far along they are. Every command it names is a registered `fr` command. `fr placement move` writes it, replacing an older copy. |
| R16 | The epic `metadata-off-product-branch` records Q1's answer: a decision row whose journal entry is imported from this spec's journal (`d-epic-root`), and Q1 removed from its open questions. |
| R17 | The operator page for epics (`docs/epics.md`) describes the epic root, `fr epic edit` and `save`, the closed record and the move, for quiet and stealth. |

## Design

### A. The epic root and its two resolvers (R2, R7, R13, R14)

`fr.artifacts.paths` gains `EPIC_ROOT_DIR: Final = "epics"` beside `FEATURES_DIR` and
`LEDGER_DIR`, and `README_FILE: Final = "README.md"`. `feature_roots` does not yield the
epic root: every caller of `feature_roots` judges features (merged status, ownership, the
fold).

Two resolvers, one per role:

- `epic_read_root(repo_root) -> Path`: `read_space(repo_root).root / EPIC_ROOT_DIR` under
  quiet and stealth (the snapshot already carries it), the toplevel under `repo`.
- `epic_write_root(repo_root) -> Path`: `space_for(repo_root).root / EPIC_ROOT_DIR` under
  quiet and stealth, the toplevel under `repo`.

Users:

| Caller | Resolver |
|---|---|
| `fr.journal.model.journal_path` / `archived_journal_path`, `scope == "epic"` | write |
| `fr.journal.model.resolve_journal_read_path`, `scope == "epic"` (so `fr.epic.check._journal`, `fr journal render` and `check`) | read |
| `fr.epic.check.epic_files`, `locate_epic` | read |
| `fr.epic.create`, `fr.epic.root` | write |
| `fr.acceptance.logical._resolve` for an `epic:` ref | read; the epic root is searched before the feature roots, which stay in the search for a repo not yet moved |
| `paths.search_roots` (every locator, `fr validate artifacts`) | read; the epic root is added for every placement-bound path, so the journal kind's `journals/**` locator reaches epic journals too |
| `fr settings paths` (`FR_EPICS_DIR`, `FR_ARCHIVED_EPICS_DIR`, `FR_EPIC_JOURNALS_DIR`, `FR_ARCHIVED_EPIC_JOURNALS_DIR`) | write |

`search_roots` also leaves out a feature root whose `merged.yaml` has a `closeout: true`
record (R13), read with `fr.placement.merged.read_cache`. A cache it cannot read keeps the
root in. `fr.artifacts.registry`'s `own_feature` answers "not own" for a path below the
epic root (R14), so the CLI-entry gate never touches it; the `fr migrate artifacts` command
collects the epic root's migrated paths and commits them through `fr.epic.root.commit_epic`.

### B. Writing the epic root (R3–R6, R8)

A new module, `fr.epic.root` (pure of the CLI, like `fr.placement.ledger`):

```text
commit_epic(repo_root, build, message, *, retry) -> sha
    attempt = 1..(3 if retry else 1):
        lock; fetch; fast-forward the placement worktree to the fetched tip
        base = tip
        files = build(worktree)          # writes the change, may raise a refusal
        quiet:   atomic_push(code=False, record=commit of files)   # a refused push takes the commit back
        stealth: stealth.commit_and_push                           # rolls back itself
        pushed -> return sha
        refused -> files put back; fetch; tip moved since base and retry -> next attempt
                   else raise EpicRootRefused (nothing written)
```

- `create` (R4): `build` checks the slug against the tip (live file, archived file, closed
  record), then writes the epic and the journal header; `retry=True`.
- `fr journal add|resolve --scope epic` (R5): `build` runs `journal_cmd`'s checks
  (`_orphan_refusal`, the duplicate-id check, the `--resolves` checks) against the tip and
  appends the entry with the same validation and rendering `fr.record.apply` uses for a
  journal item; only the write and the commit go through `commit_epic` instead of
  `apply_record`'s commit. `retry=True`.
- `close --yes` (R8): `build` re-runs `close_plan`'s checks on the tip and appends the
  record; `retry=True`.
- `edit` / `save` (R6): the copy lives at `$HOME/.cache/fr/epic-edits/<owner--repo>/<slug>.md`
  with its base commit in `<slug>.base`, outside every checkout, so the shared placement
  worktree is never left with an uncommitted change. `save` runs `check_epic` (structure,
  decisions, cross-file; not `check_spec_links`, not `--ready`) on the copy, compares the
  epic file at the base and at the fetched tip, and calls `commit_epic(retry=False)` whose
  `build` copies the file in. A refusal never touches the copy; a landed commit deletes the
  copy and its base file.

`ledger.commit` keeps its own push-pending rule: its files live in one feature's ledger
root, which no other feature writes.

`epic_cmd`: `_repo_placement_only` is deleted. `create`, `close` and the two new verbs call
`fr.epic.root` under quiet and stealth and keep their `repo` bodies (`close` under `repo`
still moves the two files below `implemented/` in one commit on a branch, refusing on the
default branch). Under quiet and stealth `close` does not ask for the product's default
branch and does not run the product-relative `_unclean` check; the preview prints
`would record <slug> closed in epics/closed.yaml`.

### C. Closed and delivered (R8, R9)

`fr.epic.root.closed(repo_root) -> set[str]` reads `epics/closed.yaml` at the fetched ref
(`ArtifactView`) and in the placement worktree, and takes the union; either copy failing to
parse raises `EpicError` naming it. `fr.epic.check.locate_epic` returns `archived=True` for a
closed slug, so the callers that already branch on `archived` (`close_plan`'s "already
archived", `_live_slugs`) keep their logic.

`fr.epic.speclink.SpecLink.archived` stays the one place "delivered" is read. Under quiet
and stealth it is `True` when the feature root holding the spec has a `closeout: true`
record at the ref (`view.feature_file("merged.yaml", …)`, parsed with `parse_cache`, as
`fr.closeout._closed_already` reads it) or in the worktree (`read_cache`). A parse problem in
either raises `EpicError` naming the file. `status` prints `(closed out)` instead of
`(archived)` under quiet and stealth.

### D. The archive leaves epics alone (R10)

`fr.closeout.branch_artifacts` drops a journal whose scope is `epic`, and drops anything
below the `epic` and `epic-archived` kind directories, before classifying. Every archive
path builds its moves from `branch_artifacts` or from a plan's own files, so none of them
can reach an epic again.

### E. The move (R11, R12, R15)

In `fr.placement.move`:

- A `Group` keeps, for each destination path, the source path it came from
  (`sources: dict[str, str]`). `flat()` and `_remove` delete the **source** paths, so the
  archived paths below `implemented/` and the epic files leave the product branch.
- `_live_path(rel) -> rel` maps each archived kind to its live kind through `KIND_DIRS`
  (`spec-archived`, `spec-legacy-archived` → `spec`; `plan-archived`, `plan-legacy-archived`
  → `plan`; `journal-archived-*` → `journal-*`; `run-archived` → `run`; `usage-archived` →
  `usage`; `epic-archived` → `epic`); `audit-archived` maps to itself. Because it keys on
  `KIND_DIRS`, it follows S3's rename of the layout.
- A group is closed out by R12's rule (kinds with an archived form only; a fragment does not
  count). A run group, which `_owner` keys by the run's own branch apart from its spec's
  group, is judged by its own files: its cursor and usage. Its synthesised record is
  `record_text(head, (head,), closeout=True)`.
- `_owner` returns a sentinel, `EPIC_ROOT`, for a path below an epic kind directory or an
  epic journal directory. `_repo_groups` collects those into one `EpicGroup` (no `OWNER`,
  `BASE`, `HEADS` or `merged.yaml`), plus `closed.yaml` with a record per archived epic
  dated by the newest default-ref commit that touched it, plus the README.
- The copy step writes the `EpicGroup` as one commit `chore(fr): move epics` after the
  feature commits. `_commit_feature`'s tree writer is generalised to take a prefix and a set
  of files, so the same function writes `features/<id>/`, `epics/` and the top-level
  `README.md`. `_copy_quiet` pushes it plainly with the features; `_copy_stealth` sends it
  through the same stealth push seam as the feature commits, below `<target-dir>/`.
- The verify step adds the epic root to `_dest_roots` and to `_space_validation`, compares
  each destination file with its source through the map, and validates the destination
  with R13's exemption, so a frozen archive at live paths is skipped as it was below
  `implemented/`.
- The README text is one template in a new module, `fr.placement.readme`. It names
  `fr status`, `fr epic status <slug>`, `fr acceptance status`, `fr debt` and
  `fr run status <run-id>`, and says which question each answers. A test checks that every
  command it names is registered.

### F. The epic's own record (R16)

The implementation adds decision D37 ("Q1: an epic and its journal live in one shared epic
root on the placement branch") to `docs/superpowers/epics/metadata-off-product-branch.md`,
with an epic journal entry imported from `spec:2026-12-09-epics-off-repo#d-epic-root`, and
removes Q1 from its open questions. This repo is still on `repo`, so that is an ordinary
edit on this branch.

### G. What S3 must follow

S3 (the cut-over, plan `2026-12-07-cutover`, branch `feat/quiet-cutover`) renames
`docs/superpowers/` to `docs/fr/` and runs this move on this repo. It must:

- amend its R48: the move no longer carries `implemented/` as plain path moves. Archived
  artifacts land at live paths with a `closeout: true` record (R12), and the epic lands in
  the epic root (R11);
- extend its rehearsal and its before/after Test Plan comparison to check the remap: the
  epic `metadata-off-product-branch` live in the epic root with its journal; every archived
  feature at live paths, closed out, and skipped by `fr validate artifacts` (R13); the
  README at the top of `fr`;
- spell the epic root and the README through `paths.EPIC_ROOT_DIR` and `paths.README_FILE`
  and the layout table, never a literal (its own R47 already requires the constant);
- add no `implemented/` reader under quiet: "done" is the `closeout: true` record and
  `epics/closed.yaml`.

## Design shape

```text
packages/fr/src/fr/
  artifacts/
    paths.py              ~ EPIC_ROOT_DIR, README_FILE, epic_read_root(), epic_write_root();
                            search_roots adds the epic root, skips closed-out roots (R13)
    registry.py           ~ own_feature: the epic root is no checkout's own (R14)
    view.py               = materialise() already copies epics/ (unchanged)
  acceptance/logical.py   ~ an `epic:` ref resolves in the epic root first
  journal/model.py        ~ scope epic: write path -> epic_write_root, read path -> epic_read_root
  epic/
    root.py               + commit_epic (fetch, tip, take back, rebuild x3), edit/save copy,
                            closed(), close
    check.py              ~ epic_files/locate_epic read the epic root; closed => archived
    create.py             ~ off repo: through fr.epic.root
    close.py              ~ off repo: a closed record, no move
    speclink.py           ~ archived = closeout: true at the ref or in the worktree (R9)
    status.py             ~ "(closed out)" off repo
  commands/
    epic_cmd.py           - _repo_placement_only   + edit, save
    journal_cmd.py        ~ --scope epic off repo -> fr.epic.root, checks re-run per attempt
    migrate_cmd.py        ~ epic-root migrations commit through fr.epic.root (R14)
  placement/
    move.py               ~ Group.sources, _live_path, closed-out rule, EpicGroup,
                            generalised tree writer, verify over the epic root
    readme.py             + the README template (R15)
  closeout.py             ~ branch_artifacts drops epic files and epic journals (R10)
docs/superpowers/epics/metadata-off-product-branch.md   ~ D37, Q1 removed (R16)
tests/scenarios/epics-quiet.sh   + create, journal, edit/save, status, close on quiet and stealth
docs/epics.md                    ~ the epic root, edit/save, the closed record, the move
```

```mermaid
flowchart LR
  subgraph fr[branch fr]
    F[features/&lt;id&gt;/ ... frozen at merge; closeout: true = done, skipped by validate]
    L[ledger/&lt;id&gt;/ ... after merge]
    E[epics/ ... shared, never frozen, closed.yaml]
    R[README.md]
  end
  copy[~/.cache/fr/epic-edits/slug.md] -->|fr epic save| E
  create & jadd[journal add --scope epic] & close -->|fetch, tip, commit, push; take back + rebuild x3| E
  check & status --> E
  status -->|delivered?| F
  move[fr placement move] --> F & E & R
```

## Verification

strategy: candidate
- epics-quiet-verbs: candidate — the scenario `tests/scenarios/epics-quiet.sh` drives create, journal add, edit, save, status, check and close on a quiet and a stealth fixture repo against the installed candidate
- epics-quiet-concurrency: none — integration tests in CI race two writers on one fixture `fr` remote and show the journal retry, the take-back, and the save refusal that leaves the copy
- epics-quiet-delivered: none — unit tests in CI read a sub-feature's delivered state from a `closeout: true` record at the ref and in the worktree, and refuse an unreadable `merged.yaml` or `closed.yaml`
- archive-leaves-epics: none — a unit test in CI reproduces #1957's defect on a real git fixture (a branch that touched the epic journal) and shows `fr archive --branch` no longer moves it
- move-one-done-state: none — integration tests in CI move a fixture repo with live and archived features (fragments included) and an archived epic into quiet and stealth, compare every file at its mapped path, check the closed-out records, and run `fr validate artifacts` on the result
- fr-branch-readme: none — an integration test in CI reads the README the move writes and checks every command it names is a registered `fr` command

R17 (`docs/epics.md`) is held by `fr docs check`, whose `covers:` for that page include `fr/epic/**` and `epic_cmd.py`.

## Out of scope

- The `docs/superpowers/` to `docs/fr/` rename and running the move on this repo: S3.
- A move from quiet or stealth back to `repo` that restores archive paths (D24: the move is
  one-way).
- Review or protection of the `fr` branch, and so of the epic root (S1's out of scope).
- `fr epic render` and `publish` (the epic's forge plan), and any epic verb beyond `edit`
  and `save`.
- A lock across hosts for the epic root beyond the push's own compare-and-swap.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-09-epics-off-repo | `derio-net/super-fr` | `2026-12-09-epics-off-repo` | — |
