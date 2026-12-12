---
fr_schema: 3
---
# The clean layout of the `fr` branch

Design for derio-net/super-fr#2000, part of the epic `metadata-off-product-branch`
(derio-net/super-fr#1934). It lands before any other repo moves to quiet and before S4
(derio-net/super-fr#1952) starts. It is one spec, one plan, one run and one PR.

## Background

Under `quiet`, every fr artifact of this repo is on the orphan `fr` branch. The cut-over
of 2026-12-11 carried the old product-tree layout there as it was. Measured 2026-12-12:

- 611 directories sit side by side in `features/`. 554 are closed out. Most are named
  `moved__<something>`, because the move could not tell which branch they belonged to.
- One feature is often split over two or three of them: its run in `feat__x`, its spec in
  `moved__<spec>`, its debug journal in a third. #1996 made every reader search all roots
  (`fr.run.held`) and gave the fold rules for guessing who owns a moved row. Both are
  stopgaps.
- Inside a directory, a spec is at `docs/fr/specs/2026-12-09-quiet-cutover-design.md`:
  three levels that say nothing, then a name that repeats the directory's.
- What was recorded after a merge is in a second tree, `ledger/`.
- An epic is at `epics/docs/fr/epics/<slug>.md` and its journal at
  `epics/docs/fr/journals/epics/<slug>.md`.

The purpose: a person who opens the branch on the forge finds a feature by its month and
name, and finds everything about it in that one directory.

**Goals.** One directory per feature, readable without fr. No `moved__` directory. One
command converts an existing branch, and the move from `repo` writes the same layout from
the start. Every reference already written keeps resolving.

**Non-goals.** The `repo` placement's layout does not change. Who may write to the branch,
and what anchors a record there, is a separate matter (#2006, #1954, #1971 stay separate).

**Anti-goals.** It fails, even if it works technically, when: a reader needs a command to
know where a file is; an old reference silently resolves to nothing; an acceptance row,
a debt figure or a gate changes because files moved; or fr keeps reading two quiet layouts
for good.

## Requirements

| ID | Requirement |
|---|---|
| R1 | Under quiet and stealth the placement root holds `README.md`, `epics/`, `features/` and `repo/`, and nothing else. A feature's directory is `features/<YYYY-MM>/<name>/`. |
| R2 | The month is the month in which fr first wrote for the feature. The name is the branch without its leading type segment (`feat/`, `fix/`, `chore/`, `docs/`, `refactor/`, `test/`, `perf/`, `ci/`, `build/`), each other unsafe run of characters turned into one `-`. When the month already holds that name, or the id would equal an old id (R9), fr takes the first free `<name>-2`, `<name>-3`. The directory never moves or changes its name afterwards, whatever state the feature reaches. |
| R3 | Inside a feature, a file is named by its role: `feature.yaml`, `spec.md`, `spec-journal.md`, `acceptance.yaml`, `change.yaml`, `evidence/`, `plans/<name>/` (phase files, `_meta.yaml`, `_prose.md`, `ops.yaml`, `journal.md`), `runs/<name>/` (`run.yaml`, `usage.yaml`, `shape.md`, `records/`), `debug/<name>.md` and `after-merge/`. A file that does not apply is absent; fr writes no placeholder. |
| R4 | `feature.yaml` is a registered artifact kind (`feature`, born at version 1, with a structure validator). It replaces `OWNER`, `BASE` and `HEADS`. It records the branch, the base commit and the pushed heads. Two keys are written only by a conversion or a move: `formerly`, the old ids (R9), and `spec`, the feature whose spec this one delivered (R6). |
| R5 | Everything recorded for a feature after its merge is in its `after-merge/` directory: `merged.yaml`, `gate-passes.yaml`, `acceptance.yaml`, `journal.md` and `usage/<run name>.yaml`. The top-level `ledger/` is gone. After the merge nothing else in the directory changes, close-out's repriced usage included; `fr validate artifacts` fails naming a merged feature whose other files differ from those at its merge. |
| R6 | One feature directory is one branch, one PR and one merge. `fr run start`, `fr run adopt` and `fr plan create` refuse to build a spec that belongs to another branch's feature, and name epics as the way to deliver one design through several branches. Only a conversion or a move writes the `spec` key, for work already delivered that way. |
| R7 | A spec with no run waits in its own feature directory with no `branch` in `feature.yaml`. The first branch on which fr starts work for that spec (`fr run adopt <spec>`) claims the directory by recording itself there; the directory keeps its month and name. A second branch is refused. |
| R8 | An epic is `epics/<name>/` holding `epic.md`, `journal.md` and, once closed, `closed.yaml`. What belongs to no feature is in `repo/`: `legacy-acceptance.yaml`, `audits/`, `brainstorms/` and `old-plans/`. Neither directory ever freezes. An amendment to a row of `legacy-acceptance.yaml`, before or after any merge, is appended to that file, and the rule for who owns a gated row there stays as `main` has it when this is built (derio-net/super-fr#2005). |
| R9 | Every old id keeps resolving: a feature id (`feat__x`, `moved__x`), a spec, plan, debug-journal or run slug, in a row's `spec:`/`plan:` reference, a journal's `imported=`, an epic's key, a command argument, and an old artifact path written inside a file. `formerly` holds them. An id that two features claim is refused by name, never guessed. |
| R10 | A new feature's id is `<YYYY-MM>-<name>`, and the same text with `/` after the month is accepted wherever an id is. It is the id of its spec, and of its first run; a second run of the feature adds `-2`. A plan's id is `<feature id>--<plan name>`. References are stored in the `-` form, so no reference grammar changes. |
| R11 | Any fr command finds a run, plan, spec or journal by its id from any checkout of the repo, the base clone included (#2007). |
| R12 | Moving or renaming an artifact reopens nothing: an op's closure, its proof, the devops gate's pin and a walk are matched to the plan and op by id, never by the path they were recorded at (#2007). |
| R13 | One module, `fr.artifacts.layout`, decides where every artifact is. It knows two layouts: the clean one for quiet and stealth, today's for `repo`. Every reader and writer asks it, and a tripwire fails any other module of fr that builds or takes apart an artifact path. |
| R14 | `fr placement convert` converts a quiet or stealth branch from the old layout. Without `--yes` it writes nothing and prints what it would do. It joins the parts of one feature into one directory, by the rules in §D. It is the same engine as the move's. |
| R15 | The conversion deletes nothing and changes no artifact's bytes: every file of the old tree, except `OWNER`, `BASE` and `HEADS` (carried into `feature.yaml`) and the README, arrives with the same blob id. The `.v1-archive` plans are kept, in `repo/old-plans/`. |
| R16 | The conversion adds commits on top of the branch and pushes them plainly, never with force. What counts as merged does not change: each feature's files are committed with the date of the old commit they were frozen at, and each record made after the merge with its own original date and order. |
| R17 | Before it pushes, the conversion checks the result against the old branch and refuses on any difference: every file arrived (R15), every old id resolves to the same file, the effective acceptance rows, `fr debt`, and the gates each merged run still holds are equal, and `fr validate artifacts` reports no new failure. |
| R18 | The conversion refuses, changing nothing, while the branch holds uncommitted or unpushed work in this clone, or a queue landing or close-out is under way, and names each blocker. It lists the open PRs, because their CI needs the new fr. When the branch moved on the remote meanwhile, it starts again from the new tip. Stopped at any point before its push it leaves the branch as it was, and run again after its push it says there is nothing to do. |
| R19 | The new fr never writes to an unconverted branch: the command refuses and names `fr placement convert`. The one exception is an op record of `fr ops`, so that the ops that convert the branch can be recorded (§E). |
| R20 | The new fr still reads an unconverted branch, through a conversion it computes locally and pushes nowhere, and says so in one line. So this PR's CI, `main`'s CI and the release between the merge and the conversion see the same rows and debt as before. No reader knows the old quiet layout. |
| R21 | A feature directory of the old form that an older fr pushes after the conversion is never read and never lost: `fr validate artifacts` names it, and the next write the new fr makes for that branch first folds it into the feature's clean directory. A file that both sides changed is refused by name, and nothing is folded. |
| R22 | `fr placement move --to quiet` and `--to stealth`, `--run`, and `fr placement migrate-branch` write the clean layout. No path under quiet or stealth is named `moved__…`. A run whose branch is the default branch or `fr` is joined to its plan and spec like any other (#1994). |
| R23 | A move or a conversion that stopped can be resumed with the same command: while its state file exists, neither fr's artifact check nor its placement check refuses that command (#1986). |
| R24 | The search and guess code that #1996 added is deleted: `fr.run.held`, `merged.moved_cursors`, the fold's `_moved_owner` and `_synthetic`. A row's owner is the branch in its feature's `feature.yaml` (#1995). |
| R25 | `README.md` explains this layout to a person who does not use fr, and names the commands that list open features, a feature's state and the debt. `fr status` lists open features first, so that finding one never depends on where it is. |
| R26 | The release scripts and the change-fragment check find a PR's fragment by its branch in the clean layout, and in the old layout when the `fr` commit they read has it, since a release reads the commit that the last release recorded. |
| R27 | This repo's own `fr` branch is converted by two ops that hold the devops gate after the merge: a rehearsal on a clone with the released fr, then the real conversion. |

## Approaches

1. **One layout module that everything asks** (chosen by the operator). Every reader and
   writer stops building paths and asks `fr.artifacts.layout`. It touches about 56 source
   files, most of them mechanically. In return the layout is decided in one place, a test
   holds it there, and the stopgaps go.
2. **Translate at the edge.** Code keeps today's paths and a thin layer maps them when it
   touches the branch. Smaller, but every file then has two names for good, and messages,
   commits and the forge show the one the code does not use. Rejected.
3. **The clean layout under `repo` too.** One layout for all. Client repos would convert
   once under `repo` and again at their move to quiet, and product history would be churned
   just before the files leave it. Rejected.

Delivery: the operator chose one PR over two, with the mechanical step as its own phases
before the new layout.

## Design

### A. The tree (R1–R5, R8)

`feature.yaml` is the only file in a feature that exists for fr rather than for a reader:

```yaml
fr_schema: 1
branch: feat/quiet-cutover        # absent: a spec nobody has started
base: 8ff879329a3d…               # the product commit the branch stood on
heads: [af00dd22a44e…]            # what fr pushed, oldest first, append-only
formerly:                         # only on a converted feature
  features: [feat__quiet-cutover, moved__2026-12-09-quiet-cutover]
  spec: 2026-12-09-quiet-cutover
  plans: {cutover: 2026-12-07-cutover}
  runs: {cutover: 2026-12-07-cutover}
  debug: {}
```

A merged feature has `after-merge/merged.yaml`. An unstarted one has neither that nor a
`branch`. Nothing else states the feature's state, so nothing can disagree with it.

A run's folder is its id without the month; a plan's folder is the name given to
`fr plan create`. A converted name is the old slug without its date, and without the type
segment a run id took from its branch.

**Claiming.** A branch's directory is looked up by `branch:`. When none names it, the first
write makes the directory and pushes that commit at once, through the same write policy as
`fr push`. If the push loses a race, fr fetches and picks the name again; nothing else has
been written yet. Offline, the claim stays local with a notice, and a clash found at the
later push is refused, naming both branches. `branch:` is text from whoever can push, so it
passes `paths.unsafe_branch` before use, as `OWNER` does. A branch name used again after
its feature merged gets a new directory: the lookup takes the feature that has not merged.

### B. Ids (R9–R12)

The layout module answers two questions: the file of an id, and the id of a file. A new id
is derived from the path alone. An old id is looked up in `formerly`. Paths inside old
files (a cursor's `emitted: {spec: docs/fr/specs/…}`) are not rewritten, since that would
change bytes in frozen files; the module reads such a path as the old id it contains. New
writes record ids, or paths relative to the feature directory.

`fr settings paths --shell` gives `FR_FEATURE_DIR` and `FR_SPEC_FILE` under quiet and
stealth, and omits the variables that name a directory the clean layout does not have
(`FR_SPECS_DIR`, the archive ones). Under `repo` its output is unchanged. The skills write
the spec to `$FR_SPEC_FILE` when it is set, else to `$FR_SPECS_DIR/<date>-<slug>-design.md`.

### C. The layout module (R13, R24)

First the module appears with today's paths only, and every path construction moves into
it. Nothing visible changes, and the existing tests are the proof: a test may change how it
finds a file, never what it expects. Then the clean layout is added behind it for quiet and
stealth, and the stopgaps of #1996 are deleted. These are separate phases, in that order.

Commit history tells them apart for the reviewer too: the mechanical phases contain no
change of behaviour.

### D. What belongs together (R14, R22)

The move from `repo` and the conversion both start from a list of files with their old ids,
and join them by these rules, first match first:

1. Each run starts a feature. Its branch is the feature's, unless that is the default
   branch or `fr`; then the feature has no `branch` and takes its name from its plan.
   Runs of one branch share a feature.
2. A plan joins the run that recorded it; else the feature of its spec.
3. A spec joins the run that recorded it or whose plan names it. When several branches
   delivered one spec (three cases here), it joins the branch that wrote it, the earliest,
   and the others get `spec:`.
4. A spec journal, plan journal, usage file, change fragment and step record follow the
   artifact they name. An acceptance fragment follows its spec. An evidence file goes with
   the feature that owns the row citing it.
5. A debug journal joins the run of its branch, else a feature whose name and month equal
   its own, else it is its own feature. So are the four older debugging notes.
6. A spec, or a plan with no spec, that no run names is its own feature.
7. `legacy.yaml`, audits, brainstorms and `.v1-archive` plans go to `repo/`.
8. Anything left is an error that names the file. Nothing is filed under a catch-all.

The month is the date in the run's id, else the spec's, the plan's, the journal's, else the
month of the file's first commit. When joined parts each carry a merge record, the one of
the run's branch is kept as the feature's and the others are kept in the same `merged.yaml`
list. When a frozen feature's files changed again after its merge, the frozen version takes
its place in the directory; a repriced usage file goes to `after-merge/usage/`, and any
other late version to `after-merge/late/`, and the command names it.

This work's own directory, `feat__fr-branch-layout`, converts like the rest.

### E. The switch (R16–R21, R23, R27)

Whether a branch is converted is read from its tree: a `features/<YYYY-MM>/<name>/feature.yaml`
means clean; none of those and an old feature directory means unconverted; neither means
empty, and the first write is clean. There is no marker to go stale.

The engine always builds the converted branch as commits in the local object store, on top
of the old tip, and is deterministic: the same tip gives the same commits. The three users
differ only in what they do with it:

| Who | Does |
|---|---|
| `fr placement convert --yes` | builds, checks (R17), pushes |
| `fr placement convert` | builds, checks, prints |
| any reader on an unconverted branch | builds once per tip, caches, reads from it |

So what CI reads before the conversion is exactly what the conversion will push.

**Why a short window exists.** The merge puts the new fr on `main`, and the release makes it
installable, before the branch is converted. In that window the released fr reads and does
not write. Sessions still on the older fr keep working on the old layout; what they push
before the conversion is converted, and what they push after it is folded in (R21). An open
PR must merge `main` before its CI can read the converted branch.

**The exception in R19.** `fr ops` records the result of the rehearsal before the branch is
converted. This run has merged by then, so the record goes where the old layout puts it, the
journal below `ledger/<old feature id>/`, and the conversion carries it to
`after-merge/journal.md` like every other late record. Nothing else writes the old layout.

**Stealth** has the same command and the same checks, with the push going through the
stealth push seam (privacy guard, compare-and-swap).

### F. Outside the Python package (R26)

`scripts/changes.py`, `scripts/release.py` and `scripts/check-change-fragment.py` share no
code with fr and read the branch with git. They learn the clean layout and keep the old one
for a commit that has it. The acceptance nag (`fr-acceptance-nag.sh` and its OpenCode port)
asks `fr` whether there are rows instead of globbing a directory. Three citations of the
architecture audit (`AGENTS.md`, `fr/run/verdict.py`, one test) name its new place.

### G. Related issues

| Issue | Here? | Why |
|---|---|---|
| #1994, #1995, #2007, #1986 | fixed here | R22, R24, R11 and R12, R23 |
| #2006, #1954, #1971 | separate | they ask who may write to the branch and what a record is anchored to; no layout answers that |
| #2005 | before this | another session has it (PR #2015); R8 keeps its rule |

Building starts after PRs #2015 and #2011 have merged. The later gate fixes (#1983, #1987,
#2002, #2003) touch the same files: they land before the build starts, or wait for it.

### H. What is left to the builder

How the branch lookup is kept fast (about 600 small files, read once per process), the
engine's file format for its cache, the phases within the two steps, and the wording of
messages. The plan also updates the pages whose covered code changes, `AGENTS.md`, the
skills and their mirrors.

## Design shape

```
README.md                              explains this layout (R25)
epics/
  metadata-off-product-branch/
    epic.md  journal.md  [closed.yaml]
features/
  2026-12/                             month the work started (R2)
    quiet-cutover/                     one branch, one PR, one merge (R6)
      feature.yaml                     branch, base, heads; old ids if converted (R4)
      spec.md  spec-journal.md
      acceptance.yaml  change.yaml  evidence/
      plans/cutover/                   _meta.yaml, 01.yaml …, ops.yaml, journal.md
      runs/cutover/                    run.yaml, usage.yaml, shape.md, records/
      debug/                           only if there was debugging
      after-merge/                     the only part that changes after the merge (R5)
        merged.yaml  gate-passes.yaml  acceptance.yaml  journal.md  usage/
    gates-and-queue/                   a spec nobody started: no branch yet (R7)
      feature.yaml  spec.md  spec-journal.md
repo/                                  belongs to no feature (R8)
  legacy-acceptance.yaml  audits/  brainstorms/  old-plans/

packages/fr/src/fr/
  artifacts/layout.py                + where every artifact is, for both layouts (R13)
  artifacts/feature_kind.py          + feature.yaml: model, validator (R4)
  artifacts/paths.py                 ~ keeps spaces and refs; loses path building
  placement/convert.py               + the conversion (R14–R21)
  placement/join.py                  + which files belong together (§D), used by both
  placement/move.py                  ~ writes through join and layout (R22)
  placement/merged.py                ~ loses moved_cursors
  acceptance/ledger_fold.py          ~ loses _moved_owner, _synthetic
  run/held.py                        - (R24)
```

## Verification

strategy: candidate
- fr-branch-converted-live: live — only the repository's real `fr` branch, with the released fr and the forge, can show the conversion that counts; it is the op the devops gate holds
gate: fr-branch-converted-live=devops

Before the merge, the candidate walk also converts a copy of this repo's real `fr` branch in
a throwaway clone and makes the comparison of R17 there (row `fr-branch-convert-real-copy`).
It starts from the newest unconverted commit in the branch's history, so it keeps working
after the real conversion. A small made-up repo does the same in CI, with the cases this
repo has only once, and a move from `repo` to quiet. A client repo is tried when the first
one moves.

## Test Plan

1. (rows: fr-branch-converted-live) After the conversion op: the top level of `fr` holds only
   `README.md`, `epics`, `features` and `repo`; no name on the branch starts with `moved__`;
   `fr acceptance status` and `fr debt` report the same as before it; `spec:2026-12-09-quiet-cutover#R43`
   still resolves; and the operator finds the quiet cut-over's spec on the forge by its month
   and name, without help.

## Out of scope

- The layout under `repo`, and the configuration branch `fr-config`.
- Moving any other repo, and S4's work.
- Rewriting the history of the `fr` branch.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| fr-branch-layout | `derio-net/super-fr` | `2026-12-12-fr-branch-layout` | PRs #2015 and #2011 merged |
