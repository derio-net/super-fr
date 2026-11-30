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
of most waves, close-outs included. fr already reads which base a PR's check tested:
`commit_checks` returns a `base_sha` per check (`ghclient.py`; the `tests: ci` witness in
`run/ci_evidence.py` records it).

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
| R1 | A single-repo `fr triage batch drive` (and every verb that builds the wave driver) with no `--checkout` for the scope's repo resolves that repo's clone once, at startup, to the working directory's git toplevel. The map the driver holds has a path for every repo and never `None`. |
| R2 | When R1's resolution finds no git toplevel, or finds a clone whose `origin` is not the scope's repo, the verb refuses at startup (exit 2), names the cause, and names `--checkout <owner>/<repo>=PATH`. An explicit `--checkout` keeps today's checks. |
| R3 | With R1, a single-repo driver started from its clone with no `--checkout` reads a delivered batch PR's run cursor from that clone and admits the PR to its queue, as it does with an explicit `--checkout`. |
| R4 | After the queue lands entries, a PR the forge does not yet report merged is read again, up to 3 reads in all, 2 seconds apart (through an injectable sleep). A PR that is still not reported merged is said as "#N not yet marked merged (read again next pass)", never "the forge did not mark #N merged". The next pass's read-back pause keeps its meaning. |
| R5 | `queue.release` in `.fr/triage.yaml` has no default: a block that leaves it out is "unstated", which behaves as `workflow`. The facts file carries an unstated release as `null`, so the facts schema moves to 23 and the reader accepts 3–23. |
| R6 | While a repo's queue is releasing and its `queue.release` is unstated, the driver shows a Need at once, not after `release_wait_hours`. The Need says the queue waits for a release workflow and names both fixes: `release: none` for a repo that cuts no releases, or `release: workflow` with a workflow that runs on pushes to `fr-hold/**`. A stated `workflow` keeps today's Need after `release_wait_hours`. |
| R7 | `fr triage check` lists each collected repo whose `queue:` block leaves `release:` out, naming the line to add. It still exits 0. |
| R8 | The merge-ref witness: a standing combination is proven by its PR's CI when every one of these holds. It is its queue's first entry (its parent is the queue's base). `refs/pull/<n>/merge`, fetched now, has exactly the parents (base, entry head). Its tree equals the combination's tree. The PR head is still the entry's head. On the entry head, the gate checks pass the same required-checks rule the slot uses (`slot_check` over the same names) and read green. Every gate check there reports a `base_sha`, and each equals the combination's parent. |
| R9 | A combination proven by R8 is green for the queue's plan, so it lands without waiting for its own CI, unless its own checks already read failing. A failed forge or git read, a missing merge ref, or any unmet condition leaves the slot to its own checks, as today. |
| R10 | The first time a combination is proven, the driver records a `queue_trusted` event on the queue record and says one line naming the slot, the tree and the merge-ref commit. The event holds `at`, `slot`, `sha` (the combination), `tree`, `source` (the merge-ref commit), `head`, `base` and the gate check names. A later pass reads the event and does not prove the combination again. The judgements schema moves to 16 and the reader accepts 1–16. A writer writes 16 only when it records such an event. |
| R11 | `wave_overlaps` compares two batches' repo names without regard to case, so batches of one repo whose ids spell it differently are checked for overlap. |
| R12 | One state-write lock per scope state directory serialises the driver and `fr triage state import`. Every driver pass that writes (`--yes`) holds the lock for the whole pass. Every `fr triage state import`, targeted or not, takes it before it reads or writes any state file. The lock file lives outside the state directory. |
| R13 | An import that finds the lock held prints once who holds it and waits for up to 10 minutes. It then proceeds, or refuses (exit 2) naming the holder, with no state file changed. An import with no driver running takes the lock at once. The export-drift remedy text stays the same. |

## Design

### A. The default checkout (R1–R3)

`build_driver` (`commands/triage_batch_cmd.py`) calls `checkout_map`, then, for a
`repo`-kind scope with no explicit entry, replaces the defaulted `None` with
`_default_toplevel()`. When that returns `None`, or the clone's `origin_repo()` is not
`scope.target` (case-blind), it calls `_fail` with the cause and the
`--checkout <target>=PATH` remedy. `checkout_map` stops writing `None`. It returns
`dict[str, Path]` and leaves the scope's repo absent when it is not named. `build_driver`
is the only place the default is resolved. The type of `WaveDriver.checkout_paths`,
`DriverState.checkout_paths` and `path_of` becomes `dict[str, Path]` / `Path | None`
(`None` now only means "a repo the driver has no entry for", which `unclone_reasons`
already explains). mypy then shows any reader that still assumes `None` means the
toplevel. `loop_command`'s `toplevel` argument keeps working: it prints the resolved path.

A test drives a single-repo scope with no `--checkout` from a fixture clone whose PR head
carries a cursor at `deliver: done`. It asserts the PR is admitted (`queue-open`), not
held `no-clone` (R3). Tests for R2 cover the no-clone and wrong-origin refusals.

### B. Landing read-back (R4)

`QueueExecutor._land` passes `read_back_split` through a small helper, `settled_read_back`.
For up to 3 reads in all, it re-reads only the PRs still unmerged, sleeping 2 s between
reads through a `sleep` port on `QueuePorts` (default `time.sleep`; tests pass a recorder).
Its wording becomes `; #N not yet marked merged (read again next pass)`. The next-pass
pause in `gate` is unchanged: by then the forge has had a whole pass interval.

### C. Release stated (R5–R7)

`QueueBlock.release: Literal["workflow", "none"] | None = None`. `queue_config` maps `None`
to `workflow` for the executor, and `QueueConfig` gains `release_stated: bool`.
`_plan_releasing` adds an immediate `queue-need` when `release_stated` is false and the
release is not `none`. The stated-`workflow` path is unchanged. `FACTS_SCHEMA` moves to
23, `FACTS_READS` to `range(3, 24)`. A facts file written before 23 carries `workflow`
in full and reads as stated; the next collect rewrites it. `fr triage check` adds a
`queue release unstated` line per repo whose `facts.config[repo].queue` has
`release is None`.

### D. The merge-ref witness (R8–R10)

A pure function in a new module `fr/triage/queue_trust.py`:

```python
def merge_ref_proof(combo, entry_head, queue_base, merge_ref, head_checks, required) -> Proof | None
```

`merge_ref` is `(sha, parents, tree) | None`, read through the driver's checkout
(`git fetch origin refs/pull/<n>/merge`, `rev-parse`, `tree_of`, `parents`). `head_checks`
is `commit_checks(repo, entry_head)`. It returns `None` on any unmet R8 condition, and
otherwise the proof (source sha, tree, check names). `slot_check` is the one green rule.
`read_slots` gains a `prove` callback. For a combination whose own verdict is not green and
not failing, and that has no `queue_trusted` event, it calls `prove`. On a proof it returns
the slot as `green` and hands the proof back, so the driver records a `QueueTrustedEvent`
through the queue writer and says the line. A combination with a `queue_trusted` event
reads green from the event while its own checks are not failing.

`QueueTrustedEvent(kind="queue_trusted", at, slot, sha, tree, source, head, base, checks)`
joins the `QueueEvent` union. `JUDGEMENTS_SCHEMA` moves to 16 and `JUDGEMENTS_READS` gains
16. The writer stamps 16 only when a `queue_trusted` event is present, so state that holds
none stays readable by a 15-only `fr`. The schema gate that refuses a newer file is the
existing one.

The combination is still pushed to its slot, and the push still starts CI on it. Only the
wait is saved. What lands is unchanged.

### E. Case-blind overlap (R11)

`wave_overlap.py:75` compares `x.repo_name.lower() != y.repo_name.lower()`. A test builds
two batches of one repo whose ids spell the repo name in different cases.

### F. The state-write lock (R12, R13)

`fr/triage/operation_lock.py` gains `state_write_lock(target, *, wait: float, say)`. It
sits on `fr.file_lock`, under the same lock root as `replacement_scope_lock`
(`$FR_TRIAGE_LOCK_DIR`, default `~/.cache/fr/triage-locks/`), named
`<sha256(target)>.state.lock`, and records the holder (`pid`, `what`) beside the lock so a
waiter can name it. It retries a non-blocking take every 0.5 s until `wait` runs out.
`WaveDriver.run_pass` holds it (wait 0: a pass that finds an import running waits out
the pass interval like any skipped pass, and says so once) when `yes`.
`triage_state_cmd.import_command` holds it with `wait=600` around `import_state`.

## Design shape

```text
packages/fr/src/fr/
  triage/
    checkouts.py           ~ checkout_map: dict[str, Path], never None          (R1)
    wave_driver.py         ~ checkout_paths: dict[str, Path]                     (R1)
    wave_driver_ports.py   ~ DriverState types follow                            (R1)
    wave_driver_execute.py ~ run_pass holds state_write_lock under --yes         (R12)
    wave_driver_queue.py   ~ read_slots gets `prove`; records queue_trusted      (R8-R10)
    queue_trust.py         + merge_ref_proof (pure)                              (R8)
    queue_exec.py          ~ settled_read_back + sleep port; read_slots trusts;
                             queue_config.release_stated                         (R4, R9, R5)
    wave_queue.py          ~ _plan_releasing: immediate Need when unstated        (R6)
    wave_overlap.py        ~ repo_name compared case-blind                        (R11)
    operation_lock.py      ~ + state_write_lock(target, wait, say)                (R12, R13)
    model.py               ~ QueueBlock.release optional; QueueTrustedEvent;
                             FACTS_SCHEMA 23; JUDGEMENTS_SCHEMA 16                (R5, R10)
    check.py               ~ "queue release unstated" line                       (R7)
  commands/
    triage_batch_cmd.py    ~ build_driver resolves the default clone or refuses  (R1, R2)
    triage_state_cmd.py    ~ import holds state_write_lock (wait 600 s)           (R12, R13)
```

```text
slot verdict, per pass
  own checks failing ............................ failing   (as today)
  own checks green .............................. green     (as today)
  queue_trusted event for this sha .............. green
  first entry, merge ref (base, head), same tree,
    head gates green on base_sha == parent ...... green + record queue_trusted
  anything else, or a read failed ............... pending   (as today)
```

## Verification

strategy: none
settle.conflicts: report — batch queue-followups-2: the wave driver owns this PR's mergeability
settle.ci: report — batch queue-followups-2: the wave driver owns this PR's CI

- drive-default-checkout: none — (R1–R3) CI unit tests: a single-repo drive with no --checkout admits a delivered PR, and the no-clone and wrong-origin refusals.
- queue-land-readback: none — (R4) CI unit tests over `_land` with a fake forge that reports merged on the second read, and one that never does.
- queue-release-stated: none — (R5–R7) CI unit tests over `_plan_releasing`, `queue_config` and `fr triage check` with stated and unstated release.
- queue-merge-ref-trust: none — (R8–R10) CI unit tests over `merge_ref_proof` (each guard), `read_slots` and the driver recording `queue_trusted` once, plus the judgements schema round trip.
- wave-overlap-case-blind: none — (R11) a CI unit test over `wave_overlaps` with mixed-case repo names.
- state-import-pass-lock: none — (R12, R13) CI unit tests: an import waits for a held lock, then proceeds; one times out and refuses with nothing written; a pass holds the lock.

## Test Plan

None: every requirement is proven by CI tests before merge; no row needs a released build.

## Out of scope

- Landing GitHub's merge-ref commit itself, and a tree→verdict cache of the queue's own
  combinations (#1785's proposals 2 and 3).
- Locking `fr triage state export` and `fetch` by hand against a running driver.
