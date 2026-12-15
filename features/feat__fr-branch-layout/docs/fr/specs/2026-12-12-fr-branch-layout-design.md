---
fr_schema: 3
epic: metadata-off-product-branch#S6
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
| R3 | Inside a feature, a file is named by its role: `feature.yaml`, `spec.md`, `spec-journal.md`, `acceptance.yaml`, `change.yaml`, `evidence/`, `plans/<name>/` (phase files, `_meta.yaml`, `_prose.md`, `ops.yaml`, `journal.md`), `runs/<name>/` (`run.yaml`, `usage.yaml`, `shape.md`, `pr-body.md`, `records/`, and under stealth `heads.json`), `debug/<name>.md` and `after-merge/`. A file that does not apply is absent; fr writes no placeholder. |
| R4 | `feature.yaml` is a registered artifact kind (`feature`, born at version 1, with a structure validator). It replaces `OWNER`, `BASE` and `HEADS`. It records the branch, the base commit and the pushed heads. Two keys are written only by a conversion or a move: `formerly`, the old ids (R9), and `spec`, the feature whose spec this one delivered (R6). |
| R5 | Everything recorded for a feature after its merge is in its `after-merge/` directory: `merged.yaml`, `gate-passes.yaml`, `acceptance.yaml`, `spec-journal.md`, `plan-journal-<plan name>.md` and `usage/<run name>.yaml`. The records of `fr ops` made after the merge, which go to the feature's own plan journal today, go there too. The top-level `ledger/` is gone. A merged head that fr learns only after the merge is written to `merged.yaml`, not to `feature.yaml`. After the merge nothing else in the directory changes, close-out's repriced usage included; `fr validate artifacts` fails naming a merged feature whose other files differ from those at its merge. |
| R6 | One feature directory is one branch, one PR and one merge. `fr run start`, `fr run adopt` and `fr plan create` refuse to build a spec that belongs to another branch's feature, and name epics as the way to deliver one design through several branches. Only a conversion or a move writes the `spec` key, for work already delivered that way. |
| R7 | A spec with no run waits in its own feature directory with no `branch` in `feature.yaml`. The first branch on which fr starts work for that spec (`fr run adopt <spec>`) becomes its owner by recording itself there; the directory keeps its month and name. A second branch is refused, naming the first; when the first was abandoned, `fr run adopt <spec> --take-over` records the new branch instead, and refuses once the first has merged. |
| R8 | An epic is `epics/<name>/` holding `epic.md`, `journal.md` and, once closed, `closed.yaml`. What belongs to no feature is in `repo/`: `legacy-acceptance.yaml`, `evidence/`, `audits/`, `brainstorms/`, `old-plans/` and `formerly.yaml` (the old paths of these files). Neither directory ever freezes. A branch amends a legacy row in its own `acceptance.yaml`, pending until it merges, as today; only an amendment made for no feature is written to `legacy-acceptance.yaml`. The rule for who owns a gated row there stays as `main` has it when this is built (derio-net/super-fr#2005). |
| R9 | Every old id keeps resolving: a feature id (`feat__x`, `moved__x`), a spec, plan, debug-journal or run slug, in a row's `spec:`/`plan:` reference, a journal's `imported=`, an epic's key, a command argument, and an old artifact path written inside a file or cited by a row, evidence included. `formerly` holds them. A journal's id names both of its parts, the one before the merge and the one after it, read in that order. An id that two features hold is refused by name, never guessed. |
| R10 | A new feature's id is `<YYYY-MM>-<name>`, and the same text with `/` after the month is accepted wherever an id is. It is the id of its spec, and of its first run; a second run of the feature adds `--run-2`, which no feature id can end in, and no plan may be named `run-<n>`. A plan's id is `<feature id>--<plan name>`. References are stored in the `-` form, so no reference grammar changes. |
| R11 | Any fr command finds a run, plan, spec or journal by its id from any checkout of the repo, the base clone included (#2007). |
| R12 | Moving or renaming an artifact reopens nothing: an op's closure, its proof, the devops gate's pin and a walk are matched to the plan and op by id, never by the path they were recorded at (#2007). |
| R13 | One module, `fr.artifacts.layout`, decides where every artifact is. It knows two layouts: the clean one for quiet and stealth, today's for `repo`. Every reader and writer asks it, and a tripwire fails any other module of fr that builds or takes apart an artifact path. |
| R14 | `fr placement convert` converts a quiet or stealth branch from the old layout. Without `--yes` it writes nothing and prints what it would do. It joins the parts of one feature into one directory, by the rules in §D, and two features that shared one directory come apart. It is the same engine as the move's. |
| R15 | The conversion deletes nothing and changes no artifact's bytes: every file of the old tree arrives with the same blob id. The exceptions are fr's own bookkeeping (`OWNER`, `BASE`, `HEADS`, `merged.yaml`, the README and a `.gitkeep`), whose content is carried, and a journal that grew after its feature merged, which is split where it grew: the two parts hold exactly the old entries, in order. The `.v1-archive` plans are kept, in `repo/old-plans/`. |
| R16 | The conversion adds one merge commit to the branch, whose first parent is the old tip, and pushes it plainly, never with force. What counts as merged, and the order in which amendments apply, does not change (§E). Reading the branch along first parents never meets a half-converted tree. |
| R17 | Before it pushes, the conversion checks the result against the old branch and refuses on any difference: every file arrived (R15), every old id resolves to the same file, the effective acceptance rows (the ones a gate withholds included), `fr debt`, and the gates each merged run still holds are equal, and `fr validate artifacts` reports no new failure. |
| R18 | The conversion refuses, changing nothing, while the branch holds uncommitted or unpushed work in this clone, or a queue landing or close-out is under way, and names each blocker. It lists the open PRs, because their CI needs the new fr. When the branch moved on the remote meanwhile, it starts again from the new tip. Stopped at any point before its push it leaves the branch as it was, and run again after its push it says there is nothing to do. |
| R19 | The new fr never writes to an unconverted branch: the command refuses and names `fr placement convert`. The one exception is what `fr ops` records in the devops gate (an op's record, a stage's), so that the ops that convert the branch can be recorded (§E). |
| R20 | The new fr still reads an unconverted branch, through a conversion it computes locally and pushes nowhere, and says so in one line. So this PR's CI, `main`'s CI and the release between the merge and the conversion see the same rows and debt as before. No reader knows the old quiet layout. |
| R21 | Work an older fr does after the conversion is never lost and never read half-way. What that fr has not pushed, the new fr folds into the feature's clean directory before its first write for that branch. A feature directory of the old form that did get pushed is named by `fr validate artifacts` and folded the same way. A file that both sides changed is refused by name, and nothing is folded. |
| R22 | `fr placement move --to quiet` and `--to stealth`, `--run`, and `fr placement migrate-branch` write the clean layout. No path under quiet or stealth is named `moved__…`. A run whose branch is the default branch or `fr` is joined to its plan and spec like any other (#1994). |
| R23 | A move or a conversion that stopped can be resumed with the same command: while its state file exists, neither fr's artifact check nor its placement check refuses that command (#1986). |
| R24 | The search and guess code that #1996 added is deleted: `fr.run.held`, `merged.moved_cursors`, the fold's `_moved_owner` and `_synthetic`. A row's owner is the branch in its feature's `feature.yaml` (#1995); it cannot be told, as today, when that feature has no branch or another feature's `spec` key names it. |
| R25 | `README.md` explains this layout to a person who does not use fr, and names the commands that list open features, a feature's state and the debt. `fr status` lists open features first, so that finding one never depends on where it is. |
| R26 | The release scripts and the change-fragment check find a PR's fragment by its branch in the clean layout, and in the old layout when the `fr` commit they read has it. They choose that commit along first parents, so a PR merged before the conversion is read from the old tree. |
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
  paths: {}                       # other old paths: evidence, notes
  acceptance_merged: af00dd22…    # §E, when its rows merged elsewhere than the run
```

A merged feature has `after-merge/merged.yaml`. An unstarted one has neither that nor a
`branch`. Nothing else states the feature's state, so nothing can disagree with it.

A run's folder is its id without the month; a plan's folder is the name given to
`fr plan create`. A converted name is the old slug without its date, and without the type
segment a run id took from its branch.

**Which directory belongs to a branch.** A branch's directory is looked up by `branch:`. When none names it, the first
write makes the directory and pushes that commit at once, through the same write policy as
`fr push`. If the push loses a race, fr fetches and picks the name again; nothing else has
been written yet. Offline, the new directory stays local with a notice, and a clash found at the
later push is refused, naming both branches. `branch:` is text from whoever can push, so it
passes `paths.unsafe_branch` before use, as `OWNER` does. A branch name used again after
its feature merged gets a new directory: the lookup takes the feature that has not merged,
else the newest, and an older one is reached by its own id.

A pull request from a fork has a directory for its change fragment alone. Its `feature.yaml`
carries `fork: <owner>` beside `branch:`, and its name is `<owner>-<name>`. Every lookup,
the release scripts' included, matches the pair, so a fork's branch never finds the
directory of this repository's branch of the same name.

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

**The wave driver.** A directory's owner is unrelated to a batch's claim on an issue
(`fr:claimed`, `fr.triage.claims`), which lives on the forge and does not change. The driver
is a reader of the layout all the same: today it computes a feature's id from the batch's
branch name in three places (`wave_driver_archive.py`, `triage/ledger.py`, `closeout.py`).
Those ask the layout module, which looks the branch up in `feature.yaml`. A
`closeout_hold` event already stored in `judgements.yaml` keeps its old id, which R9 resolves,
so the triage state needs no migration.

First the module appears with today's paths only, and every path construction moves into
it. Nothing visible changes, and the existing tests are the proof: a test may change how it
finds a file, never what it expects. Then the clean layout is added behind it for quiet and
stealth, and the stopgaps of #1996 are deleted. These are separate phases, in that order.

The fold, the debt engine, `plan_sweep` and the gate readers find their files themselves
today, from a repo root. In the mechanical phases they take a layout as an argument: the
features, their owners, where each kind of file is, and at which commit each froze. That is
what lets the same functions answer for the old tree too (§E).

Commit history tells them apart for the reviewer too: the mechanical phases contain no
change of behaviour.

### D. What belongs together (R14, R22)

The move from `repo` and the conversion both start from a list of files with their old ids,
and join them by these rules, first match first:

1. Each run starts a feature. Its branch is the feature's, unless that is the default
   branch or `fr`; then the feature has no `branch` and takes its name from its plan.
   Runs of one branch share a feature only when they built the same spec. Three branches
   here hold two runs each, for two specs: each becomes two features. Their shared old
   feature id then names two, so it resolves only together with the file that is asked for.
2. A plan joins the run that recorded it; else the feature of its spec.
3. A spec joins the run that recorded it or whose plan names it. When several branches
   delivered one spec (three cases here), it joins the branch that wrote it, the earliest,
   and the others get `spec:`.
4. A spec journal, plan journal, usage file, change fragment, step record, rendered PR body,
   shape file and stealth heads file follow the artifact they name. An acceptance fragment follows its spec. An evidence file goes with
   the feature that owns the row citing it, else (cited by legacy rows only, or by none) to
   `repo/evidence/`.
5. A debug journal joins the run whose `emitted: debug:` names it, else a feature whose name and month equal
   its own, else it is its own feature. So are the four older debugging notes.
6. A spec, a plan, a spec journal or an acceptance fragment that nothing above joined is
   its own feature. A spec journal with no spec (seven here) joins a feature of its name and
   month first.
7. `legacy.yaml`, audits, brainstorms and `.v1-archive` plans go to `repo/`.
8. Anything left is an error that names the file. Nothing is filed under a catch-all.

The month is the date in the run's id, else the spec's, the plan's, the journal's, else the
month of the file's first commit. When joined parts each carry a merge record, all are kept
in one `merged.yaml` list, the one of the run's branch last, which is the current one. When a frozen feature's files changed again after its merge, the frozen version takes
its place in the directory; a repriced usage file goes to `after-merge/usage/`, the new
entries of a journal to its `after-merge/` journal, and any other late version to
`after-merge/late/`, and the command names it.

A file that first reached its feature after the merge (the quiet cut-over's own spec and
plan did) has no frozen version there. It takes its role's place, in the version it was
frozen at in the directory it came from, else its first version; a later one goes to
`after-merge/` by the rule above.

**Branch, base and heads.** A joined feature takes `base` and `heads` from the directory that
held its run, alone, so its place in the merge order does not move. Another part's are kept
under `formerly.merge_records`, and no reader judges by them. When one directory comes apart
into two features, both get its whole `base` and `heads`, for the same reason.

This work's own directory, `feat__fr-branch-layout`, converts like the rest.

### E. The switch (R16–R21, R23, R27)

Whether a branch is converted is read from its tree: a `features/<YYYY-MM>/<name>/feature.yaml`
means clean; none of those and an old feature directory means unconverted; neither means
empty, and the first write is clean. There is no marker to go stale.

The engine builds the converted branch as commits in the local object store, and is
deterministic: the same tip gives the same commits. It writes a chain of its own, starting
from nothing: one commit per feature, then one per record made after a merge, in the order
of their original dates, which they keep. The last step is a merge commit with the clean
tree, the old tip as first parent and the chain as second.

**The date of a commit.** A feature's commit carries the date of the commit its part was
frozen at in the old tree, never later than the merge it is judged by. When its rows merged
elsewhere than its run, `acceptance.yaml` gets a commit of its own with its own date. A file
in `after-merge/` gets one commit for each version it had, so an amendment keeps its place.
R17 proves the result: each feature must freeze at the same content as before.

That shape answers each kind of reader. `frozen_commit` asks for the last commit of a
path before a merge, and git follows the chain, the only parent that has the path. A release
asks what the branch was at a time, follows first parents, and gets the old tree whole.
A
reader of every version ever pushed (`ArtifactView.fragment_versions`, for the triage ledger)
still finds the old ones through the first parent, under their old paths, which the layout
module must recognise there. (All three tried on a small repository on 2026-12-13.)

**Rows that merged elsewhere.** The old move filed most specs apart from their run and
dated them by their last amendment, often after the run's merge. Joined, the rows must
neither stop counting as merged nor change their place among the amendments. So
`acceptance_merged` records the merge their old directory stood at, and the fold uses it,
when present, both to freeze `acceptance.yaml` and to order it. `repo/formerly.yaml` holds the
same for `legacy-acceptance.yaml`; an amendment added to that file later is placed by the
`fr` commit that added it, as a ledger's is today. Only a conversion or a move
writes it. R17 compares the resulting rows one by one, contested ones included.

The three users of the engine differ only in what they do with the result:

| Who | Does |
|---|---|
| `fr placement convert --yes` | builds, checks (R17), pushes |
| `fr placement convert` | builds, checks, prints |
| any reader on an unconverted branch | builds once per tip, caches, reads from it |

So what CI reads before the conversion is exactly what the conversion will push.

**What R17 compares with.** A conversion compared with itself would prove nothing, so the
old side is read by other code. `placement/old_layout.py` is a frozen copy of how fr 9.2
finds things in the old tree: which features merged and where each froze, its files, its
ledger, and its rows' owners with the rules of #1996. It implements the same interface as the
layout module, so the fold, debt and gate functions run on it unchanged. A tripwire lets only
the converter and the one writer below import it. The candidate walk on the real branch and the rehearsal op also
ask the last release before this one, installed beside the candidate, for the rows and the
debt of the unconverted branch, and compare its answer with the new fr's after the conversion.

**Why a short window exists.** The merge puts the new fr on `main`, and the release makes it
installable, before the branch is converted. In that window the released fr reads and does
not write. Sessions still on the older fr keep working on the old layout; what they push
before the conversion is converted, and what they do after it is folded in (R21). An open
PR must merge `main` before its CI can read the converted branch.

**What an older fr meets after the conversion.** (Tried on 2026-12-13.) Its push is rejected,
because the branch moved, and it replays its commits. A push of code always appends to
`HEADS`, which is gone, so the replay conflicts and the whole push is refused: the session
must update fr, and the new fr then folds the unpushed commits in. An edit of one old file
replays cleanly, because git follows the rename, and lands in the clean file. A new file or a
new feature arrives in the old form. The row for R21 is walked with the real older fr in all
of these cases. The conversion itself never goes through that replay, which would drop the
merge commit: when it loses a race it builds again from the new tip (R18).

**The exception in R19.** `fr ops` records the result of the rehearsal before the branch is
converted, and the gate records its stages. They go where the older fr puts them, the plan
journal in the feature's old directory, and the conversion carries them to
`after-merge/plan-journal-<plan name>.md`. `ops/placement_writes.py` asks
`old_layout.py` for that path, and nothing else writes the old layout. The gate pushes what it
has recorded before it runs an op, or the conversion would refuse over the gate's own
unpushed commits (R18).

**This run itself** keeps its records with the installed, older fr from start to merge; the
`fr` of its own worktree is only ever the thing under test. Nothing it records needs the
new layout before the conversion.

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
| #2005 | before this | done (PR #2015); R8 keeps its rule |

PRs #2015 and #2011 and the gate fixes (#1983, #1987, #2002, #2003) had all landed by
2026-12-13, so nothing holds the build.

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
        merged.yaml  gate-passes.yaml  acceptance.yaml  usage/
        spec-journal.md  plan-journal-cutover.md
    gates-and-queue/                   a spec nobody started: no branch yet (R7)
      feature.yaml  spec.md  spec-journal.md
repo/                                  belongs to no feature (R8)
  legacy-acceptance.yaml  formerly.yaml  evidence/  audits/  brainstorms/  old-plans/

packages/fr/src/fr/
  artifacts/layout.py                + where every artifact is, for both layouts (R13)
  artifacts/feature_kind.py          + feature.yaml: model, validator (R4)
  artifacts/paths.py                 ~ keeps spaces and refs; loses path building
  placement/convert.py               + the conversion (R14–R21)
  placement/old_layout.py            + frozen finder of the old tree, for R17 and R19
  placement/join.py                  + which files belong together (§D), used by both
  placement/move.py                  ~ writes through join and layout (R22)
  placement/merged.py                ~ loses moved_cursors
  placement/ledger.py                ~ writes to after-merge/ (R5)
  artifacts/view.py                  ~ reads through layout; old paths in history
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
