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
  epic in any feature root. Only the refusal stops them.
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
  classifies every journal a branch touched by its scope directory, `epics` included, and
  the archive moves each one.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Every `fr epic` verb works under the quiet and stealth placements. Under `repo` every verb behaves as before this change. |
| R2 | Under quiet and stealth an epic's file and its journal live in the **epic root**: one shared directory `epics/` at the top of the placement branch (`fr` under quiet; `<target-dir>/epics/` on the tracking branch under stealth), beside `features/` and `ledger/`. Below it the layout is a feature root's: the epic at the `epic` kind directory, its journal at the epic journal directory. The epic root belongs to no feature, never freezes, and holds none of a feature root's bookkeeping files (`OWNER`, `BASE`, `HEADS`, `merged.yaml`). |
| R3 | Every write fr makes to the epic root is one commit on the placement branch, made under the placement's lock and pushed at once, as a ledger write is. A write that does not commit puts its files back. A commit whose push is refused stays committed and is reported as recorded with the push pending, naming `fr push`. |
| R4 | `fr epic create <slug>` under quiet and stealth writes the empty epic and its journal header into the epic root, in one commit (R3). It refuses a slug the epic root already holds, live or closed (R8), before a byte is written. |
| R5 | `fr journal add --scope epic` and `fr journal resolve --scope epic` under quiet and stealth write the epic root's journal. They fetch the placement branch, append on its newest tip, commit and push (R3). When the push is refused because the branch moved, they rebuild the append on the new tip and push again, at most three attempts; the entry is then either on the remote once or not written at all. |
| R6 | A new verb, `fr epic save <slug>`, lands a hand edit of an epic file under quiet and stealth. It runs `fr epic check <slug>` offline, without the ready check, and refuses on any problem it reports. It refuses when the epic file changed on the placement branch's fetched tip since the commit the local copy is based on, naming that commit and leaving the edit in place. Otherwise it commits that one file and pushes it (R3). Under `repo` it refuses, saying to commit the edit on the branch. |
| R7 | Every reader of an epic finds it in the epic root under quiet and stealth: `fr epic check` (with or without a slug), `status` and `close`, the `epic:<slug>#<anchor>` logical reference, `fr validate artifacts` and the migration locator. The artifact view reads the epic root at its ref, and `read_space`'s snapshot (a detached checkout with no `fr` worktree, as in CI) includes it. |
| R8 | Under quiet and stealth "closed" has one representation: a record `{epic: <slug>, closed: <ISO timestamp>}` in `epics/closed.yaml` in the epic root, a list appended to and never rewritten. `fr epic close <slug> --yes` checks what it checks today, then appends that record in one commit (R3) and moves no file. A closed epic: `fr epic check` with no slug skips it, `status` says it is closed, `create` refuses its slug, and `close` refuses it again. |
| R9 | Under quiet and stealth a sub-feature with no issue is delivered when the feature root that holds the spec naming it has a `merged:` record with `closeout: true`. `fr epic status` marks such a spec closed out where it marks an archived spec today. A `closeout: true` that cannot be read (an unparseable `merged.yaml`) is never read as "not closed out": the verb refuses naming the file. |
| R10 | No archive or close-out path moves an epic file or an epic-scope journal, under any placement; only `fr epic close` changes an epic's state. In particular `fr archive --branch` and `fr archive <plan>` leave every epic and epic journal where they are, whatever the branch touched. |
| R11 | `fr placement move` into quiet or stealth copies every epic and every epic journal of the repo, live or archived, into the epic root at their live paths, in one commit of their own (no feature's), and writes a closed record (R8) for each epic that was archived. Its verify step compares them with the source. |
| R12 | `fr placement move` into quiet or stealth writes every archived artifact of a feature (below `implemented/`, or the legacy `archived-plans/` and `archived-specs/`) at the matching live path, and a feature whose every artifact was archived gets `closeout: true` in its synthesised `merged:` record. A remapped path that collides with another file of the same feature refuses the move before anything is written. Archived audits, which have no live kind, keep their path. A move from quiet or stealth into `repo` does the inverse: a closed-out feature's files and a closed epic's files go to their archive paths. |
| R13 | A `README.md` at the top of the placement branch (the root of `fr` under quiet; `<target-dir>/README.md` on the tracking branch under stealth) explains the layout (`features/`, `ledger/`, `epics/`), says that a `closeout: true` record and an epic's closed record are what "done" means there, and lists the `fr` commands that show every feature's state, the unfinished ones and how far along they are. `fr placement move` writes it, replacing an older copy. |
| R14 | The operator page for epics (`docs/epics.md`) describes the epic root, `fr epic save`, the closed record and the move, for quiet and stealth. |

## Design

### A. The epic root (R2, R7)

`fr.artifacts.paths` gains `EPICS_DIR: Final = "epics"` beside `FEATURES_DIR` and
`LEDGER_DIR`, and `epic_root(space) -> Path | None`: `space.root / EPICS_DIR` under quiet and
stealth, `None` under `repo` (the epic stays where `repo` keeps it, below the toplevel).
`feature_roots` does not yield it: every caller of `feature_roots` judges features (merged
status, ownership, the fold), and the epic root is no feature.

The kinds an epic is made of are `epic`, `epic-archived`, `journal-epics` and
`journal-archived-epics`. Every place that resolves one of those kinds asks one function,
`paths.epic_space_root(repo_root) -> Path` (the epic root under quiet and stealth, the
toplevel under `repo`), never `artifact_root`:

- `fr.journal.model.journal_path` / `archived_journal_path` for `scope == "epic"`;
- `fr.epic.create`, `fr.epic.check.epic_files`, `fr.epic.close`;
- `fr.acceptance.logical._resolve` for an `epic:` reference: it looks in the epic root
  before the feature roots (the feature roots stay in the search so a not-yet-moved repo
  still resolves);
- `paths.search_roots` for a path below an epic kind directory, so `fr validate artifacts`
  and the migration runner (`ArtifactKind.locator`) reach the epic root;
- `fr settings paths`: `EPICS_DIR`, `ARCHIVED_EPICS_DIR`, `EPIC_JOURNALS_DIR` and
  `ARCHIVED_EPIC_JOURNALS_DIR` point below the epic root under quiet and stealth.

Reads that do not run in the caller's own placement worktree go through the view:
`ArtifactView.epic_files(kind, *, commit=None)` reads `epics/<layout path>` at the ref
(`<target-dir>/epics/…` under stealth), and `ArtifactView.materialise` copies `epics/`
beside `features/` and `ledger/`, so `read_space`'s snapshot has it.

### B. Writing the epic root (R3–R6, R8)

A new module, `fr.epic.root` (pure of the CLI, like `fr.placement.ledger`), owns every
write:

```text
commit_epic(repo_root, files, message) -> sha | None
    quiet:   fr worktree lock -> fr_worktree_problem(dirty=False) -> commit_paths -> atomic_push(code=False)
    stealth: ledger.commit_stealth (the tracking worktree, compare-and-swap push)
    refusal: EpicRootRefused (files put back); push refused: EpicRootPushPending(sha)
append_journal(repo_root, slug, entry) -> sha
    up to 3 times: fetch + fast-forward the placement worktree, append, commit_epic
    a non-fast-forward push: reset the local commit, go again; otherwise raise
save(repo_root, slug) -> sha
    check_epic(offline, no ready) problems -> refuse
    base = last commit touching the file in the worktree; tip = fetched placement ref
    the file differs between base and tip -> refuse naming tip's commit, edit left as is
    commit_epic([epic file])
closed(repo_root) -> set[slug]      # epics/closed.yaml, via the view at the ref and the worktree
close(repo_root, slug) -> sha       # append {epic, closed} + commit_epic
```

`ledger.commit` and `commit_epic` share their quiet and stealth commit bodies: the quiet one
is lifted out of `_commit_quiet` into a function both call, parameterised by the refusal
type, as `commit_stealth` already is.

`epic_cmd`: `_repo_placement_only` is deleted. `create`, `close --yes` and `save` call
`fr.epic.root` under quiet and stealth and keep their `repo` bodies (`close` under `repo`
still moves the two files below `implemented/` in one commit on a branch). `save` is new and
registered in the same group. `journal_cmd`'s `add` and `resolve` route `--scope epic` to
`append_journal` under quiet and stealth; the existing `_anchor_problem` check (an epic entry
needs the epic, except the brief) reads the epic root.

### C. Closed and delivered (R8, R9)

`fr.epic.check.locate_epic` returns `archived=True` for an epic named in `closed.yaml` under
quiet and stealth, so every caller that already branches on `archived` (`close_plan`'s
"already archived", `_live_slugs`) keeps its logic; `_live_slugs` drops the closed slugs.

`fr.epic.speclink.SpecLink.archived` is the one place "delivered" is read. Under quiet and
stealth it is `True` when the feature root holding the spec has a `closeout: true` record, read
with `fr.placement.merged.read_cache` on that root (a `merged.yaml` that does not parse raises
`EpicError` naming it, R9). Under `repo` it stays "the spec is below `implemented/specs/`".
`status` prints `(closed out)` instead of `(archived)` under quiet and stealth.

### D. The archive leaves epics alone (R10)

`fr.closeout.branch_artifacts` drops a journal whose scope is `epic`, and drops anything
below the `epic` and `epic-archived` kind directories, before classifying. Every archive
path builds its moves from `branch_artifacts` or from a plan's own files, so none of them
can reach an epic again.

### E. The move (R11–R13)

In `fr.placement.move`:

- `_owner` returns a sentinel, `EPIC_ROOT`, for a path below an epic kind directory or an
  epic journal directory. `_repo_groups` collects those paths into one `EpicGroup` (no
  `OWNER`, `BASE`, `HEADS` or `merged.yaml`), written by the copy step as one commit
  `chore(fr): move epics` after the feature commits, at the live path of each file. Each
  archived epic gets a closed record (R8) dated by the newest default-ref commit that
  touched it.
- A path map `_live_path(rel) -> rel` turns each archived kind into its live kind
  (`spec-archived`, `spec-legacy-archived` → `spec`; `plan-archived`, `plan-legacy-archived`
  → `plan`; `journal-archived-*` → `journal-*`; `run-archived` → `run`; `usage-archived` →
  `usage`; `epic-archived` → `epic`); `audit-archived` maps to itself. A group is
  closed-out when every file in it came from an archived kind; its synthesised record is
  `record_text(head, (head,), closeout=True)`. Two files of one group that map to the same
  path refuse the move in the copy step, before any commit.
- Into `repo`, `_archive_path` is the inverse for a feature whose record says
  `closeout: true` and for a closed epic.
- The verify step compares the destination with the source through the same map (a file
  is equal when its bytes are equal at its mapped path), and compares the epic root and
  `closed.yaml` too.
- The copy step writes `README.md` at the top of the destination (quiet: the root of `fr`;
  stealth: `<target-dir>/README.md`) from one template in `fr.placement.readme`, in the
  epics commit. The template names `fr status`, `fr epic status <slug>`,
  `fr acceptance status`, `fr debt` and `fr run status <run-id>`, and says which question
  each one answers.

### F. What S3 must follow

S3 (the cut-over, plan `2026-12-07-cutover`, branch `feat/quiet-cutover`) renames
`docs/superpowers/` to `docs/fr/` and runs this move on this repo. It must:

- spell the epic root and the README location through `paths.EPICS_DIR` and the layout
  table, never a literal `docs/superpowers` (its own R47 already requires the constant);
- not add an `implemented/` reader under quiet: "done" is the `closeout: true` record and
  `epics/closed.yaml`;
- rehearse the move against R11–R13 (the epic `metadata-off-product-branch` lands in the
  epic root, live, with its journal; every archived feature lands at live paths, closed out).

## Design shape

```text
packages/fr/src/fr/
  artifacts/
    paths.py              ~ EPICS_DIR, epic_root(), epic_space_root(); search_roots and
                            `fr settings paths` send the four epic kinds to the epic root
    view.py               ~ epic_files(); materialise() copies epics/
  acceptance/logical.py   ~ an `epic:` ref resolves in the epic root first
  journal/model.py        ~ journal_path/archived_journal_path for scope epic -> epic root
  epic/
    root.py               + commit_epic, append_journal (3 tries), save, closed, close
    check.py              ~ epic_files/locate_epic read the epic root; closed => archived
    create.py             ~ writes through fr.epic.root off repo
    close.py              ~ off repo: a closed record, no move
    speclink.py           ~ archived = closeout: true off repo (R9)
    status.py             ~ "(closed out)" off repo
  commands/
    epic_cmd.py           - _repo_placement_only   + save
    journal_cmd.py        ~ --scope epic -> fr.epic.root.append_journal off repo
  placement/
    ledger.py             ~ the quiet commit body lifted out, shared with fr.epic.root
    move.py               ~ EpicGroup, _live_path/_archive_path, closeout: true, verify map
    readme.py             + the README template (R13)
  closeout.py             ~ branch_artifacts drops epic files and epic journals (R10)
tests/scenarios/epics-quiet.sh   + create, journal, save, status, close on quiet and stealth
docs/epics.md                    ~ the epic root, save, the closed record, the move
```

```mermaid
flowchart LR
  subgraph fr[branch fr]
    F[features/&lt;id&gt;/ ... frozen at merge, merged.yaml closeout: true]
    L[ledger/&lt;id&gt;/ ... after merge]
    E[epics/ ... shared, never frozen, closed.yaml]
    R[README.md]
  end
  create & save & jadd[journal add --scope epic] & close -->|commit + push under lock| E
  check & status --> E
  status -->|delivered?| F
  move[fr placement move] --> F & E & R
```

## Verification

strategy: candidate
- epics-quiet-verbs: candidate — the scenario `tests/scenarios/epics-quiet.sh` drives create, journal add, save, status, check and close on a quiet and a stealth fixture repo against the installed candidate
- epics-quiet-concurrency: none — integration tests in CI race two writers on one fixture `fr` remote and show the journal retry and the save refusal
- epics-quiet-delivered: none — unit tests in CI read a sub-feature's delivered state from a `closeout: true` record and refuse an unreadable `merged.yaml`
- archive-leaves-epics: none — a unit test in CI reproduces #1957's defect on a real git fixture (a branch that touched the epic journal) and shows `fr archive --branch` no longer moves it
- move-one-done-state: none — integration tests in CI move a fixture repo with live and archived features and an archived epic into quiet and stealth and back, and compare every file at its mapped path
- fr-branch-readme: none — an integration test in CI reads the README the move writes and checks every command it names is a registered `fr` command

## Out of scope

- The `docs/superpowers/` to `docs/fr/` rename and running the move on this repo: S3.
- Review or protection of the `fr` branch, and so of the epic root (S1's out of scope).
- `fr epic render` and `publish` (the epic's forge plan), and any epic verb beyond `save`.
- A lock across hosts for the epic root beyond the push's own compare-and-swap.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-09-epics-off-repo | `derio-net/super-fr` | `2026-12-09-epics-off-repo` | — |
