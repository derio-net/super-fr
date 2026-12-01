---
fr_schema: 3
---
# Driver: the post-merge restart spares fresh sessions; an operator entry that closes an issue is admitted

## Background

Batch `restart-fresh-sessions` (super-fr#1843, #1857) collects two wave-driver defects.

**The post-merge restart restarts sessions the same pass just started (#1843).** On a repo with
`post_merge_restart: idle`, `WaveDriver._run_post_merge` (`triage/wave_driver_recovery.py`)
records the runner in `self._restart`, and at the end of the pass `_restart_sessions`
(`triage/wave_driver_execute.py`) calls `runner.restart_idle()` with no `exclude`, although the
protocol (`fr_dispatch.protocols.SessionRestarter.restart_idle(*, exclude=...)`) and the herdr
engine (`fr_herdr.restart.restart_idle(yes, exclude)`) both take one. The same pass may already
have started a collected close-out (`_collected_start`, `triage/wave_driver_queue.py`), dispatched
batches, or started a fresh conflict session. Such a session can read idle at the restart (still
loading, or between accepting the brief and its first turn), so the engine restarts it.

On 2026-11-30 a host driver did exactly that: in one pass it ran `post_merge`, started
`closeout-2026-11-30-1`, dispatched three batches, then reported `restart: 15 ok, 10 skipped,
0 failed`. The close-out session came back without its herdr agent name. A runner finds a
session by name, so the next passes read the close-out as not live; once `STALE_CLOSEOUT`
(15 minutes) passed with nothing pushed, `_collected_step` (`triage/batch_drive.py`) emitted
`closeout-abandoned`, the marker was saved `closed` with no PR, and a second close-out
`closeout-2026-11-30-2` started for the same batches. The first session had kept working and
later opened its own PR on its own branch, so two close-out PRs existed for the same members
(one closed by hand as a duplicate). A closed marker with no recorded PR is never read again
(`_collected_snapshot` only looks for a reopened PR whose number equals `marker.pr`), so the
driver never noticed the first PR.

Two other restarted sessions were also nameless, and conflict hand-backs to them failed with
`agent_not_found`. The engine does try to restore a name (`_restore_name`, which renames the
pane when the listing shows another name) and records a failure as a `PaneLine.note`, but the
herdr runner's `restart_idle` turns the report into a `RestartSummary(ok, skipped, failed)`
that drops every note, so the driver never says a name was lost. `_restore_name` also counts a
rename as done without reading the name back.

**An operator queue entry for a PR that closes an issue is never admitted (#1857).** `collect`
files an open PR that closes an in-scope issue under that issue (`facts.issues[].prs`); the
top-level `facts.prs` holds only open PRs with no issue anchor. `operator_entries.py` looks an
operator entry's PR up only in `facts.prs`
(`known = next((p for p in facts.prs if p.repo == repo and p.number == n), None)`), so for such
a PR `known` is `None`, `distrust(None, None, …)` says "its author and origin were never read;
re-collect", and the entry is refused and holds its wave's drain. Re-collecting changes nothing.
Other readers in `fr/triage` repeat the same top-level-only lookup: the operator module's
pending-entry `closed` set and its carried-heads list, and the close-out check-count lookup in
`wave_driver_snapshot.py`. Some readers (`views.py`, `kanban.py`, `check.py`, `snapshot.py`)
already chain `facts.prs` with every issue's `prs` by hand, each its own way.

`collect` also warns `the PR list for <repo> returned exactly its limit (200)` on every run of
this repo: `list_prs(state="all", limit=pr_limit)` is the all-state PR history (about 1,850
PRs), used for issue↔PR links. Open PRs come from a separate list (`list_open_prs`). The
warning reads as if open PRs were cut.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | The wave driver's post-merge restart passes `exclude` to every runner it restarts: the handle of every session the driver's state records as started within the fresh-session grace — a batch `dispatch` event, a batch `closeout` event, a collected close-out marker, a `conflict` or `archive_conflict` event delivered `fresh`, and a `replacement` event's pane — read from the state after this pass's own writes, so every session the same pass started is in it. |
| R2 | The fresh-session grace is 10 minutes, one named constant shared by the driver (R1) and the herdr engine (R3). |
| R3 | The herdr restart engine skips a Claude pane whose `claude` process is younger than the grace, with the skip reason `fresh`. It reads the process's age from its pid (from `pane process-info`); a pane whose process age cannot be read is skipped with the reason `age unreadable`, never restarted. The check applies to the dry run and the CLI (`fr-herdr restart`) too. |
| R4 | `RestartSummary` gains `unnamed: tuple[tuple[str, str], ...] = ()`, the (pane, reason) of each pane restarted whose agent name was not restored; the herdr runner fills it from the report's notes. |
| R5 | The driver prints one line per `unnamed` entry after its restart summary, naming the pane and the reason, and the summary line counts them. |
| R6 | `_restore_name` reads the pane's name back after a rename and returns a reason when the listing still does not show the planned name. |
| R7 | The driver's snapshot reads each collected close-out marker that is `closed` with no recorded PR for an open, trusted PR on its branch. |
| R8 | When the pass would start a new collected close-out and a closed, PR-less marker in the same repo whose `planned` batches intersect the new close-out's members has such an open PR, the driver starts nothing and reopens that marker instead (`closed: false`), so the existing close-out paths watch its PR from the next pass; the action line names the adopted PR and branch. |
| R9 | When a closed, PR-less marker's branch has an open, trusted PR while another collected close-out marker for an intersecting set of batches is open or merged, the driver raises a Need naming both close-outs and their branches (a duplicate close-out: close one), once per PR, and never merges or closes either itself. |
| R10 | `Facts` has one accessor that finds a PR by repo and number wherever collect filed it (top-level `prs`, any issue's `prs`, `batch_prs`), and one that lists every collected PR of a repo (each repo+number once, top-level first); repo names compare case-blind. |
| R11 | Every `fr/triage` reader that looks a collected PR up by number, or lists a repo's open PRs for the merge queue, uses the R10 accessors; the operator-entry lookup among them, so an operator entry for a PR that closes an in-scope issue is judged on its collected author and origin. |
| R12 | A tripwire test fails any `facts.prs` (or `.batch_prs`) read in `packages/fr/src/fr/triage/` outside the R10 accessors and a named allowlist of readers that deliberately mean top-level PRs only, each allowlist entry carrying its reason. |
| R13 | The `prs` truncation warning names the all-state PR history: it says that history (open and closed PRs) returned its limit, so older PRs' issue links may be missing, that open PRs are listed separately, and that `--pr-limit` raises it. `facts.json`'s shape does not change. |

## Design

### A. Fresh sessions are excluded from the restart (R1, R2)

`fr_dispatch.protocols` gains `FRESH_SESSION_GRACE = timedelta(minutes=10)` beside
`RestartSummary`; both `fr` and `fr_herdr` already import that module, so neither imports the
other.

A pure function, `fresh_handles(judgements, now, grace) -> frozenset[str]` in a new
`fr/triage/fresh_sessions.py`, collects the handles named in R1 whose `at` is within `grace` of
`now`. Handles are opaque: the driver passes the one set to every runner's
`restart_idle(exclude=...)`. A herdr handle is a pane id, and a handle another runner minted
never matches a herdr pane, so no per-runner split is needed.

`_restart_sessions` runs in the pass's `finally`, after every action wrote its event or marker.
It loads `judgements.yaml` once (a load that fails is reported once and restarts nothing that
pass: no exclusion list, no restart), computes the set with `self.ports.now()`, and calls
`runner.restart_idle(exclude=sorted(handles))`.

### B. The engine skips young processes (R3)

`fr_herdr.restart` gains `_process_age(pid) -> float | None`, which runs
`ps -o etime= -p <pid>` and parses `[[dd-]hh:]mm:ss` (the one format both macOS and Linux
print), `None` on any failure. `_inputs` adds `age` for an idle pane whose `claude` process it
found (from that process's `pid`). `classify` takes `age: float | None` and `grace: float`, and
checks it right after `no-process`: `None` → `Skip("age unreadable")`, `< grace` →
`Skip("fresh")`. `restart_idle(*, yes, exclude, grace=FRESH_SESSION_GRACE.total_seconds())`
passes it through. OpenCode panes keep their own path (`opencode.restart_pane`, which already
honours `exclude`).

### C. A lost name is reported (R4–R6)

`RestartSummary` gets the defaulted `unnamed` field (a runner that never sets it reports none).
`HerdrRunner.restart_idle` fills it from each `ok` line's `note`. `_restore_name`, after
`agent rename`, lists the agents again and returns `name still <got>` when the pane does not
show `plan.name`. The driver prints `restart: …, N name(s) not restored` and then
`restart: name not restored <pane>: <reason>` per entry.

### D. An abandoned close-out's late PR is adopted or flagged (R7–R9)

`_collected_snapshot` (`wave_driver_snapshot.py`) already reads `live_head_prs` for closed
markers; for a closed marker with `pr is None` it now keeps the newest open trusted PR as
`Snapshot.collected_revived[marker.item]`.

The pure pass (`batch_drive.py`) uses it in two places:

- Where it would emit a `closeout` start for `taking` in a repo, it first looks for a revived
  marker of that repo whose `planned` intersects `taking`. If one exists it emits
  `Action("closeout-adopt", …, pr=<n>, key=<marker item>)` instead of the start.
- In the archive loop, a closed marker with a revived PR whose planned batches intersect
  another marker that is not closed emits `Action("closeout-duplicate", …)` as a Need (once per
  PR, keyed like `closeout-reopened` through `snap.warned`).

The executor maps `closeout-adopt` to `save_marker(branch, closed=False)`. From then on the
marker is an ordinary open close-out: `_collected_step` finds its PR, and a PR whose head the
verb never recorded is the existing `closeout-unrecorded` hold, which the adopted session clears
when its `fr triage batch closeout` verb records it. `closeout-duplicate` writes nothing.

### E. One accessor for collected PRs (R10–R12)

`Facts` (`triage/model.py`) gains two methods, no fields:

- `collected_prs(repo: str | None = None) -> list[PullRequest]`: `prs`, then every issue's `prs`,
  then `batch_prs`, each (repo, number) once, first occurrence wins, filtered case-blind by
  `repo` when given.
- `find_pr(repo: str, number: int) -> PullRequest | None`, built on it.

The readers that switch: `operator_entries.py` (the entry lookup, the pending `closed` set, the
carried-heads list, the housekeeping list), `wave_driver_snapshot.py` (the close-out check
lookup), `wave_driver_reads.py` (the export orphan read), and the hand-built chains in
`views.py`, `kanban.py` and `snapshot.py` where they mean "any collected PR". Readers that
deliberately mean top-level PRs only (the board's unanchored-PR section, `check.py`'s unranked
set, collect's own writers, `approval.py`'s label drop which rewrites every list) go on the
tripwire's allowlist with their reason.

`tests/unit/test_tripwire_collected_prs.py` parses every module under
`packages/fr/src/fr/triage/` with `ast`, finds every attribute read `.prs` or `.batch_prs` on a
name ending in `facts`, and fails one outside `model.py`'s accessors and the allowlist.

### F. The PR-history warning says what it is (R13)

`Truncation.describe` gets its own sentence for `source == "prs"`. `_LIST_WORDS` and the facts
schema are unchanged.

## Design shape

```text
packages/fr-dispatch/src/fr_dispatch/
  protocols.py              ~ FRESH_SESSION_GRACE; RestartSummary.unnamed           (R2, R4)
packages/fr-herdr/src/fr_herdr/
  restart.py                ~ _process_age; classify(age, grace) → fresh |
                              age unreadable; _restore_name reads back              (R3, R6)
  runner.py                 ~ restart_idle fills RestartSummary.unnamed             (R4)
packages/fr/src/fr/triage/
  fresh_sessions.py         + fresh_handles(judgements, now, grace) (pure)          (R1)
  wave_driver_execute.py    ~ _restart_sessions: exclude=fresh handles;
                              prints unnamed                                        (R1, R5)
  wave_driver_snapshot.py   ~ collected_revived for closed PR-less markers;
                              find_pr                                               (R7, R11)
  batch_drive.py            ~ closeout-adopt instead of a start; closeout-duplicate (R8, R9)
  wave_driver_queue.py      ~ executes closeout-adopt (reopen the marker)           (R8)
  model.py                  ~ Facts.collected_prs / find_pr; Snapshot field;
                              Truncation.describe("prs")                            (R10, R13)
  operator_entries.py       ~ every PR lookup through Facts.find_pr/collected_prs   (R11)
  wave_driver_reads.py, views.py, kanban.py, snapshot.py ~ same                     (R11)
tests/unit/
  test_tripwire_collected_prs.py + no raw .prs read outside accessors + allowlist   (R12)
```

```text
pass end (finally), per runner recorded by post_merge
  judgements ──► fresh_handles(now, 10 min) ──► restart_idle(exclude=handles)
                                                   │
                         herdr engine, per idle claude pane:
                           status · session · process · AGE(<10 min → fresh) · transcript …
                                                   │
  RestartSummary(ok, skipped, failed, unnamed) ──► "restart: … N name(s) not restored"
                                                   "restart: name not restored <pane>: …"
```

## Verification

strategy: none
settle.conflicts: report — batch restart-fresh-sessions: the wave driver owns this PR's mergeability
settle.ci: report — batch restart-fresh-sessions: the wave driver owns this PR's CI

- restart-spares-fresh-sessions: none — (R1, R2) CI unit tests over `fresh_handles` for each event kind inside and outside the grace, and over `_restart_sessions` with a fake runner asserting the `exclude` it receives includes a close-out the same pass started.
- herdr-restart-skips-young-process: none — (R3) CI unit tests over `classify` (fresh, age unreadable) and `_process_age` parsing, and `restart_idle` with a faked herdr skipping a young pane.
- restart-reports-lost-name: none — (R4–R6) CI unit tests: `_restore_name` returns a reason when the read-back shows another name; the runner's summary carries it; the driver prints it.
- closeout-adopts-late-pr: none — (R7–R9) CI unit tests over the pure pass (adopt instead of start; the duplicate Need once) and the executor reopening the marker under a fake state.
- operator-entry-closing-issue-admitted: none — (R10–R12) CI unit tests over the accessors, an operator entry whose PR is filed under an issue being admitted, and the tripwire.
- pr-history-warning-wording: none — (R13) a CI unit test over `Truncation.describe("prs")`.

## Test Plan

None: every requirement is proven by CI tests before merge; no row needs a released build.

## Out of scope

- Finding why herdr dropped the names in the 2026-11-30 incident beyond the read-back and the
  report (R4–R6); a restore that still fails is now visible, not silent.
- Warning when the separate open-PR list is cut (it needs a new warning source in `facts.json`).

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-01-restart-fresh-sessions | `derio-net/super-fr` | `2026-12-01-restart-fresh-sessions` | — |
