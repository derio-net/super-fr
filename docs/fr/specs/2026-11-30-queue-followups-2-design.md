---
fr_schema: 3
---
# Wave queue follow-ups 2: the clone is the default checkout, a proven merge ref is not re-tested, case-blind overlap, import takes the pass lock

## Background

Batch `queue-followups-2` (super-fr#1772, #1785, #1739, #1742) collects four defects the wave
driver and its merge queue showed this week.

**The default checkout (#1772).** `fr triage batch drive` for a single-repo scope with no
`--checkout` stores that repo's clone as `None` (`fr.triage.checkouts.checkout_map`,
`out.setdefault(scope.target.lower(), None)`). Dispatch reads `None` as "the working
directory's git toplevel" (`make_checkout(None)` is `Checkout.at(None)`). Other readers read
it as "no clone": `ReachMixin.cursor_at` (`triage/wave_driver_reach.py`,
`has_clone = self.path_of(pr.repo) is not None`), `plan_overlap.source_for_clones`
(`checkouts.get(...)` → `"no clone of {repo} here"`), and the queue's run lookup in
`wave_driver_queue.py` (`find_run(...) if clone is not None else None`). So every delivered
batch PR of such a driver is held "approved, not delivered: no clone of <repo> to read the run
cursor from", for good. Starting the driver with `--checkout <repo>=<path>` fixed it at once.

The same issue reports two smaller faults from that run:

- After every landing, `QueueExecutor._land` (`triage/queue_exec.py`) reads each landed PR
  back once and says "the forge did not mark #N merged". GitHub marks a PR merged a few
  seconds after the merge commit's push lands, so this is a false alarm on almost every
  landing.
- `QueueBlock.release` (`triage/model.py`) defaults to `workflow`. A repo that cuts no
  releases and leaves `release:` out has its drained hold wait for a release that never
  comes. The queue's next wave cannot open, and the Need that says so
  (`wave_queue._plan_releasing`) comes only after `release_wait_hours` (6 h by default).

**A proven merge ref is re-tested (#1785).** The queue always waits for CI on the
combination it built (`queue_exec.build`, `read_slots`), because checks are keyed on commit
shas. When an entry is first in its queue and `main` has not moved since the PR's last
push, the combination is GitHub's PR merge ref (`refs/pull/N/merge`) with other commit
metadata: the same parents and the same tree. The PR's CI has already tested that tree.
The second run costs one full CI cycle (about 4 minutes) per such landing: the last batch
of most waves, close-outs included. The `base_sha` that `commit_checks` reports is the PR's base as
it is now, not the base CI merged with (`real_ghrestclient._pr_base_sha`), so it cannot
witness the tested tree alone; §D says what can.

**Case-sensitive overlap (#1739).** `wave_overlap.wave_overlaps` skips a pair of batches when
`x.repo_name != y.repo_name`. That is the case bug #1695 fixed in a sibling module: two
batches of one repo whose ids spell it differently are never compared.

**Import under a running driver (#1742).** `fr triage state import`
(`commands/triage_state_cmd.py`, `state_sync.import_state`) writes the scope's state
directory with no lock. The export-drift stop tells the operator to run a targeted
`import --only` while the driver keeps running (`state_sync.drift_stop_text`). So the import
can interleave with a pass's own writes to the same files. `drive.lock` serialises drivers
only.

## Requirements

| ID | Requirement |
|---|---|
| R1 | `build_driver` (used by `batch drive`, `drive pass` and `batch merge`) resolves a single-repo scope's clone once, at startup, when `--checkout` does not name the scope's repo. The clone is the working directory's git toplevel when that clone's `origin` is the scope's repo. The map the driver holds has a path or no entry for each repo, never `None`. Every reader of `path_of` / `checkout_paths` then treats the resolved clone as it treats an explicit `--checkout`. That includes the cursor read, plan overlap, the queue's run lookup, the forge-policy read (now `local_policy` from the clone) and the close-out trackers' root. |
| R2 | Under `--yes`, when the scope's repo has a batch to drive and R1 finds no git toplevel, a clone or `origin` that git could not read, or a clone whose `origin` is not the scope's repo, the verb refuses at startup (exit 2). It names the cause (git's own reason when git refused the read, never "in no git clone") and `--checkout <owner>/<repo>=PATH`. Without `--yes`, or with no batch of the repo to drive, it refuses nothing: the repo gets no entry, and plan mode stays lenient as `_reader` documents. An explicit `--checkout` keeps today's checks. |
| R3 | With R1, a single-repo driver started from its clone with no `--checkout` reads a delivered batch PR's run cursor from that clone and admits the PR to its queue, as it does with an explicit `--checkout`. |
| R4 | After the queue lands entries, a PR the forge does not yet report merged is read again, up to 3 reads in all, 2 seconds apart (through an injectable sleep). A PR that is still not reported merged is said as "#N not yet marked merged (read again next pass)", never "the forge did not mark #N merged". The next pass's read-back pause keeps its meaning. The read again runs on every later pass, whatever the queue's phase and whether anything lands, until the last landing's PRs all read merged: after a wave's last landing nothing waits on it, so a PR that still reads unmerged is a Need that names the forge-side remedy ("check the PR (on Gitea, enable autodetect manual merge)") without pausing anything. |
| R5 | `queue.release` in `.fr/triage.yaml` has no default: a block that leaves it out is "unstated", which behaves as `workflow`. The facts file carries an unstated release as `null`, so the facts schema moves to 23 and the reader accepts 3–23. |
| R6 | While a repo's queue is releasing and its `queue.release` is unstated, the driver shows a Need at once, not after `release_wait_hours`. The Need says the queue waits for a release workflow and names both fixes: `release: none` for a repo that cuts no releases, or `release: workflow` with a workflow that runs on pushes to `fr-hold/**`. A stated `workflow` keeps today's Need after `release_wait_hours`. |
| R7 | `fr triage check` lists each collected repo whose `queue:` block leaves `release:` out, naming the line to add. It still exits 0. |
| R8 | The merge-ref witness: a standing combination is proven by its PR's CI when R8e turns the witness on and every condition below holds. |
| R8a | It is its queue's first entry: its parent is the queue's base, and `origin/<default>`, fetched now, is that parent. |
| R8b | The queue's own events show `main` read the parent at a time T: the latest `queue_land` whose `main` is the parent, else the `queue_open` of a queue whose base is the parent. With neither, there is no witness. |
| R8c | `refs/pull/<n>/merge`, fetched now, has exactly the parents (parent, entry head), and its tree equals the combination's tree. The PR head is still the entry's head. |
| R8d | On the entry head, the gate checks pass the same rule the slot uses (`slot_check` over the same required names) and read green. Every gate check is a check run of an Actions run whose event is `pull_request` and whose `created_at` is at or after both T and the committer date of the merge-ref commit read in R8c. Each such run's `pull_requests` lists this PR alone, and its entry for the PR names the repo's default branch as the base (an entry with no base is not). No other PR of the repository, open or closed, has the entry PR's head branch: GitHub fills a run's `pull_requests` by matching the head branch, so a run another PR on the same head triggered (against another base, closed since) would list this PR alone. A status context, any other event, an earlier run, a merge-ref commit date that cannot be read, another PR on the head branch, or a list of those PRs that cannot be read means there is no witness. |
| R8e | The witness is opt-in per repo: `queue.trust_merge_ref: true` in the repo's `.fr/triage.yaml`, default `false`. A repo turns it on only when every workflow that reports a gate check tests the merge commit on a `pull_request` run (`actions/checkout`'s default ref, `GITHUB_SHA`), never the PR head. While it is off the driver reads no merge ref and proves nothing: every slot waits for its own checks. The key rides in the facts file's `queue:` block (schema 23, still unreleased). |
| R9 | A combination proven by R8 is green for the queue's plan, so it lands without waiting for its own CI, unless its own checks already read failing. The proof is made again on every pass: a `queue_trusted` event never makes a slot green by itself, because the state branch is unprotected and `fr triage state import` writes it. A failed forge or git read, a missing merge ref, or any unmet condition leaves the slot to its own checks, as today; a failed read is said once per repo and cause. The combination is still pushed to its slot and still lands as today. |
| R10 | The first time a pass with `--yes` proves a combination, the driver records a `queue_trusted` event on the queue record and says one line naming the slot, the tree, the merge-ref commit and T. The event holds `at`, `slot`, `sha` (the combination), `tree`, `source` (the merge-ref commit), `head`, `base`, `since` (T) and the gate check names. A pass without `--yes` reports the proof and writes nothing. The event is an audit record only: a later pass proves the combination again (R9), and a proof of a combination the record already holds an event for writes no second event and says no line. The judgements schema moves to 16: every engine write stamps 16, as for every earlier bump, and the reader accepts 1–16. |
| R11 | `wave_overlaps` compares two batches' repo names without regard to case, so batches of one repo whose ids spell it differently are checked for overlap. |
| R12 | One state-write lock per scope state directory serialises the driver and `fr triage state import`. It is keyed on the state directory's resolved path, and its file lives outside the state directory. `one_pass` holds it under `--yes` for the whole pass: lease and state fetch, `run_pass`, and the pass record and state push. That covers the host loop, the cloud `drive pass` and each pass of `batch merge --yes`. Every other driver write of a state-ref file holds it for itself: a lease renewal outside a pass (the host loop's wait, the cloud wake's lease-only renewals), the lease release, `drive record` (its fetch, record and push), a stopped driver's board, and the state-ref fetch and push a driver command under `--yes` runs when it starts and ends. The driver's takes are re-entrant within one thread, so a write inside a pass takes nothing more. `driver.yaml` and the failure ledger are no state-ref files and no import touches them: they take no lock. `fr triage state import`, targeted or not, takes it before it reads or writes any state file. Its state-ref fetch, the import and its push all run while it holds the lock. |
| R13 | A taker that finds the lock held prints once who holds it, then waits. An import waits up to `--wait` seconds (default 600). A driver pass waits up to 600 seconds; on timeout it is a transient pass failure (`state-lock`), handled as each caller handles one today (`batch merge` stops with exit 2). A lock whose exclusion probe times out or fails cannot be confirmed: a transient `state-lock` failure for a pass, a refusal (exit 2) for an import. An import that times out refuses (exit 2), naming the holder, with no state file changed. A lock the filesystem does not enforce refuses at once (exit 2), never waits. With no other holder, the lock is taken at once. The export-drift remedy text stays the same. |

## Design

### A. The default checkout (R1–R3)

`build_driver` (`commands/triage_batch_cmd.py`) calls `checkout_map`, which no longer
writes `None`: it returns `dict[str, Path]` with the scope's repo absent when not named.
For a `repo`-kind scope whose repo is absent, `build_driver` takes `_default_toplevel()`
and checks `origin_repo()` against `scope.target` (case-blind). A match is stored as the
repo's path. A miss under `yes` with a batch of the repo in `names` is `_fail` with the
cause and the `--checkout <target>=PATH` remedy. Otherwise it is left absent. The types of
`WaveDriver.checkout_paths` and `DriverState.checkout_paths` become `dict[str, Path]`, so
mypy shows every reader that assumed `None` meant the toplevel. `path_of` stays
`Path | None`, where `None` now means only "no entry", which `unclone_reasons` and the
readers' "no clone" reasons already describe.

The readers that change behaviour for a defaulted driver are listed in R1. Each now acts as
it does for an explicit `--checkout`. The forge-policy read moves from `remote_policy`
(default branch, through the forge) to `local_policy(path)`, as explicit checkouts already
do. A test pins it. `loop_command`'s `toplevel` argument keeps printing the resolved path.

Tests:
- A single-repo `--yes` drive with no `--checkout`, from a fixture clone whose PR head carries
  a cursor at `deliver: done`, admits the PR (`queue-open`), never `no-clone` (R3).
- The no-clone and wrong-origin refusals under `--yes` (R2).
- Plan mode outside a clone does not refuse (R2).
- The policy source is the clone (R1).

### B. Landing read-back (R4)

`QueueExecutor._land` passes `read_back_split` through a helper, `settled_read_back`.
For up to 3 reads in all, it re-reads only the PRs still unmerged, sleeping 2 s between
reads through a `sleep` port on `QueuePorts` (default `time.sleep`; tests pass a recorder).
Its wording becomes `; #N not yet marked merged (read again next pass)`. The next-pass
pause in `gate` is unchanged: by then the forge has had a whole pass interval.

### C. Release stated (R5–R7)

`QueueBlock.release: Literal["workflow", "none"] | None = None`. `queue_config` maps `None`
to `workflow` for the executor, and `QueueConfig` gains `release_stated: bool`.
`_plan_releasing` adds an immediate `queue-need` when `release_stated` is false and the
release is not `none`. The stated-`workflow` path is unchanged. `FACTS_SCHEMA` moves to
23. A facts file written before 23 carries `workflow` in full and reads as stated; the
next collect rewrites it. `fr triage check` adds a `queue release unstated` line per repo
whose `facts.config[repo].queue` has `release is None`.

### D. The merge-ref witness (R8–R10)

GitHub attaches a `pull_request` check run to the PR head, not to the merge commit it
tested. The `base_sha` it reports is the PR's base as it is now, not the base CI merged
with (`real_ghrestclient._pr_base_sha`). So the witness pins time instead. `main` only
moves forward, so if it read the parent at T and reads it now, it read the parent for the
whole time between. A `pull_request` run created at or after T was triggered while the
base was the parent, and so tested the merge (parent, head). A re-run keeps its original
`created_at`, so a re-run of an older event is refused too. T comes only from the queue's
own recorded events, never from a commit date.

GitHub recomputes `refs/pull/<n>/merge` asynchronously after a base push, and again when
the PR is retargeted. A `pull_request` run created just after T (a `labeled` or
`ready_for_review` event, say) may have checked out the stale merge (old base, head), and
the merge ref is only later rewritten to (parent, head) with the tree the witness compares.
So each qualifying run must also be created at or after the committer date of the merge-ref
commit fetched now: GitHub writes that commit, so a run created after it checked out it or
a later identical one. The same bound closes a retarget: `run_prs` names the PR, not its
base, and a retarget after the run rewrites the merge ref after the run was created.
GitHub fills a run's `pull_requests` by matching its head branch, not from the event that
triggered it: a writer could open PR m on PR n's head against another base, trigger a
`pull_request` run on m (it tests merge(X, head)), close m, and the run then lists n alone.
So the prover reads every PR of the repository with n's head branch, open or closed
(`list_prs_by_head`; a fork's PR is no peer, since GitHub never matches its run to this
repo's head), and proves nothing unless n is the only one; an unreadable list, or one as
long as the read's cap, proves nothing. Each record also carries `run_pr_bases`, the base
each `pull_requests` entry names, and n's must be the default branch. The
date is read through the driver's checkout (`committed_at`, git's `%cI`) and parsed with
`timestamps.parse_aware`; a read that fails, or a date that does not parse to an aware
time, proves nothing. The bound is enforced only: the `queue_trusted` event keeps `since`
as T and gains no field.

`commit_checks` records gain `run_created_at` (the Actions run's `created_at`, "" when
none) and `run_pr_bases` (each listed PR's base branch, by number) in both GitHub clients. A pure function in a new module `fr/triage/queue_trust.py`:

```python
def merge_ref_proof(combo, number, entry_head, default_now, since, merge_ref, tree, head_checks,
                    required, default_branch, peers) -> Proof | None
```

`merge_ref` is `(sha, parents, tree, committed) | None`, read through the driver's checkout
(`fetch_ref` of `refs/pull/<n>/merge`, `parents`, `tree_of`, and `committed_at` parsed to an
aware time, None when it does not parse). `since` is T from the queue
record (R8b). `head_checks` is `commit_checks(repo, entry_head)`. It returns `None` on any
unmet R8 condition, and otherwise the proof (source sha, tree, since, check names).
`slot_check` stays the one green rule.

`read_slots` (`queue_exec.py`) gains an optional `prove` callback. For a combination whose
own verdict is pending, it calls `prove`, every pass. On a proof it returns the slot as
`green`, along with the proofs not yet recorded. `wave_driver_queue.py` supplies the
callback only for a repo whose `queue.trust_merge_ref` is true (R8e), and passes its
say-once report so a failed read is said once per repo and cause. Under `yes` it records each new proof as a `QueueTrustedEvent` through the queue
writer after the snapshot read, then says the line. Without `yes` it only says the line.
The snapshot's `queue_records` are the ones loaded before the write. A `queue_trusted`
event is an audit record: it never makes a slot green, because the state branch it lives on
is unprotected and an import writes it, so a planted event would land code no CI tested.

`QueueTrustedEvent(kind="queue_trusted", at, slot, sha, tree, source, head, base, since,
checks)` joins the `QueueEvent` union. `JUDGEMENTS_SCHEMA` becomes `Literal[16]`,
`JUDGEMENTS_READS` gains 16, `Judgements.schema_`'s accepted values gain 16, and the stamp
comment says what 16 added. `batch._rewrite` keeps stamping `JUDGEMENTS_SCHEMA` on every
write.

**Cost, stated.** The combination is still pushed to `fr-queue/**`, so its own CI still runs.
What R9 saves is the wait, about one CI cycle of wall clock per lone landing. In a repo whose
CI has a `landed` lane (this one), the main push of a combination that landed before its
own `fr-queue` run passed does not qualify for that lane and runs in full. CI minutes do
not fall and can rise. Wall clock is what #1785 asked to save.

### E. Case-blind overlap (R11)

`wave_overlap.py:75` compares `x.repo_name.lower() != y.repo_name.lower()`. A test builds
two batches of one repo whose ids spell the repo name in different cases.

### F. The state-write lock (R12, R13)

`fr/triage/operation_lock.py` gains `state_write_lock(target, *, wait, say, what)`. It sits
on `fr.file_lock`, under the same root as `replacement_scope_lock` (`$FR_TRIAGE_LOCK_DIR`,
default `~/.cache/fr/triage-locks/`), named `<sha256 of the directory's identity>.state.lock`, with a
holder note (`pid`, `what`, `since`) beside it so a waiter can name the holder. It retries a
non-blocking take every 0.5 s while `fr.file_lock` says "locked", and raises at once on
any other `FileLockError` (an unenforced lock). Lock order: `drive.lock` is taken before it,
import takes only it, and `replacement_scope_lock` never nests with it, so no cycle exists.

- `one_pass` wraps its whole body in the lock under `yes` (`what="driver pass"`, wait 600).
  A timeout or an unconfirmed lock raises `TransientPassFailure("state-lock", …)`, and an
  unenforced lock raises `DriverRefusal`. The host loop, `drive pass` and `batch merge`
  (which runs each pass through `one_pass`) already map both.
- The driver's other state-ref writes take `driver_state_lock` (same wait) for themselves:
  `WaveDriver.take_lease`/`save_pass`/`release_lease`, the cloud wake's lease-only
  renewals, `drive record`, `_stop`'s board and the supervisor's, and
  `resolve_state_dir(..., locked=yes)`'s fetch and push. A driver take nested in a driver
  hold of the same thread is a no-op (a thread-local mark; flock itself is not re-entrant);
  an import's `state_write_lock` neither reads nor sets the mark.
- The key is the state directory's identity (`st_dev`, `st_ino`; a directory that does not exist
  yet is keyed on its resolved path, and no take creates it), so a symlink or a case-differing spelling on a case-insensitive
  filesystem is one lock. Contention is `fr.file_lock.FileLockHeld`; a probe that times out
  or fails is `FileLockUnconfirmed`; the holder note is written atomically and a note
  whose pid is gone names no holder.
- `import_command` calls `resolve_state_dir(..., sync=False)`, takes the lock
  (`what="state import"`, `--wait`, default 600), then runs `_sync_with_ref`'s fetch, the
  import and the push inside it. A refusal raises before any state file is read.

A driver pass that runs `post_merge` can hold the lock for minutes. An import's `--wait`
covers that.

## Design shape

```text
packages/fr/src/fr/
  triage/
    checkouts.py           ~ checkout_map: dict[str, Path], never None          (R1)
    wave_driver.py         ~ checkout_paths: dict[str, Path]                     (R1)
    wave_driver_ports.py   ~ DriverState types follow                            (R1)
    wave_driver_reach.py   ~ policy/cursor read the resolved clone               (R1)
    wave_driver_queue.py   ~ supplies `prove`; records queue_trusted under --yes (R8-R10)
    queue_trust.py         + merge_ref_proof (pure)                              (R8)
                           ~ peers on the head branch; run_pr_bases names default (R8d)
    queue_exec.py          ~ settled_read_back + sleep port; read_slots(prove=);
                             queue_config.release_stated                         (R4, R9, R5)
    wave_queue.py          ~ _plan_releasing: immediate Need when unstated        (R6)
    wave_overlap.py        ~ repo_name compared case-blind                        (R11)
    operation_lock.py      ~ + state_write_lock(target, wait, say)                (R12, R13)
    model.py               ~ QueueBlock.release optional; QueueTrustedEvent;
                             FACTS_SCHEMA 23; JUDGEMENTS_SCHEMA 16                (R5, R10)
    check.py               ~ "queue release unstated" line                       (R7)
  commands/
    triage_batch_cmd.py    ~ build_driver resolves the default clone or refuses;
                             one_pass holds state_write_lock under --yes         (R1, R2, R12)
    triage_state_cmd.py    ~ import: resolve unsynced, lock, sync+import+push     (R12, R13)
  real_ghrestclient.py     ~ commit_checks records run_created_at, run_pr_bases  (R8d)
.fr/triage.yaml            ~ queue.trust_merge_ref: true (this repo's CI tests the merge) (R8e)
```

```text
slot verdict, per pass
  own checks failing ............................ failing   (as today)
  own checks green .............................. green     (as today)
  queue.trust_merge_ref false ................... pending   (as today)
  first entry, main == parent now, queue event T,
    merge ref (parent, head) with the same tree,
    head gates green, pull_request runs of this PR
    alone, against the default branch, created
    >= max(T, merge-ref commit date), no other PR
    on the head branch                             green (+ queue_trusted once, --yes)
  anything else, or a read failed ............... pending   (as today)
```

## Verification

strategy: none
settle.conflicts: report — batch queue-followups-2: the wave driver owns this PR's mergeability
settle.ci: report — batch queue-followups-2: the wave driver owns this PR's CI

- drive-default-checkout: none — (R1–R3) CI unit tests: a single-repo drive with no --checkout admits a delivered PR; the no-clone and wrong-origin refusals under --yes; plan mode outside a clone; the policy read from the clone.
- queue-land-readback: none — (R4) CI unit tests over `_land` with a fake forge that reports merged on the second read, and one that never does.
- queue-release-stated: none — (R5–R7) CI unit tests over `_plan_releasing`, `queue_config` and `fr triage check` with stated and unstated release.
- queue-merge-ref-trust: none — (R8–R10) CI unit tests over `merge_ref_proof` (each guard, including a run created before T, a run created before the merge-ref commit (a stale merge or a retarget) and a non-`pull_request` run), `read_slots`, the driver recording `queue_trusted` once under --yes and never in plan mode, plus the judgements schema round trip.
- wave-overlap-case-blind: none — (R11) a CI unit test over `wave_overlaps` with mixed-case repo names.
- state-import-pass-lock: none — (R12, R13) CI unit tests: an import waits for a held lock, then proceeds; one times out and refuses with nothing written; an unenforced lock refuses at once; `one_pass` holds the lock across lease, pass and save, and a timeout is a transient `state-lock` failure.

## Test Plan

None: every requirement is proven by CI tests before merge; no row needs a released build.

## Out of scope

- Landing GitHub's merge-ref commit itself, and a tree→verdict cache of the queue's own
  combinations (#1785's proposals 2 and 3).
- Locking `fr triage state export` and `fetch` by hand against a running driver.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-30-queue-followups-2 | `derio-net/super-fr` | `2026-11-30-queue-followups-2` | — |
