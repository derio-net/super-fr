---
fr_schema: 2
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
| R2 | Two expected change sets overlap on a path P when both name P (a path-suffix match names one file, as today) or when one names P literally and a glob of the other matches P (`fnmatch.fnmatchcase`, `*` spans `/`); two globs never make an overlap. `batch suggest`, `batch create --wave`, `batch edit --wave` and the dispatch brief read R1's sets, each overlap line names the source of each side (`PR`, `plan` or `cited`), and they still never refuse for an overlap. |
| R3 | In an open wave queue, every unbuilt entry that shares no file with an entry ahead of it comes before every unbuilt entry that does. "Ahead" means a built entry or an unbuilt entry earlier in readiness order, and "shares" is R2's rule over the entries' PR changed files outside generated and version files. Within each group the readiness order (wave-merge-queue R3) stands; a built entry is never moved, a close-out stays last, and an entry whose files are unread overlaps nothing. |
| R4 | The ordering of R3 changes no wave, batch, approval or between-waves queue; fr still never moves a batch between waves by itself. |
| R5 | Under wave-queue-gaps R1's land mode and method (`queue.land: push`, method `merge` or `squash`), the driver trial-merges onto the queue's last standing combination at the start of the pass (its base when none stands) the head of each entry of an open wave queue that is in the queue, neither built nor in this pass's build, and shares a file (R3's rule) with an entry ahead of it. The trial sorts conflicts as the queue's build does (`trial_conflicts` with the repo's `generated:` globs and `mirrors`, queue-followups R4), writes nothing the repo keeps, and runs at most once per (entry head, combination sha) per driver process. |
| R6 | A trial that leaves a path the build would refuse is a conflict met for that entry: the entry is ejected with reason `conflict` and handed back exactly as a conflict met at build (wave-queue-gaps R1–R6): the brief names the stack target, the `conflict` event records `onto`, it spends the hand-back budget, it is re-issued when `onto` stops leading to `main`, and the entry re-enters once its head moves. The eject's detail says the conflict was found by a trial ahead of the build. |
| R7 | A clean trial changes nothing: the entry keeps its place and is built when it reaches the window. A trial git cannot run is a warning said once per (entry, head), and the entry waits as if the trial were clean; it is never held or ejected for it. |
| R8 | Under `queue.land: merge` or method `rebase`, no trial runs. |
| R9 | One port, `QueueAuthority`, decides whether a queue request (`queue add`, `queue remove`, `--preapproved`) is the operator's: `queue add` and `queue remove` ask it for the identity they record, and the driver asks it before it approves a preapproved PR (wave-queue-gaps R13), whose condition "the login that added it is an allowed author of the repo" moves behind it. No other module reads the forge login or the allowed authors to judge a queue request. |
| R10 | The shipped `QueueAuthority` decides as fr does today: the identity is the forge login the command authenticates as, and a request is the operator's when that login is an allowed author of the repo. No behaviour, output or triage-state shape changes. |
| R11 | This spec does not make queue requests operator-only: any session that holds the shared forge credential can add, remove and preapprove, as it can add `approved-fr` today. `fr triage queue add --help` and the fr-triage skill say so and name #1798. #1798 replaces R10's implementation behind R9's port, and any change to what an event records is a triage-state schema change of its own. |
| R12 | `queue add` keeps every refusal of wave-queue-gaps R11: a PR that is not open, whose base is not the default branch, whose branch is in another repository, whose author the repo does not allow, that is already added, or that is fr's own close-out, export, archive or housekeeping entry; and a batch PR without `--preapproved`. |

## Design

### A. Plan files in the expected set (R1, R2)

`wave_overlap.expected_paths` gains a keyword argument
`plan: frozenset[str] | Unread | None = None`. It returns a small `Expected(paths, source)`
value, where `source` is `pr`, `plan` or `cited`. The module stays pure. The command layer
reads plans through `plan_overlap.source_for_clones` / `read_plan_paths`, which follow that
spec's R9 clone rule: the current toplevel's `origin` for the CLI verbs, the driver's
`--checkout` map for the driver. It passes the result in. An `Unread` plan falls back to
cited paths.

`_shared` is replaced by one matcher, `wave_overlap.shared_paths(a, b)`, which is
`same_file` for two literals and `fnmatchcase` for a literal against a glob. `plan_overlap`'s
`_matches` is the same rule, so `plan_overlap` imports the new matcher and drops its copy:
one definition of "overlap" for both reports. `overlap_line` and `overlap_brief_lines` name
each side's source.

### B. Overlap-aware order (R3, R4)

`QueueSnapshot` gains `files: Mapping[str, frozenset[str]]`: entry key to its PR's changed
files with generated and version files left out. The command builds it from facts (the
open-PR join already carries `files`). An entry absent from the map is unread.

In `_entries` (`wave_queue.py:896`), the `fresh` list (unbuilt entries in readiness order)
gets a stable partition. An entry goes to the back group when `shared_paths` finds a file
it shares with any `queued` entry or with an earlier `fresh` entry. `queued` (built) is
untouched, and the close-out's `last` flag still sorts it last. The between-waves branch
(`record.wave is None`) has one entry and is not changed.

### C. Trials ahead of the build (R5–R8)

`QueueSnapshot` gains `trials: Mapping[str, BuildConflict | None]`. It holds only a trial
that left paths; a clean or failed trial is absent. A pure helper,
`queue_handback.trial_wanted(qs, rep, entries, depth) -> list[str]`, names the entries that
R5 covers. It uses `brief_mode` for R8.

The command layer runs `trial_conflicts(checkout, <tip sha>, …)` for each entry it names.
The tip sha is `stack_target(replay(record))`. The command caches the result per
`(head, tip)`, as `_probed` does, and turns a `GitError` into one `queue-warn` per
(entry, head) (R7). Before planning, the command merges `trials` into `conflicts`, with
`BuildConflict.reason` set to `found by a trial merge onto <tip> ahead of the build`. The
R6 loop of `_plan_open` then ejects and hands back these entries with no new code path. The
existing route is the one the bridge audit traced: `queue-eject`, then `_queue_hand_back`,
`handback_onto`, `_conflict` and `_hand_back`. On that route:

- `conflict_decision`'s head skip, the budget, `onto` and `reissue_due` apply unchanged;
- the brief starts with `conflict_brief`'s prefix, so `fr_herdr.managed.HANDBACK_PREFIXES`
  saves it for a managed restart;
- herdr's pending-checkpoint, recovery-HOLD and not-idle refusals hold it as they hold any
  hand-back.

`QueueExecutor._eject` must accept an entry that holds no slot: it records the
`queue_eject` and frees no combination. The plan's first phase checks this against
`queue_exec.py:1588`.

Cost: one scratch-worktree trial per (overlapping waiting entry, head, tip). A queue that
does not move runs none.

### D. One authority for queue requests (R9–R11)

The new module `fr.triage.queue_authority` holds:

```python
class QueueAuthority(Protocol):
    def requester(self) -> str: ...                     # the identity a request records
    def is_operator(self, request: QueueAddEvent | QueueRemoveEvent, repo: str) -> bool: ...

class ForgeLoginAuthority:  # R10: viewer_login + allowed_authors, as today
    ...
```

The changes it needs:

- `triage_queue_cmd.add/remove` take the identity from `requester()`, and the "not an
  allowed author" warning comes from `is_operator`.
- `operator_entries.operator_reads` asks `is_operator` before R13's self-approval.
- The driver builds one `ForgeLoginAuthority` per scope.
- After `arch-triage-ports`, the authority is a member of the driver's ports object.

A tripwire, `tests/unit/test_tripwire_queue_authority.py`, fails when any module but
`queue_authority` calls `viewer_login` or `allowed_authors` while judging a queue request.
It scans `triage_queue_cmd.py` and `operator_entries.py`. `queue add --help` and the fr-triage
skill's queue section gain one sentence: queue requests are not yet operator-only; any holder
of the forge credential can make them; see #1798.

### E. Sequencing

This spec is written against `main` at `fa8534194`. Its plan is implemented only after
both of these batches land on `main`:

- **wave 27, `arch-triage-ports` (#1318).** It moves every command-layer effect of the
  triage driver into one ports object. The trial merge (§C), the plan reads (§A) and the
  authority (§D) are effects of that kind, so they are written against the ports object it
  creates, not against `triage_batch_cmd.py` as it stands today.
- **wave 28, `queue-followups-2`**, which runs after `arch-triage-ports`:
  - #1739 makes `wave_overlap` compare repo names without case. §A rewrites the same
    function.
  - #1785 skips the test of a lone combination whose tree is equal to a tested commit's
    tree. §C trials against the same combinations and must not undo that saving.
  - #1772 resolves the single-repo driver's defaulted clone. §A's driver-side plan read
    goes through the same `path_of`.
  - #1742 makes `import` take the drive lock. It does not interact, but it ships in the same
    batch.

When this work is batched, its batch carries `after: queue-followups-2`. The plan records the
`main` sha it was written against, and re-checks every file:line cited here once those
batches have landed.

### F. Line budgets

`triage_batch_cmd.py` and `batch_drive.py` are held modules
(`test_tripwire_module_budget.py`). New code goes into `queue_handback.py` (`trial_wanted`),
`wave_overlap.py`, the new `queue_authority.py` and the ports object. Neither held module
grows past its budget.

## Design shape

```text
packages/fr/src/fr/
  triage/
    wave_overlap.py      ~ expected_paths(plan=…) -> Expected(paths, source); shared_paths (one matcher)
    plan_overlap.py      ~ _matches -> wave_overlap.shared_paths
    wave_queue.py        ~ QueueSnapshot.files, .trials; _entries: stable partition (R3)
    queue_handback.py    + trial_wanted(qs, rep, entries, depth)          (R5, R8)
    queue_authority.py   + QueueAuthority, ForgeLoginAuthority             (R9, R10)
    operator_entries.py  ~ R13 self-approval asks is_operator
    queue_exec.py        ~ _eject accepts an entry with no slot
  commands/
    triage_queue_cmd.py  ~ requester()/is_operator; --help names #1798    (R11)
    (driver ports, after arch-triage-ports) ~ plan reads, trials, authority
plugins/super-fr/skills/fr-triage/SKILL.md ~ one sentence: not yet operator-only (#1798)
tests/unit/test_tripwire_queue_authority.py +
```

```text
pass ─▶ files, trials (command, via ports) ─▶ _entries: built | clean-fresh | overlapping-fresh
                                         └▶ trials ∪ conflicts ─▶ R6 eject loop ─▶ hand-back (unchanged path)
```

## Out of scope

- Making queue requests or `approved-fr` operator-only: #1798.
- Lifting any `queue add` refusal (operator decision).
- Slot hand-backs under `queue.land: merge` or method `rebase`. They keep naming
  `origin/<default>` (wave-queue-gaps R1). This repo lands by push with `merge`.
- Moving batches between waves, or holding a dispatch because of an overlap.
- The live walk of wave-queue-gaps (`wave-queue-gaps-live`), which stays on #1677.

## Verification

strategy: candidate
- queue-overlap-plan-paths: none — proven by the CI suite: the pure `wave_overlap` over fixture facts and plan reads, and the CLI verbs over a fixture clone.
- queue-overlap-order: none — proven by the CI suite over the pure planner.
- queue-trial-handback: none — proven by the CI suite over real bare git remotes, a fake forge and a fake messenger.
- queue-request-authority: none — proven by the CI suite and the authority tripwire; R10 changes no behaviour.
- queue-overlap-live: live — only a real wave shows an overlapping entry briefed by a trial before its build, landing with no second conflict.

gate: queue-overlap-live=tester

## Test Plan

1. Post-merge, live: in a wave on this repo with two batches whose PRs share a file and really conflict, the later one is ordered behind the non-overlapping entries and is handed back by a trial (the eject detail names the trial) before it is built. After its session merges the named slot, it lands with no second hand-back. (row `queue-overlap-live`)
