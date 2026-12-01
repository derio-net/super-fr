---
fr_schema: 3
---
# Driver: the post-merge restart spares fresh sessions; an operator entry that closes an issue is admitted

## Background

Batch `restart-fresh-sessions` (super-fr#1843, #1857) collects two wave-driver defects.

**The post-merge restart restarts sessions the same pass just started (#1843).** On a repo with
`post_merge_restart: idle`, `WaveDriver._post_merge` (`triage/wave_driver_recovery.py`)
records the runner in `self._restart`, and at the end of the pass `_restart_sessions`
(`triage/wave_driver_execute.py`) calls `runner.restart_idle()` with no `exclude`, although the
protocol (`fr_dispatch.protocols.SessionRestarter.restart_idle(*, exclude=...)`) and the herdr
engine (`fr_herdr.restart.restart_idle(yes, exclude)`) both take one. The same pass may already
have started a collected close-out (`_collected_close_out`, `triage/wave_driver_queue.py`), dispatched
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
| R1 | The wave driver's post-merge restart passes `exclude` to every runner it restarts: the handle of every session the driver's state records as started at or after the earlier of (this pass's start, now minus the fresh-session grace) — a batch `dispatch` event, a batch `closeout` event, a collected close-out marker, a `conflict` or `archive_conflict` event delivered `fresh`, and a `replacement` event's `target_pane` when set, else its `pane` — read from the state after this pass's own writes, so every session the same pass started is in it however long the pass ran. |
| R2 | The fresh-session grace is 10 minutes, one named constant in a non-triage `fr` module that the driver (R1) and the herdr engine (R3) both read. |
| R3 | The herdr restart engine skips a Claude pane whose `claude` process is younger than the grace, with the skip reason `fresh`. It reads the process's age from its pid (from `pane process-info`); a pane whose process age cannot be read is skipped with the reason `age unreadable`, never restarted. The check applies to the dry run and to `fr-herdr restart-idle`, which gains `--grace SECONDS` (default the constant; `0` turns the age check off for an operator who restarts on purpose). |
| R4 | `RestartSummary` gains two defaulted fields: `unnamed: tuple[tuple[str, str], ...] = ()`, the (pane, reason) of each pane restarted whose agent name was not restored, and `age_unreadable: int = 0`, the panes skipped as `age unreadable`; the herdr runner fills both from its report. |
| R5 | The driver prints one line per `unnamed` entry after its restart summary, naming the pane and the reason; the summary line counts them; and a non-zero `age_unreadable` is said once per process with the count, naming that those panes are never restarted while their age cannot be read. |
| R6 | `_restore_name` reads the pane's name back after a rename and returns a reason when the listing still does not show the planned name. |
| R7 | The driver's snapshot reads each collected close-out marker that is `closed` with no recorded PR for an open, trusted PR on its branch (a revived marker). |
| R8 | A revived marker whose planned batches intersect no other marker's planned batches that is open or merged is adopted: the driver reopens it (`closed: false`) and starts no new close-out for its repo in that pass. The action line names the adopted PR and branch and the command that records it, `fr triage batch closeout --branch <branch> --yes`, because the reopened marker carries no recorded head until that verb runs (until then it is the existing `closeout-unrecorded` hold). |
| R9 | A revived marker whose planned batches intersect another open or merged marker's is a Need naming both close-outs and their branches (a duplicate close-out: close one), raised once per PR; the driver never merges, closes or reopens either itself. |
| R10 | `Facts` has one accessor listing every PR collect filed — top-level `prs`, each issue's `prs`, `batch_prs`, `judged_prs`, `gated_prs`, in that order, each (repo, number) once with the first copy winning, of every state (callers filter by state), filtered case-blind by repo when one is given — and one that finds a PR by repo and number through it. |
| R11 | Every `fr/triage` reader that looks a collected PR up, or lists collected PRs beyond the top-level unanchored set, uses the R10 accessors; the operator-entry lookup among them, so an operator entry for a PR that closes an in-scope issue is judged on its collected author and origin. |
| R12 | A tripwire test fails, in `packages/fr/src/fr/triage/`, any read of `.prs`, `.batch_prs`, `.judged_prs` or `.gated_prs` on a name `facts`, and any `.prs` read on a name bound by iterating `facts.issues`, outside the R10 accessors and a named allowlist whose every entry carries its reason. |
| R13 | The `prs` truncation warning names the all-state PR history: it says that history (open and closed PRs) returned its limit, so older PRs' issue links may be missing, that open PRs are listed separately, and that `--pr-limit` raises it. `facts.json`'s shape does not change. |

## Design

### A. Fresh sessions are excluded from the restart (R1, R2)

`fr/session_age.py` (new, outside `fr/triage`) holds `FRESH_SESSION_GRACE = timedelta(minutes=10)`.
`fr` may not import `fr_dispatch` outside its guarded command modules, and the driver modules
may not import it at all (`tests/unit/test_import_direction.py`,
`tests/unit/test_triage_driver_layering.py`); `fr_herdr` already imports `fr`
(`fr_herdr/managed.py`) and never `fr.triage`, so a non-triage `fr` module is the one place both
can read.

`fr/triage/fresh_sessions.py` (new, pure) holds `fresh_handles(judgements, cutoff) ->
frozenset[str]`: the handles named in R1 whose `at >= cutoff`. Handles are opaque; the driver
passes the one set to every runner's `restart_idle(exclude=...)`. A herdr handle is a pane id,
and a handle another runner minted never matches a herdr pane.

The driver records `self._pass_started = self.ports.now()` where a pass begins. `_restart_sessions`
(in the pass's `finally`, after every action wrote its event or marker) loads `judgements.yaml`
once — a load that fails is reported once and restarts nothing that pass — and calls
`restart_idle(exclude=sorted(fresh_handles(j, min(pass_started, now - grace))))`. The module also
holds the line builder for R5, so `wave_driver_execute.py` (955 of 1,000 lines) grows by a few
lines only.

### B. The engine skips young processes (R3)

`fr_herdr.restart` gains `_process_age(pid) -> float | None`, which runs
`ps -o etime= -p <pid>` and parses `[[dd-]hh:]mm:ss` (the format both macOS and Linux print),
`None` on any failure. `_inputs` adds `age` for an idle pane whose `claude` process it found.
`classify` takes `age: float | None` and `grace: float` and checks them right after
`no-process`: with `grace > 0`, `None` → `Skip("age unreadable")`, `< grace` → `Skip("fresh")`.
`restart_idle(*, yes, exclude, grace=FRESH_SESSION_GRACE.total_seconds())` passes it through;
`fr-herdr restart-idle --grace` sets it. OpenCode panes keep their own path
(`opencode.restart_pane`, which already honours `exclude`).

### C. A lost name, and an unreadable age, are reported (R4–R6)

`RestartSummary` (`fr_dispatch/protocols.py`) gets the defaulted `unnamed` and `age_unreadable`
fields (a runner that never sets them reports none). `HerdrRunner.restart_idle` fills them from
the report's `ok` notes and `age unreadable` skips. `_restore_name`, after `agent rename`, lists
the agents again and returns `name still <got>` when the pane does not show `plan.name`. The
driver prints `restart: …, N name(s) not restored`, then `restart: name not restored <pane>:
<reason>` per entry, and `_report_once` the age line.

### D. A revived close-out is adopted or flagged (R7–R9)

`_collected_snapshot` (`wave_driver_snapshot.py`) already reads `live_head_prs` for closed
markers; for a closed marker with `pr is None` it keeps the newest open trusted PR as
`Snapshot.collected_revived[marker.item]` (`Snapshot` is `batch_drive.py`'s, beside
`collected_reopened`).

The decision is pure and lives in a new leaf module, `fr/triage/closeout_revive.py`
(`revived_actions(snap) -> tuple[list[Action], frozenset[str]]`: the actions, and the repos
that adopt this pass). `batch_drive.py` (1,863 of its 1,900 budget) calls it once from the
archive step and skips a `closeout` start for a repo it names. Two new `ActionKind`s in
`batch_drive_types.py`: `closeout-adopt` (kept in `_LIVE_READ_ACTIONS`, since it rests on a live
forge read, so a carried repo never adopts) and `closeout-duplicate` (a Need, keyed through
`snap.warned` like `closeout-reopened`). `views.py` and `kanban.py` give `closeout-duplicate`
its Need label beside `closeout-reopened`. `_act` (`wave_driver_execute.py`) maps
`closeout-adopt` to `save_marker(branch, closed=False)`; `closeout-duplicate` writes nothing.
The reopened marker is then an ordinary open close-out: `_collected_step` finds its PR, the
missing head is the existing `closeout-unrecorded` hold, and the verb the action line names
records it (the verb accepts the marker because it is no longer ended).

### E. One accessor for collected PRs (R10–R12)

`Facts` (`triage/model.py`) gains two methods, no fields: `collected_prs(repo=None)` and
`find_pr(repo, number)` as R10 says. Readers, each switched or allowlisted:

| Reader | Treatment |
|---|---|
| `operator_entries.py` entry lookup, pending `closed` set, carried heads, housekeeping list | switch (state filters kept) |
| `wave_driver_snapshot.py` close-out check lookup | switch to `find_pr` |
| `wave_driver_reads.py` export orphans (also fixes its number-only key) and the archive-PR chain | switch |
| `views.py`, `kanban.py`, `snapshot.py`, `check.py`'s two any-collected chains, `components.py`'s `Linker.from_facts`, `batch.py`'s `_branch_prs` pool, `probe.py`'s archive heads | switch |
| `check.py` unranked PRs; `render.py` board PR section | allowlist: they mean top-level unanchored PRs |
| `collect.py`; `approval.py`'s label drop | allowlist: they write or rewrite each list |
| `origins.py`, `components.py` `Linker.from_origins` | allowlist: `OriginsFacts`, another model |
| `check.py` `stale_dispatches` | allowlist: asks about one issue's own linked PRs |
| `lanes.py` `unlisted_gated_prs`, `pr_gates.py` `loose_prs` | allowlist: they mean the gate-labelled merged set |

`tests/unit/test_tripwire_collected_prs.py` implements R12 with `ast`: an allowlist entry is
`(module, function, attribute)` plus its reason, and an entry that no longer matches a read fails too.

### F. The PR-history warning says what it is (R13)

`Truncation.describe` gets its own sentence for `source == "prs"`. `_LIST_WORDS` and the facts
schema are unchanged.

### G. Docs

`docs/herdr-control-sessions.md` covers `fr-herdr` and the driver; its restart paragraph gains
the fresh-session grace, `--grace`, and the reported lost names.

## Design shape

```text
packages/fr/src/fr/
  session_age.py              + FRESH_SESSION_GRACE (10 min)                         (R2)
  triage/
    fresh_sessions.py         + fresh_handles(judgements, cutoff); restart lines     (R1, R5)
    closeout_revive.py        + revived_actions(snap): adopt | duplicate (pure)      (R8, R9)
    wave_driver_execute.py    ~ pass start; _restart_sessions(exclude); _act adopt   (R1, R5, R8)
    wave_driver_snapshot.py   ~ collected_revived; find_pr                           (R7, R11)
    batch_drive.py            ~ Snapshot.collected_revived; calls revived_actions    (R7-R9)
    batch_drive_types.py      ~ ActionKind closeout-adopt, closeout-duplicate        (R8, R9)
    views.py, kanban.py       ~ closeout-duplicate Need label; collected_prs         (R9, R11)
    model.py                  ~ Facts.collected_prs / find_pr; Truncation "prs"      (R10, R13)
    operator_entries.py, wave_driver_reads.py, snapshot.py, check.py,
    components.py, batch.py, probe.py ~ through the accessors                       (R11)
packages/fr-dispatch/src/fr_dispatch/
  protocols.py                ~ RestartSummary.unnamed, .age_unreadable             (R4)
packages/fr-herdr/src/fr_herdr/
  restart.py                  ~ _process_age; classify(age, grace); _restore_name
                                reads back                                           (R3, R6)
  runner.py                   ~ restart_idle fills unnamed / age_unreadable          (R4)
  cli.py                      ~ restart-idle --grace                                 (R3)
docs/herdr-control-sessions.md ~ grace, --grace, lost names                          (G)
tests/unit/test_tripwire_collected_prs.py + raw PR-list reads only via accessors     (R12)
```

```text
pass start ─ pass_started ─► actions write events/markers ─► finally:
  judgements ──► fresh_handles(cutoff = min(pass_started, now − 10 min))
             ──► runner.restart_idle(exclude = handles)
                     herdr, per idle claude pane:
                       status · session · process · AGE (unreadable → skip, < grace → fresh) …
             ◄── RestartSummary(ok, skipped, failed, unnamed, age_unreadable)
  "restart: … N name(s) not restored" · "name not restored <pane>: …" · age line once

closed marker, no pr ── open trusted PR on its branch ──► revived
   no other open/merged marker shares a batch ─► closeout-adopt (reopen; no new start)
   another one does                            ─► closeout-duplicate (Need, once)
```

## Verification

strategy: none
settle.conflicts: report — batch restart-fresh-sessions: the wave driver owns this PR's mergeability
settle.ci: report — batch restart-fresh-sessions: the wave driver owns this PR's CI

- restart-spares-fresh-sessions: none — (R1, R2) CI unit tests over `fresh_handles` for each event kind (a recovery replacement's `target_pane` among them) inside and outside the cutoff, a pass longer than the grace, and `_restart_sessions` with a fake runner asserting the `exclude` it receives includes a close-out the same pass started.
- herdr-restart-skips-young-process: none — (R3) CI unit tests over `classify` (fresh, age unreadable, grace 0), `_process_age` parsing, `restart_idle` with a faked herdr skipping a young pane, and `restart-idle --grace`.
- restart-reports-lost-name: none — (R4–R6) CI unit tests: `_restore_name` returns a reason when the read-back shows another name; the runner's summary carries it and the age-unreadable count; the driver prints both.
- closeout-adopts-late-pr: none — (R7–R9) CI unit tests over `revived_actions` and the pure pass (adopt suppresses the repo's start; the duplicate Need once), the snapshot read, and the executor reopening the marker under a fake state.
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
