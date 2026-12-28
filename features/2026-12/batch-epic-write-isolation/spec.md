---
fr_schema: 4
---

# Epic writes beside other sessions' unpublished work

## Problem

Under quiet and stealth every epic is in one shared directory, `epics/`, on the placement
branch. All sessions of a host share one worktree of that branch. `fr.epic.root.commit_epic`, the
one writer of that directory, builds its change in this worktree, so it first needs the worktree
at the published tip. `_to_tip` refuses when the worktree holds any commit that is not on the
remote (`packages/fr/src/fr/epic/root.py`).

Every step of every run commits to that worktree and is published later. During a wave there is
almost always such a commit, so no epic can be written: no decision, no save, no create, no close.
The refusal proposes to push or drop the commits, which are another session's. A second guard,
`fr_worktree_lock`, refuses as well while the tip is a run's unpublished step boundary.

The epic change itself does not need the shared worktree. It needs the published tip.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | Under quiet and stealth, every write to the epic root (`fr epic create`, `save`, `close --yes`, `publish --yes`, `fr journal add` and `resolve` with `--scope epic`, and `fr migrate artifacts --yes` for the epic root) succeeds while the shared placement worktree holds unpublished commits, staged changes, changed or untracked files, or an unfinished rebase or merge that touch no file of the epic being written. A run's unpublished step boundary at the tip is such a commit. |
| R2 | Such a write publishes exactly one commit, whose parent is the published tip it was checked on and whose changes are the epic files it wrote. It publishes no other local commit. |
| R3 | An epic write changes no unpublished commit of the shared worktree (each keeps its id and its place on the local branch), no index entry and no file that differs from the last commit there. This holds when the write lands, when it is refused and when it fails. |
| R4 | After an epic write landed beside unpublished commits, the session that owns them publishes them with its ordinary command (`fr push`, or a run's own publication, a step boundary included), and both changes are then on the remote. This holds also while the shared worktree has uncommitted changes, as long as the new tip changes none of the same files; for one it does change, the push refuses and names the file. |
| R5 | A write is refused, with nothing written, when the shared worktree holds an unpublished change of the same epic: an uncommitted change or an unpublished commit below `epics/<slug>/`. The refusal names the epic, and the commit or the file. Unpublished changes of other epics do not refuse it. A write of several epics (the migration) is refused when one of those it changes has such a change. |
| R6 | The guarantees of a write stay as they are: its checks run against the published tip it builds on; a write fr builds itself is built and checked again on the new tip when the remote moved, at most three attempts; `fr epic save` makes one attempt and refuses when the epic changed on the published tip since the copy was taken; any refusal or failure leaves no epic change, committed or not, in the shared worktree or on the remote, and the edited copy stays. Two writers on one host take turns. |
| R7 | When the shared worktree holds no unpublished commit after a write landed, it is moved forward to the new tip, as today, keeping uncommitted changes. When it cannot move forward, the write still counts as landed. |
| R8 | A reader of an epic (`fr epic check`, `status`, `render`, `publish`, the `close` preview, `fr journal render` and `check` with `--scope epic`, and an `epic:<slug>` reference) reads the epic and its journal as last fetched from the placement branch when the shared worktree does not hold that version yet, also when it holds unpublished commits. An epic with an unpublished change of its own in the shared worktree is read there, as today. Features, specs and runs are read where they are read today, unpublished ones included. A reader creates no worktree and changes no ref. |
| R9 | `fr epic close` without `--yes` and `fr epic publish` are not refused for unpublished work that R1 allows. The close preview is judged on the fetched tip, and names an unpublished change of the same epic (R5) as a refusal. |
| R10 | Under stealth R1 to R9 hold for the tracking clone. An epic write or an epic read there does not replay, rebase or push the clone's unpublished commits; the next command that records feature work does that, as today. |
| R11 | The private checkout a write uses is removed when the write ends, also after a refusal or an interrupt. One left by a killed process is removed by the next epic write. It runs no hook of the repository. No message fr prints names a path inside it, a refusal raised by a check during the write included. |
| R12 | `docs/epics.md` describes this: where a write is made, what refuses it, what a read shows, and that nobody has to push or drop another session's commits. |

## Design

### The write

`commit_epic(repo_root, build, message, retry=...)` keeps its signature and its callers. What
changes is where *build* runs.

1. Find the shared home (`home`): the `fr` worktree, or the tracking clone. `home` answers this
   shared place also when it is asked inside the block below. Under stealth, when the tracking clone
   is there, the space is computed without the sync that `stealth_space(create=True)` does (R10).
   The privacy check stays.
2. Make a private checkout: a detached linked worktree of the placement repository, in the
   temporary directory, at the last-fetched tip. This happens before the lock is taken, because a
   checkout of this repo's `fr` branch (4,600 files) takes about two seconds.
3. Take the placement worktree's lock alone. The boundary guard of `fr_worktree_lock` protects a
   tip nobody may append to, and an epic write appends nothing to the local branch. So the lock is
   taken through a new `quiet.worktree_held`, the public name for the bare `_exclusive`.
4. For each attempt: fetch; move the private checkout to the fetched tip; run *build* there; refuse
   an unpublished change of a touched epic (R5); commit in the private checkout (hooks off, signing
   as configured); push that commit with `push_ref_cas` against the tip.
5. On a landed push, update the tracking ref and move the shared worktree forward when it can be
   (R7): it holds no commit the remote lacks, no rebase or merge is in progress, and no
   publication of a boundary is unconfirmed. Otherwise leave it as it is.
6. On a refusal or a failure nothing has to be taken back in the shared worktree, so `_put_back`
   goes away. The private commit is unreachable and git collects it.

The other session's commits then stand beside the new tip. That is the state another host's push
already creates, and `fr push` handles it: `_atomic_push` finds the branch moved and `replay`
puts the commits on the new tip. A step boundary is replayed the same way
(`fr.git_policy.boundaries.verify_replay`).

`replay` refuses today while the shared worktree has any uncommitted change to a tracked file. A
fast-forward push did not meet that check, and a push after an epic write does. The replay builds
its commits as git objects, and `vouch.move` then refuses exactly the uncommitted files that the
move would overwrite, by name. So `replay` asks only whether a rebase or a merge is in progress, and
leaves the files to `move` (R4).

### Where *build* reads

The builders do not only write below the directory they are given. `check_epic`, `close_plan`, the
journal engine and the migration runner find their files through the layout of the product
checkout. So the write says for its duration, in this process, that the product checkout's space is
in the private checkout: a context variable in `fr.artifacts.paths` (`moved_space`). It holds the
space, the private checkout, and the name of the pushed branch's tracking ref.

- The space's root is the private checkout under quiet, and `<private checkout>/<target-dir>` under
  stealth. It names no feature, as the placement worktree's own does.
- A writer's path: `space_for` answers the moved space first.
- A reader's path: `reader_layout` answers the layout over the moved space first, before it looks at
  a CI event, at the product's HEAD or at an answer that an open `one_reader_layout` holds. So the
  builders read the private checkout in CI and from a detached product checkout too.
- `own.pushed_name` takes the tracking ref from the moved space, because the private checkout is on
  no branch.

What a builder reads must be found inside the block, in each attempt:

- `fr epic save` compares the epic at the commit its copy came from with the epic at the private
  checkout's HEAD, which is the tip of this attempt. Today it asks the shared worktree's HEAD.
- `fr journal add|resolve --scope epic` look up the journal's path in the check that runs in *build*,
  not before the write.

`pending_change` goes away. `pending_on(root, slug)` asks the shared worktree, never the private one,
whether it holds an unpublished change of that epic. `commit_epic` asks it for every epic the build
changed. `close_plan` asks it for its epic in place of `pending_change`, so the preview names the
same refusal.

The same block, without a commit, serves the close preview and the migration's look at links
(`at_tip`, which replaces `to_tip`).

`fr epic publish` keeps the path of the chart it read. Its `save` compares the text with the
chart at the tip inside *build* and writes the file *build* names, not the path it read.
`can_save` no longer asks that the shared worktree be an ancestor of the tip or that the whole epic
root be clean, only R5's question.

**Messages (R11).** An exception that leaves the block has the private checkout's path in its
arguments replaced by the shared worktree's path, in one place, where the block ends. A path a
builder returns, and the migration's report, are given the same way.

### What a read shows

`fr.placement.unconverted._reader_layout` gives the layout of the shared worktree. When the
worktree's HEAD is not the fetched commit, and the `epics/` trees of the two differ, the layout gets a
second root, used for epics alone: a temporary directory that holds `epics/<slug>/...` as published.
An epic with an unpublished change of its own is copied there from the shared worktree instead (R8).

Because the second root also starts at `epics/`, a file in it has the same name as on the branch.
`CleanLayout` answers from it wherever it answers for epics: `epic_root`, `path`, `held`, `emitted`
and `links` for the epic kinds, and `name_of` and `id_of` for a path below it. The guard against links
(`unlinked`) judges such a path from the second root. `paths.epic_read_root` is the reader layout's
`epic_root`, and `fr epic publish` names its chart with `name_of`, not relative to the space's root.

The copy is made once per process for one state of the two commits and the local changes, and removed
as the module's other copies are. When HEAD is the fetched commit, which is read from the ref files,
no git process is started.

`fr journal render|check --scope epic` find the journal through the reader's layout, so they neither
sync a tracking clone nor read an older copy.

### Not changed

The `repo` placement, `fr epic edit` (it already reads the tip), the push of feature work and its
vetting, the replay, and the wave driver.

## Design shape

```diff
  packages/fr/src/fr/
    epic/
      root.py             # commit_epic: private checkout, build, compare-and-swap push
-       _to_tip, _put_back, to_tip, pending_change
+       at_tip            # a block in which the product checkout's space is the fetched tip
+       pending_on        # the unpublished change of one epic in the shared worktree (R5)
        save              # the stale check asks the attempt's tip
      publish.py          # save writes the file build names; can_save asks pending_on
      close.py            # close_plan asks pending_on
    artifacts/
      paths.py            # space_for
+       moved_space       # answers another space for one checkout, for a block
      clean_layout.py     # epic kinds answered from a second root when there is one
    placement/
      quiet.py            # fr_worktree_lock
+       worktree_held     # the lock without the boundary guard
      stealth.py          # stealth_space
      own.py              # pushed_name of a moved space
      unconverted.py      # the reader's layout; the copy of the published epics/
+   scratch.py            # a detached temporary worktree and the removal of stale ones
    archive_preview.py    # uses scratch.py
    git_policy/push.py    # replay leaves uncommitted files to vouch.move
    commands/
      epic_cmd.py         # the close preview inside at_tip
      journal_cmd.py      # an epic's journal path found inside the write; reads through the reader's layout
      migrate_cmd.py      # the epic root's migration inside at_tip
+ tests/scenarios/epics-pending.sh
```

```mermaid
sequenceDiagram
  participant B as session B (epic write)
  participant P as private checkout
  participant S as shared fr worktree
  participant R as remote fr
  Note over S: holds A's unpublished commit
  B->>S: take the lock
  B->>R: fetch
  B->>P: move to the fetched tip, build, check, commit
  B->>S: does it hold an unpublished change of this epic?
  P->>R: push one commit if the tip is unchanged
  B->>S: move forward only if it holds nothing unpublished
  Note over S: A's commit, index and files as they were
  S->>R: later, A's fr push replays A's commit and publishes it
```

## Verification

strategy: candidate
- epic-write-beside-pending: candidate — `tests/scenarios/epics-pending.sh` walks the installed candidate on a quiet and a stealth fixture repo: pending work, another epic's write, the refusal for the same epic, a rejected push, a refusal that names no temporary path, then the owner's own push beside an uncommitted file
- epic-write-races: none — integration tests in CI run two local writers at once and move the remote between build and push on real git fixtures, and show no lost or doubled entry and the refused stale save
- epic-read-published: candidate — the same scenario reads the entry back with `fr journal render` and `fr epic check` while the other session's commit is still unpublished

R12 is held by `fr docs check`: `docs/epics.md` covers `fr/epic/**` and `epic_cmd.py`.

## Out of scope

- The wave driver, and how feature work is published.
- Two people who edit the same epic at once: the second save is refused, as today.
- `FR_EPICS_DIR` of `fr settings paths` keeps naming the shared worktree's directory.

## Test Plan

Nothing to walk: every behaviour shows on disposable repositories before the merge.
