---
fr_schema: 3
---
# Wave merge queue: overlap that changes the queue, and one authority for queue requests

Issue: derio-net/super-fr#1677 (the residual of it). Builds on spec
`2026-11-24-wave-queue-gaps-design.md` (PR #1688, merged 2026-11-26), spec
`2026-11-25-wave-plan-file-overlap-design.md` and spec `2026-11-27-queue-followups-design.md`.
Related: #1798.

## Background

#1677 asked for three things. PR #1688 shipped all three, from spec `2026-11-24-wave-queue-gaps`:

1. **Hand-backs onto the slot ahead.** A conflict hand-back names the stack target, not
   `origin/main`. It is re-issued when that target stops leading to `main`, and a head that
   carries an ejected combination is reset (R1–R6, `fr.triage.queue_handback`).
2. **Overlap reports.** `batch suggest`, `create --wave`, `edit --wave` and the dispatch brief
   report batches of one wave whose expected change sets overlap (R7–R10,
   `fr.triage.wave_overlap`).
3. **Operator entries.** `fr triage queue add|remove --pr <n> [--preapproved]` puts any open,
   trusted, same-repo PR into the queue (R11–R16, `commands/triage_queue_cmd.py`,
   `fr.triage.operator_entries`).

#1677 is still open because PR #1688 carries `gate:tester` and the row
`wave-queue-gaps-live` is `walk-owed`. That walk stays #1677's job; this spec does not
replace it.

The gaps that remain:

- **Overlap changes nothing.** Both overlap computations are advisory by design. One is
  `wave_overlap.expected_paths` (`wave_overlap.py:31`): PR files, else cited paths. The other
  is `plan_overlap` (the plans' `files:`, shown by `fr triage check` and the board); its spec's
  R8 says "no dispatch, merge, drive pass or approval changes because of it". So:
  - **Expected sets ignore plans.** `wave_overlap` never reads the plan files that
    `plan_overlap` reads. A dispatched batch with no PR yet is compared by the paths its
    issues happen to cite.
  - **Queue order ignores overlap.** The queue orders entries only by readiness
    (`_by_readiness`, `wave_queue.py:519`; `_entries`, `:896`). An entry that overlaps one
    ahead of it can sit in front of entries that overlap nothing. When its conflict ejects
    it, every combination behind it is rebuilt and tested again.
  - **Conflicts surface late.** A conflict between two queued entries is found only when the
    later one is built (`queue_exec.build`). With `queue.depth: 3`, an entry fourth in line
    waits a whole CI cycle or more before its session hears of a conflict that a trial merge
    could show at once. `trial_conflicts` (`batch_merge.py:285`) already does that trial
    merge, for the default branch only (its docstring: "Not modelled: … a merge onto an
    earlier entry").
- **Operator-only is not real.** The operator and every agent session share one forge
  login. `queue add` records the login the command authenticates as
  (`triage_queue_cmd.py:209`). The driver self-approves a preapproved PR when that login is an
  allowed author (wave-queue-gaps R13). So any session can add and preapprove a PR. #1798
  owns the real fix: a credential or signature that sessions cannot reach. Today the
  operator-identity decisions are spread across the verb and `operator_entries`, so #1798 has
  no single place to make it.

The operator settled four things for this spec:

- the scope is the residual gaps above;
- overlap feeds plan files into the expected set, orders overlapping entries behind the
  others, and briefs early only on a real trial-merge conflict, not on overlap alone;
- operator-only is deferred to #1798, behind one port, with no interim guard;
- `queue add` keeps every refusal it has.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A batch's expected change set is, in order of preference: its PR's changed files when a PR exists; else the union of the `files:` of every phase of the plan its run records on its dispatch branch, read as `fr.triage.plan_overlap` reads it (wave-plan-file-overlap R1, R2, R9), when that read succeeds; else the paths its members cite (wave-queue-gaps R7). Paths that match the repo's `generated:` globs or `version.files` are left out, as today. |
| R2 | Two expected change sets overlap on a path P when one of three things holds. First, both name P literally: two paths name one file when they are equal, or, when either side's set came from cited paths, when one is a path suffix of the other (`same_file`, as today). Second, one names P literally and a glob of the other matches P under `plan_overlap`'s rule: `fnmatch.fnmatchcase`, `*` spans `/`, a `**/` may match no directory, and only `*` and `?` make a glob. Two globs never make an overlap. `fr triage check` and the board therefore report exactly what they report today. `batch suggest`, `batch create --wave`, `batch edit --wave` and the dispatch brief read R1's sets, each overlap line names the source of each side (`PR`, `plan` or `cited`), and they still never refuse for an overlap. |
| R3 | In an open wave queue, every unbuilt entry that shares no file with an entry ahead of it comes before every unbuilt entry that does. "Ahead" means a built entry or an unbuilt entry earlier in readiness order, and "shares" is R2's rule over the entries' PR changed files outside generated and version files. Within each group the readiness order (wave-merge-queue R3) stands. A built entry is never moved, a close-out is the last entry whatever it shares, and an entry whose files are unread overlaps nothing. |
| R4 | The ordering of R3 changes no wave, batch, approval or between-waves queue; fr still never moves a batch between waves by itself. |
| R5 | Under wave-queue-gaps R1's land mode and method (`queue.land: push`, method `merge` or `squash`), a pass's plan requests a trial for each batch entry of an open wave queue that is in the queue, outside the build window (`entries[:depth]` before this pass's landing), and shares a file (R3's rule) with an entry ahead of it. A trial merges the entry's head onto the pass's stack target, the commit a hand-back made in that pass would name (wave-queue-gaps R1), and sorts conflicts as the queue's build does (`trial_conflicts` with the repo's `generated:` globs and `mirrors`, queue-followups R4). It writes nothing the repo keeps, and runs at most once per (entry head, target sha) per driver process. Non-batch entries are never trialled. |
| R6 | A later pass uses a trial result only while the entry's head and the pass's stack target both equal the ones the trial ran on. Under that rule, a trial that left a path the build would refuse is a conflict met for that entry: it is ejected with reason `conflict` and handed back as a conflict met at build is (wave-queue-gaps R1–R6). The brief names the stack target, which is the commit the trial merged onto; the `conflict` event records it as `onto`; the hand-back spends the budget; it is re-issued when `onto` stops leading to `main`; and the entry re-enters once its head moves. The eject's detail names the conflicted paths and adds `(found by a trial merge onto <sha> ahead of the build)`. |
| R7 | A trial conflict that shares a path with a conflict met earlier in the same pass, at build or by a trial, is not ejected. The entry keeps its place, and the same rule is applied to it again on the next pass. So the entries conflicting on one path are handed back one per pass, in queue order, and none is left ejected without a brief. |
| R8 | A clean trial changes nothing: the entry keeps its place and is built when it reaches the window. A trial git cannot run is a warning said once per (entry, head), and the entry waits as if the trial were clean; it is never held or ejected for it. Under `queue.land: merge` or method `rebase`, no trial is requested. |
| R9 | One port, `QueueAuthority`, makes the two queue-request decisions that a forge identity decides today. The first is the identity that `queue add` and `queue remove` record. The second is whether the adder of a preapproved PR is the operator, which is the wave-queue-gaps R13 condition "the login that added it is an allowed author of the repo". The trust check of a PR's own author (wave-queue-gaps R11, R12) is not a queue-request decision and stays where it is. |
| R10 | The shipped `QueueAuthority` decides as fr does today: the identity is the forge login the repo's client authenticates as, and a request is the operator's when that login is an allowed author of the repo in the facts of the current pass. The R13 check is asked at the place it is asked today, in the same reason order, so no behaviour, output or triage-state shape changes. |
| R11 | This spec does not make queue requests operator-only. Any session that holds the shared forge credential can add, remove and preapprove, as it can add `approved-fr` today. `fr triage queue add --help` and the fr-triage skill say so and name #1798. #1798 replaces R10's implementation behind R9's port, and any change to what an event records is a triage-state schema change of its own. |
| R12 | `queue add` keeps every refusal of wave-queue-gaps R11: a PR that is not open, has a base other than the default branch, comes from a branch in another repository, has an author the repo does not allow, is already added, or is fr's own close-out, export, archive or housekeeping entry; and a batch PR without `--preapproved`. |

## Design

### A. Plan files in the expected set (R1, R2)

A new module, `fr.triage.path_match`, holds `plan_overlap`'s `Unread`, `_is_glob` and
`_matches` (moved, re-exported from `plan_overlap`) and one matcher:

```python
def shared_paths(a: Expected, b: Expected) -> tuple[str, ...]
```

It uses literal equality, plus `same_file` when either side is `cited`, and the glob rule.
`plan_overlap._shared` and `wave_overlap._shared` both call it. For two plan sides it is
`plan_overlap`'s rule exactly. Both overlap modules import `path_match`, and neither imports
the other, so there is no cycle.

`wave_overlap.expected_paths(batch, judgements, facts, plan=None)` returns
`Expected(paths, source)`, with `source` one of `pr`, `plan` or `cited`. `wave_overlaps`,
`overlap_lines` and `overlap_brief_lines` take
`plans: Mapping[str, frozenset[str] | Unread] = {}`, keyed by batch id, and the module stays
pure. A batch absent from the map, or `Unread`, falls back to cited paths.

Who reads the plans:

- `batch suggest`, `create` and `edit` (`triage_batch_cmd.py`, the `overlap_lines` call sites)
  read through `plan_overlap.source_for_clones(Path.cwd(), None)`, as `fr triage check` does
  (`triage_cmd.py:894`), for the batches whose stage is `dispatched` or `pr-open`;
- `dispatch_batch` reads through the checkout it already holds, and passes the map to
  `batch_dispatch.render_brief`, which passes it to `overlap_brief_lines`.

### B. Overlap-aware order (R3, R4)

`QueueSnapshot` gains `files: Mapping[str, frozenset[str]]`: entry key to its PR's changed
files, with generated and version files left out. It comes from the open-PR join
(`LivePr.files`), through a new driver-`Snapshot` field and one line in
`batch_drive.queue_snapshot`. An absent key is unread.

`_by_readiness` (`wave_queue.py:519`) takes an optional `behind: frozenset[str]`, the keys
that overlap an entry ahead. Its sort key becomes
`(c.last, c.key in behind, at is None, …)`, so the close-out stays last whatever it
shares. `_entries` computes `behind` for the `fresh` list in readiness order: a key is in it
when `shared_paths` finds a file it shares with a `queued` entry or with an earlier `fresh`
entry not in `behind`'s back group. `queued` keeps its order. The between-waves branch has
one entry and is not changed.

### C. Trials ahead of the build (R5–R8)

A trial is planned in one pass and used in a later one. Only the planner knows the entry
order, the window and the stack target, and the command layer does the git work.

1. **Plan.** After `target = aimed(qs, rep, valid)` (`wave_queue.py:980`),
   `queue_handback.trial_actions(qs, rep, entries, target, wave)` emits one
   `queue-trial` action for each entry R5 names: `batch`, `head`, `base=target sha`. It emits
   nothing when `brief_mode` is `main` (R8), or when `qs.trials` already holds a result for
   that `(head, target)`. `queue-trial` joins `QueueActionKind`. It is not a report kind.
2. **Run.** `QueueExecutor.execute` passes a `queue-trial` to a new port,
   `QueuePorts.trial(action) -> tuple[str, ...] | None`. That port wraps `trial_conflicts`
   onto `action.base`, with the driver's `_probed`-style cache keyed by `(head, base)`. It
   returns `None` for a `GitError`, which is said once per (entry, head) (R8).
3. **Use.** The command keeps the results in a process map,
   `(batch, head, target) -> paths`, and passes it to the next pass's snapshot as
   `QueueSnapshot.trials`, through the driver `Snapshot` like `queue_conflicts`. Before the
   R6 loop, `_plan_open` turns each result whose head is the live head and whose target is
   this pass's `target` into a `BuildConflict(head, paths, reason=<R6 detail>, onto=target)`,
   added to the loop's conflicts after the build conflicts. A trial result whose target or
   head moved is ignored, and step 1 requests it again (R6).
4. **One per path per pass (R7).** In the R6 loop, a trial conflict whose `paths` share a path
   with an entry in `earlier` is skipped (`continue`, not ejected). An ejected trial conflict
   then goes through the existing route: `queue-eject`, `_queue_hand_back`, `handback_onto`,
   `_conflict`, `_hand_back`. On that route:
   - `conflict_decision`'s head skip, the budget, `onto` and `reissue_due` apply unchanged;
   - the brief starts with `conflict_brief`'s prefix, so
     `fr_herdr.managed.HANDBACK_PREFIXES` saves it for a managed restart;
   - herdr's pending-checkpoint, recovery-HOLD and not-idle refusals hold it as they hold any
     hand-back.
   
   `replay` already records an eject for a never-built entry, and the entry re-enters once
   its head moves (`wave_queue.py:677-732`, `:912-916`). Only batch entries are trialled
   (R5), so `_eject`'s `QueueEntryRef(batch=key)` fallback (`queue_exec.py:1591`) is right
   for every trial eject.

Cost: one scratch-worktree trial per (overlapping waiting batch entry, head, target). A
queue that does not move runs none.

### D. One authority for queue requests (R9–R11)

The new module `fr.triage.queue_authority` holds:

```python
class QueueAuthority(Protocol):
    def requester(self, repo: str) -> str: ...      # the identity a request on *repo* records
    def is_operator(self, adder: str, repo: str, facts: Facts) -> bool: ...

class ForgeLoginAuthority:
    """R10: viewer_login through the repo's own client (one per host, cached);
    the adder in allowed_authors(repo, facts)."""
```

The authority holds no facts. Callers pass the facts of the current pass, so a driver that
builds it once per scope still decides on fresh facts.

The changes it needs:

- `triage_queue_cmd.add/remove` take the identity from `requester(repo)`, and the
  "not an allowed author" warning comes from `is_operator`;
- `operator_entries._preapprove` replaces its adder comparison (`operator_entries.py:336`) with
  `is_operator`, at the same place and in the same reason order (R10);
- after `arch-triage-ports`, the driver's authority is a member of the ports object.

A tripwire, `tests/unit/test_tripwire_queue_authority.py`, checks two things:

- `viewer_login` is not called in `triage_queue_cmd.py` or `operator_entries.py`;
- `_preapprove` compares no adder against `allowed_authors`.

The PR-author `distrust`/`allowed_authors` checks stay where they are and are not judged.
`queue add --help` and the fr-triage skill's queue section gain one sentence: queue requests
are not yet operator-only; any holder of the forge credential can make them; see #1798.

### E. Sequencing

This spec is written against `main` at `fa8534194`. Its plan is implemented only after
both of these batches land on `main`:

- **wave 27, `arch-triage-ports`** (member #1520, under the architecture umbrella #1318). It
  moves every command-layer effect of the triage driver into one ports object. The trial port
  (§C) and the authority (§D) are effects of that kind, so they are written against the ports
  object it creates.
- **wave 28, `queue-followups-2`**, which runs after `arch-triage-ports`:
  - #1739 makes `wave_overlap` compare repo names without case. §A rewrites the same
    function.
  - #1785 skips the test of a lone combination whose tree is equal to a tested commit's
    tree. §C trials against the same targets and must not undo that saving.
  - #1772 resolves the single-repo driver's defaulted clone. §C's trial port reads through
    the same `path_of`.
  - #1742 makes `import` take the drive lock. It does not interact, but it ships in the same
    batch.

The batch, its wave and its members are taken from the live triage state, not the committed
copy, so the plan confirms them there. When this work is batched, its batch carries
`after: queue-followups-2`. The plan records the `main` sha it was written against, and
re-checks every file:line cited here once those batches have landed.

### F. Line budgets

`triage_batch_cmd.py` and `batch_drive.py` are held modules
(`test_tripwire_module_budget.py`). This change adds a few lines to both: the driver
`Snapshot` fields and their `queue_snapshot` lines in `batch_drive.py`, and the call sites and
the trial port in `triage_batch_cmd.py`. New logic goes into `queue_handback.py`,
`path_match.py`, `wave_overlap.py` and `queue_authority.py`. If a held module has no room,
code moves out to the module the architecture report names. No budget is raised.

### G. Docs

`docs/explainers/fr-wave-driver.md` says "fr guesses a batch's files from its pull request,
or else from the paths its issues name". That page gains the plan source (R1), the order rule
(R3) and trial hand-backs (R5–R7). `docs/explainers/fr-triage.md` changes or bumps its
`reviewed` stamp.

## Design shape

```text
packages/fr/src/fr/
  triage/
    path_match.py        + Unread, _is_glob, _matches (moved from plan_overlap); shared_paths   (R2)
    plan_overlap.py      ~ _shared via path_match; re-exports the moved names
    wave_overlap.py      ~ expected_paths -> Expected(paths, source); plans map through every surface (R1, R2)
    batch_dispatch.py    ~ render_brief(plans=…) -> overlap_brief_lines
    wave_queue.py        ~ QueueSnapshot.files, .trials; _by_readiness(behind=); R6 loop takes trial conflicts, one per path (R3, R6, R7)
    queue_handback.py    + trial_actions(qs, rep, entries, target, wave)              (R5, R8)
    queue_exec.py        ~ queue-trial -> QueuePorts.trial
    batch_drive.py       ~ Snapshot.queue_files, .queue_trials -> queue_snapshot (held)
    queue_authority.py   + QueueAuthority, ForgeLoginAuthority                       (R9, R10)
    operator_entries.py  ~ _preapprove asks is_operator, same place and order
  commands/
    triage_queue_cmd.py  ~ requester(repo)/is_operator; --help names #1798           (R11)
    triage_batch_cmd.py  ~ suggest/create/edit/dispatch pass plans; trial port, result map (held)
plugins/super-fr/skills/fr-triage/SKILL.md ~ one sentence: not yet operator-only (#1798)
docs/explainers/fr-wave-driver.md ~ plan source, order rule, trial hand-backs; fr-triage.md stamp
tests/unit/test_tripwire_queue_authority.py +
```

```text
pass N:  plan ─▶ queue-trial(batch, head, target) ─▶ QueuePorts.trial ─▶ results[(batch, head, target)]
pass N+1: snapshot.trials ─▶ _plan_open: same head & target? ─▶ conflicts (after build ones)
                                                         └▶ shares a path with an earlier one? keep place
                                                         └▶ else queue-eject ─▶ hand-back (unchanged path)
```

## Out of scope

- Making queue requests or `approved-fr` operator-only: #1798.
- Trials of non-batch entries (operator, close-out, export, archive, housekeeping): their hand-back is a Need (wave-queue-gaps R6).
- Lifting any `queue add` refusal (operator decision).
- Slot hand-backs under `queue.land: merge` or method `rebase`. They keep naming
  `origin/<default>` (wave-queue-gaps R1). This repo lands by push with `merge`.
- Moving batches between waves, or holding a dispatch because of an overlap.
- The live walk of wave-queue-gaps (`wave-queue-gaps-live`), which stays on #1677.

## Verification

strategy: candidate
- queue-overlap-plan-paths: none — proven by the CI suite: the pure `wave_overlap` over fixture facts and plan reads, and the CLI verbs over a fixture clone.
- queue-overlap-order: none — proven by the CI suite over the pure planner, including a close-out that shares no file while another entry does.
- queue-trial-handback: none — proven by the CI suite over real bare git remotes, a fake forge and a fake messenger, including two trial conflicts on one path in one pass and a target that moved between the trial and its use.
- queue-request-authority: none — proven by the CI suite and the authority tripwire; R10 changes no behaviour.
- queue-overlap-live: live — only a real wave shows an overlapping entry briefed by a trial before its build, landing with no second conflict.

gate: queue-overlap-live=tester

## Test Plan

1. Post-merge, live: in a wave on this repo with two batches whose PRs share a file and really conflict, the later one is ordered behind the non-overlapping entries and is handed back by a trial (the eject detail names the trial) before it is built. After its session merges the named slot, it lands with no second hand-back. (row `queue-overlap-live`)
