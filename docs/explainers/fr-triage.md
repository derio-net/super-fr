---
title: "fr-triage: Ranking a Backlog, and Learning Where Defects Come From"
date: 2026-11-11
draft: false
tldr: |
  A backlog is a pile until someone judges it. fr-triage keeps those judgements in a
  file the engine reads and writes around, so a re-run costs only what is new, and a
  group of related issues can be shipped as one reviewed pull request. fr-origins
  asks the sibling question: where did the recent bugs come from?
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-triage/SKILL.md
  - plugins/super-fr/skills/fr-origins/SKILL.md
  - packages/fr/src/fr/triage/**
  - packages/fr/src/fr/commands/triage_cmd.py
  - packages/fr/src/fr/commands/triage_batch_cmd.py
  - packages/fr/src/fr/commands/triage_origins_cmd.py
  - packages/fr/src/fr/commands/triage_kanban_cmd.py
  - packages/fr/src/fr/commands/triage_drive_loop.py
reviewed: 2026-12-17 merged main into gates-and-queue, keeping the notes of both sides and checking the text against the merged code; 2026-12-16 still true; `fr triage batch replace` takes --discard-drafts, and --recover --to herdr-core with --source-gone moves a classic herdr batch onto herdr-core, which docs/herdr-control-sessions.md describes (herdr-core-runner); 2026-12-16 still true after run-name-followups (#2055, the driver, drift and the ledger read a branch's run by the layout's own rule and a cursor's checked id); 2026-12-16 still true after quiet-run-name-lookup (the ledger and the driver read a run's id from its cursor file's name when its run field names another run); 2026-12-17 a queue report names no wave, so a finished wave shows its own pull requests of it, and Batches leaves out a finished wave's (gates-and-queue p7-r2, r4); 2026-12-17 `fr triage batch closeout` is gone, so only `adopt --yes` asks under git.push or git.pr ask (gates-and-queue p5-r5); 2026-12-16 `adopt` takes a session already on the batch branch and refuses a rename first, `replace` refuses a repo the engine does not serve, `queue add --checkout` names the clone whose placement is read (gates-and-queue p4-r5, p4-r9, p4-r11); 2026-12-16 `batch defer`, `requeue` and `queue-retry` are gone, the last as `fr triage queue retry` (gates-and-queue R28); 2026-12-16 the board orders ops-post before tester; its devops lane keeps its name (gates-and-queue R29b); 2026-12-15 still true; `fr triage batch replace` and `--recover` now also accept omp (omp-harness phase 5), which docs/herdr-control-sessions.md describes; 2026-12-13 fr-branch-layout phase 2, still true; the covered code now asks fr.artifacts.layout where an artifact is, with the same paths, messages and refusals; 2026-12-12 still true; the driver now also reads what was recorded after a merge, which the exit-gates page describes (walks-after-merge); 2026-12-12 still true; the stage-3 rebase helper picks its base again when it runs twice, which no triage command uses (quiet-gate-container); 2026-12-10 still true after fix/placement-notice-order (a test-only helper, placement_notice.mark_said; the notice itself is unchanged); 2026-12-09 quiet-cutover phase 3, still true; the covered files changed only where they spell the artifact root, now docs/fr; 2026-12-07 metadata-off-product-branch phase 2, internal readers only, the driver's cursor, ledger and plan reads go through the artifact view; no behaviour this page states changed in a repo that keeps artifacts on the product branch; 2026-12-02 still true after the hygiene sweep (internal readers, guards and one supervisor log line; no behaviour this page states); 2026-12-02 post-merge-steps still true after the merged push-settings-gate; 2026-12-02 post-merge-steps, an edit that lands through the queue is imported by the driver (R8) (still true after the merged fix/queue-trust-required-checks and restart-fresh-sessions); 2026-12-01 batch adopt and closeout ask before a push or a PR under git.push or git.pr ask (push-settings-gate R5); 2026-12-02 still true after fix/queue-trust-required-checks (gh#1905; the merge-ref shortcut and the queue wait or halt are fr-wave-driver's to say); 2026-12-01 still true after restart-fresh-sessions phase 1 (the wave driver's restart and late close-out PRs are the wave driver page's to describe); 2026-12-01 gate-blockers-shared, the driver passes a gate only when its recorded steps, ops and rows all close it, else reports gate-held (R1-R5); 2026-12-01 queue-followups-2 phase 4 review, every driver write of a state-branch file takes the state lock (lease renewal and release, drive record, a stopped driver's board, a drive's start fetch and end push), batch merge stops with exit 2 on a held lock, and a lock fr cannot check fails a pass and stops an import; 2026-11-30 queue-followups-2 phase 1 (a single-repo drive defaults its clone to the working directory's when its origin is the scope repo; no command or help line changed); 2026-11-30 still true after batch-driver-resilience (the driver restarts on new code, stops on state a newer fr wrote, releases its lease by pushing only its removal, and re-runs cancelled-only CI once before a red hand-back); 2026-11-30 the replay board shares the Batches columns (full width, an issue count and a fold per column, on Batches too) and colours each card by its wave (gh#1842); 2026-11-30 lens review - an environment-scoped PR's lane follows the board's own order (environments by name); 2026-11-30 the board reads environment gate instances - the lane is the first held instance in the pass order, and collect, the ledger and the driver count an instance as its gate held (tester-gate-walker R5); 2026-11-30 history-page-ux, History gains the board replay, the finished-waves table and the Archive section, and Batches shows only unfinished waves; 2026-11-30 still true after batch-driver-truth phase 2 (done takes a hand-back and a red one waits for deliver; 2026-11-30 still true after batch-driver-truth phase 1 (the driver's in-flight cap has one rule; 2026-11-29 approved-fr counts only from an account with write permission (release-app-hardening-2 R1); 2026-11-29 still true after the; 2026-12-05 still true; the board's lane names a mistyped gate label, which holds its gate (batch gate-truth-2); 2026-12-02 still true after the hygiene sweep (internal readers, guards and one supervisor log line; no behaviour this page states); 2026-12-02 post-merge-steps still true after the merged push-settings-gate; 2026-12-02 post-merge-steps, an edit that lands through the queue is imported by the driver (R8) (still true after the merged fix/queue-trust-required-checks and restart-fresh-sessions); 2026-12-01 batch adopt and closeout ask before a push or a PR under git.push or git.pr ask (push-settings-gate R5); 2026-12-02 still true after fix/queue-trust-required-checks (gh#1905; the merge-ref shortcut and the queue wait or halt are fr-wave-driver's to say); 2026-12-01 still true after restart-fresh-sessions phase 1 (the wave driver's restart and late close-out PRs are the wave driver page's to describe); 2026-12-01 gate-blockers-shared, the driver passes a gate only when its recorded steps, ops and rows all close it, else reports gate-held (R1-R5); 2026-12-01 queue-followups-2 phase 4 review, every driver write of a state-branch file takes the state lock (lease renewal and release, drive record, a stopped driver's board, a drive's start fetch and end push), batch merge stops with exit 2 on a held lock, and a lock fr cannot check fails a pass and stops an import; 2026-11-30 queue-followups-2 phase 1 (a single-repo drive defaults its clone to the working directory's when its origin is the scope repo; no command or help line changed); 2026-11-30 still true after batch-driver-resilience (the driver restarts on new code, stops on state a newer fr wrote, releases its lease by pushing only its removal, and re-runs cancelled-only CI once before a red hand-back); 2026-11-30 the replay board shares the Batches columns (full width, an issue count and a fold per column, on Batches too) and colours each card by its wave (gh#1842); 2026-11-30 lens review - an environment-scoped PR's lane follows the board's own order (environments by name); 2026-11-30 the board reads environment gate instances - the lane is the first held instance in the pass order, and collect, the ledger and the driver count an instance as its gate held (tester-gate-walker R5); 2026-11-30 history-page-ux, History gains the board replay, the finished-waves table and the Archive section, and Batches shows only unfinished waves; 2026-11-30 still true after batch-driver-truth phase 2 (done takes a hand-back and a red one waits for deliver; 2026-11-30 still true after batch-driver-truth phase 1 (the driver's in-flight cap has one rule; 2026-11-29 approved-fr counts only from an account with write permission (release-app-hardening-2 R1); 2026-11-29 still true after the
---

For the checks on a queue slot, including how quiet CI identifies each contributing
pull request, see [the wave driver](fr-wave-driver.md).
A train's release program on the default branch can return `github_actions_bot: true`
in its JSON answer to use GitHub Actions' fixed bot name and address on the release
commit alone. Omitting it keeps the clone's usual identity. Neither changes who pushes.

<!-- site:illustration route-cards -->

## Why keep the judgement in a file, with an engine around it?

Triage is two jobs. One is mechanical: fetch the issues, notice what changed, draw the
page. The other needs judgement: which issue costs most if ignored, which two are the same
bug, which five belong in one change. fr splits them cleanly. The **engine**, `fr triage`,
does the mechanical job and is the same on every harness. The **skill** holds only the
discipline for the judging, and you write your judgements to a file the engine reads.

The consequence is cheap sync. A second triage is the same loop, and `check` names only
what arrived, shipped or went missing since your last pass, so nothing is re-judged.

You reach for it when someone asks you to triage, rank or organise the open issues of a
repo or a whole organisation. You also reach for it to get a board of "what next", or to
refresh a triage you did before. You reach for **fr-origins** when the question is where recent bugs came from and
which process change would have prevented them.

## What does a worked example look like?

```bash
fr triage collect --repo example-org/example-repo
fr triage check   --repo example-org/example-repo
```

`collect` reads the forge and writes `facts.json`. `check` prints the sets you act on. The
important one is **unranked**: open issues with no judgement yet. You read each one and the
code it names, then add an entry to `judgements.yaml`. It sits beside `facts.json` in the
scope's state directory (`~/.cache/fr/triage/example-org--example-repo/`; `collect` prints
the path), and you create it on the first run:

```yaml
schema: 12
ranked_at: 2026-11-11
tiers:
  - {n: 1, title: "Data loss", description: "Work destroyed with no prompt or salvage."}
issues:
  "example-repo#435":
    tier: 1
    theme: isolation
    severity: high
    cx: S
    verified: true
    detail: "`gc()` trusts the merged state and tears down locally. Still live on main."
```

`tier` is the priority group, `severity` is `low`, `med` or `high` (`check` lists a judged
issue that has none), and `cx` is your size estimate of the fix: `XS`, `S`, `S-M`, `M` or `L`.

Then draw the pages:

```bash
fr triage backlog --repo example-org/example-repo --open
```

You get two pages. `backlog.html` holds the decisions: what changed since the last report,
what needs you right now, the driver's order for what is next, the waves and the batches.
`issues.html` holds the lists: the backlog by tier, ranked features, parked issues, debt and
open pull requests. (`fr triage render` is the old name of this command and still works.) When several judged issues share a
subsystem, propose them as a batch:

```bash
fr triage batch create merged-trust --repo example-org/example-repo --title "Stop trusting merged state" \
    --issue "example-repo#435" --issue "example-repo#469"
```

## Which files hold the state, and who writes them?

Everything lives in the scope's state directory, `~/.cache/fr/triage/<scope>/` (`--dir`
picks another). A scope is `owner--repo` for `--repo`, or the owner for `--org`;
`--repo A/B,C/D` is a group. The directory is its own git repository. It holds the objects
of the scope's state branch and the remote it pushes to, so fr syncs the state with no
product clone. A repo's `.fr/` holds configuration only, never triage state.

| File | Written by | Holds |
|---|---|---|
| `facts.json` | `fr triage collect` | forge data: issues, labels, PRs (it only reads the forge) |
| `judgements.yaml` | **you**, plus the `batch` verbs | tiers, rankings, kinds, patterns, batches |
| `backlog.html`, `issues.html`, `batches.html` | `backlog`, `batches` | the pages |
| `dwell.json` | the Batches page's render (one writer, below) | how long each batch has been in its column and its wait |

Never write the facts yourself. fr does not commit the state by default; its durable copy
is an orphan branch, `refs/heads/fr-triage/<scope-id>`, which fr fetches before reading and pushes after
every change. `fr triage state export --to <dir>` and `import --from <dir>` copy it to and
from a repo.

The state directory is the source, and only an export writes the repo copy. Each export also
writes `exported-files` there, a record of each file the repo copy then holds and its hash. If someone then
edits, deletes or adds a file in the repo copy, the next export stops before it writes
anything, so it cannot undo that edit, and it names each file. To keep the edit, take it into
the state first: `fr triage state import --from <dir> --only <path>` moves only the paths you
name, even over a newer state file, and removes one the repo deleted. When the edit lands
through the wave driver's merge queue, the driver runs that import itself after the landing
(see the wave driver page). To keep the state's
version instead, run `fr triage state export --force`. With no record yet, the export goes
ahead and writes the first one. A damaged record (not JSON, the wrong shape, a link, or a
name that is not a durable file) also stops the export, with no import to offer: mend or
remove it in the repo, or run the `--force` export, which rewrites it.

Before it writes, an export checks where the files would go. It finds the git checkout that
holds `<dir>/<scope>` and reads every remote's fetch and push address. Each one must be a
GitHub repo whose visibility fr can read, and the guard below runs against each. A remote on
another host, an address fr cannot read, or a git error stops the export. A directory in no
checkout, or a checkout with no remote, is not published anywhere, so the export goes ahead
and says that it did not check.

The driver (with `--yes`) and an import never write the files of the state branch at the same
time. Each one takes the state's lock first. Its file is under `~/.cache/fr/triage-locks/` (or
`$FR_TRIAGE_LOCK_DIR`), not in the state directory. A driver pass holds the lock from its lease
to its last push. Each other write of the driver takes the lock for itself: a lease renewal or
release, `fr triage drive record`, the board of a stopped driver, and the fetch and push of the
state branch when a drive or `batch merge` starts and ends. An import holds it from its fetch of
the state branch to its push. The driver's own records, `driver.yaml` and
`driver-failures.yaml`, are not on the state branch and an import never touches them, so they
take no lock.

If another command holds the lock, the command says once who holds it and waits. An import waits up to `--wait` seconds (600 by
default). If the time runs out, it stops with nothing changed. A driver pass waits up to 600
seconds, then ends as a failed pass that the next pass can heal; `batch merge` stops with
exit 2. If the disk cannot enforce the lock, both stop at once. If fr cannot check the lock, a
pass ends as a failed pass and an import stops.

The state branch lives in a repo that fr picks once per scope. A scope first collected from a
stealth workspace uses its tracking repo. Otherwise a scope of one repo uses that repo, and fr
asks for any other scope. A one-repo scope can name its own: `triage.state_repo:
<owner>/<repo>` in that repo's `.fr/settings.yaml`, which then declares `schema: 2`. fr uses
it only when the scope records no state repo yet. When the two differ, `fr triage check`
lists the mismatch. The privacy guard still refuses to push a private issue to a public repo. When the state
repo is public and a repo of the scope is not, the guard also reads every file the push or
export carries. It refuses a file that names the non-public repo as `owner/name` or as
`name#<number>`, in its text or in its path. It also finds the name when zero-width
characters split it or a URL escapes its slash. A push scans the commit it is about to
push, so a file changed after the scan cannot slip past. The refusal names the file and
the repo, never the matched text. A file it cannot read also refuses.

**Upgrading from an older fr.** Older versions kept the state in a clone, under
`.fr/triage-state/<scope>/`. The first fr command that uses the scope from that clone moves
the state into the cache. It refuses while a live `drive.lock` names a running driver: stop
the driver first. A cache that already held an older copy is set aside as `<scope>.pre-s1`.
In the clone fr leaves a small tombstone file that names the new place. An older fr fails on
it instead of quietly starting a second copy. After you upgrade, restart any running
`fr triage batch drive` with the new fr, and run no older fr on that host.

## What does `check` tell you?

It always exits 0 and prints sets, not verdicts:

- **unranked**, issues and PRs: your work queue;
- **settled**: judged, now closed. Report what shipped and keep the judgement;
- **orphaned**: the key names a repo collect did not read, a typo or a rename. The only
  set safe to act on without the forge;
- **unreachable**: collect could not settle it (rate limit, lost access). Never prune on
  this;
- **untrusted**: open issues whose author is an outside account that no operator admitted,
  each with its reason. Collect does not store their title or body. You never judge, rank
  or batch one. An operator admits one with `fr triage admit <key>`. It adds the `ready-fr`
  label and a comment that fixes the issue's current text, and every comment on it by an
  account that is neither an owner, member or collaborator nor listed in `pr_authors`. If
  the author edits the issue later, or such an account adds or edits a comment, the
  admission no longer counts. An admission made before this check
  covered comments needs a new `fr triage admit`. A pull request by an outside author keeps
  its title out of the facts. To read an issue yourself, run `fr triage issue show <ref>`. It
  is read-only. It shows the title and body only when the issue is trusted or admitted, and
  it hides every comment from an outside account, unless an admission covers it. When fr
  cannot tell, it hides the text;
- **ignored claims**: claim markers written by an account that is not trusted. They hold
  nothing, so check prints each one. When the account is one of your own hosts running as
  another forge user, list it in `pr_authors`; that also lets it admit issues, so never list
  an account you do not run;
- **obsolete batches**: batches never dispatched whose members are all closed. They no longer
  hold up a wave or a batch that waits on them. Retire one with
  `fr triage batch cancel <id> --yes`, which closes nothing;
- **stale members**: closed members of a batch still proposed, listed by batch, so you can
  edit them out before you dispatch it;
- **plan overlap**: two unmerged batches whose plans name the same file. Each plan lists the
  files its phases will touch, and that list is on the batch's branch long before its pull
  request is ready. `check` compares the lists of every batch that is dispatched or has an open
  pull request. A file one plan names exactly and the other names by a pattern counts as
  shared. Two patterns never count, because they would flag almost every pair. Files the repo
  generates, files every batch bumps, and batches ordered with `after` are left out. It is
  advice only: it reads the branches your local clone already has, never fetches, and changes
  nothing. `check` reads only the clone you run it in, so it compares only the batches of that
  clone's repo. The Batches page does the same when you run `fr triage batches` yourself, and
  reads every clone the driver was given when the driver writes it. A batch it
  could not read is listed with the reason, so an empty set means nothing overlaps, not that
  nothing was read. To fix an overlap, merge the
  two batches, or run `fr triage batch edit <id> --after <other>`, or give one a later wave;
- **stale dispatch**, **awaiting live**, **unplaced**, **duplicate candidates**: batches
  that went quiet, issues waiting on a post-merge walk, issues in no batch, and pairs the
  engine proposes as duplicates. A proposal is not a verdict: you judge every group.

You triage open pull requests in the same loop. Each carries an intent anchor, the thing
that says what the PR is for: the issue it closes, a spec, a debug journal, or none. You mark
it `delivers`, `partial`, `drift` or `unanchored` with one line. It is shallow by design: never a code review.

## How do you judge?

1. **Tier by what the failure costs**: lost work first, then a failure that looks like
   success, then friction. Never by age, label, reporter or how loud the issue is.
2. **Verify against current main.** Before `verified: true`, re-read the cited line. At forty
   issues a fixed bug stays ranked as live. If you did not re-read it, write
   `verified: false`.
3. **Record line drift** in `detail`. A bug already fixed is a close recommendation, not a
   ranking.
4. **Hunt duplicates and batches.** Record a duplicate in `duplicate_of` (or `distinct_from`
   for a pair that only looks alike), never as prose. Three or more issues with one root
   cause become a `patterns` entry.
5. **Forge actions are unrun commands.** A close, a dedupe or a relabel is the exact command
   in your report, for the operator to run. Never act on the forge unasked.

Quote every title and note in the YAML: an unquoted `: ` breaks the file.

## What are batches and the driver?

A **batch** is a group of judged issues delivered as one [fr-goal](01-fr-goal.md) run (an
fr-debugging run for a batch created or edited with `--skill debug`) and one pull request. The `fr triage batch` verbs are `list`, `create`, `edit`, `cancel`,
`suggest` (candidate groupings, and each pair of batches in one wave of one repo that expect to change the same file; input, never the answer), `dispatch`, `adopt`, `merge`,
`drive`, `replace` and `focus` (`closeout`, `defer` and `requeue` are gone, and `queue-retry` is now `fr triage queue retry`). `dispatch`, `merge` and `cancel` write to the
forge only with `--yes`; without it they print the plan. A `cancel` of a batch that was never
dispatched labels and comments nothing, needs no clone, and only releases the claims of this scope.

`create` and `edit` check proposed members against the forge. Use a child instead of
an issue with native children (even closed ones) or a trusted [epic index](../epics.md).
An unreadable relationship is not an empty child list. If an issue gains an open
child after admission, the dispatch brief uses `Refs` rather than asking the PR to close it.

`adopt` takes a session already on the batch's branch: under quiet and stealth, the only
placements the batch engine serves, a branch name is the feature's path below the placement's
root, and renaming one is not built yet, so `adopt` refuses a rename before it calls the forge.
When the batch's repo sets `git.push: ask` or `git.pr: ask`, `adopt --yes` asks you once on
the terminal before it pushes a branch or opens a pull request, and refuses with no terminal. Without `--yes`, `adopt` lists each write that would ask.

A batch can outlive its repo. When the repo is no longer in the facts of the scope, and the list
of repos was not cut short, the batch has the stage `left-scope`. It is closed out: it holds no
issue, owes no claim, the driver plans nothing for it, and `drive` asks for no clone of that
repo. The board shows it in Done with the words "repo left this scope", and `batch list` marks
its row. If the repo returns, the batch has its old stage again. `batch focus` refuses such a
batch. Retire it with `fr triage batch cancel <id> --orphaned`: that only writes the cancel
event, and nothing on the forge is touched. A `cancel` without `--orphaned` refuses, and so does
`--orphaned` on any other batch.

`fr triage batch drive` runs batches to completion in waves. A wave is a set of batches that
may run at the same time; a batch names the wave it belongs to, or the batch it must come
`after`. The driver merges ready pull requests through one merge queue per repo: it tests each
ready pull request on top of the ones ahead of it, in the order they became ready, and lands
the tested result. A pull request that changes a file one ahead of it also changes waits behind
the others (fr-wave-driver says how, and how a trial merge hands it back early). A repo needs a `queue:` block in `.fr/triage.yaml`; without one the driver
holds every merge and says so under Needs you now. The driver also closes out what has landed
and dispatches what may start. Merging a batch pull request needs the operator's `approved-fr`
label, added by an account with write permission on the repo, which holds while the pull request's own diff stays the same. A block of changes moved
unchanged to another place in the same file counts as the same diff. The driver never writes
to a pull request's branch and never approves its own work.

A `debug` batch can deliver a fix without a plan. The driver checks the run against the
batch's recorded dispatch and the pull request it owns. A run calling itself `fr-debugging`
does not clear a missing-plan hold on a `goal` batch. If the board still shows that hold
after an upgrade, let the driver collect fresh facts: older snapshots lack the evidence.

A pass that fails because of a passing fault, such as a forge call that timed out,
ends and the next pass starts after a longer wait. A fault that only you can fix, such as a
second writer on the state ref, stops the driver and shows on the board under **Needs you
now**. Ten failed passes in a row also stop it. `fr triage batch drive --supervise --yes`
restarts a driver that crashes, and ends with the session that started it. `fr triage
drive status`, `fr triage drive log` and `fr triage drive failures` show what it holds, did
and failed at. The driver also hands failing checks and real merge conflicts back to a
batch's session while the pull request is still a draft.

`fr triage batches` draws `batches.html`, a Kanban of every batch by lifecycle column. It has
four "Needs you" lanes (developer, reviewer, tester, devops), which the board decides from
the run's cursor and the merged PR's gate labels, never from a session's status. Below the
columns, an **Activity** panel shows the newest lines of the driver's log. Every column
header shows how many issues the column's batches hold, folded or open; a merged PR waiting
on a gate is not an issue, so it adds nothing to that number. The header is also a button that
folds the column and opens it again. A column with no cards starts folded, and on a wide screen a folded column is a narrow strip with its title turned on its
side, so the columns that hold cards get the room. The page remembers each column in your
browser, so the automatic reload keeps what you chose. A toggle, "last 30 days" by default,
hides every wave whose batches are all finished and have had no event in the last 30 days;
"all waves" shows them again, and the page remembers that choice too.

Each card names the one party it waits for, as a pill: `you` (with the lane's role), `agent`,
`background` (an idle session with background shells, monitors or subagents running, read from
the herdr runner), `ci`, `queue` (the driver or merge queue acts next) or `dependency`. Only a
Done card waits for no one. The wait never moves a card: the column comes first. A repo may
name who owns each Needs-you lane in `.fr/triage.yaml`:

```yaml
lane_owners: {developer: [alice], reviewer: [bob, carol], tester: [], devops: []}
```

The column header then reads `owner: @bob, @carol`, or `owner: unassigned`, and one line per
repo when the repos of a scope differ. The key is for display only. A lane name it does not
know is ignored, and the page says so. A pull request that holds an environment instance
of a gate (`gate:tester@prod`) sits in the lane of the instance the board puts first. The
board reads no spec, so it does not know the order in which the spec declares the
environments. It puts the unscoped instances first, then sorts the environments by name.
Within one environment, ops-post comes before tester. The hint of a Tester card says to record
its Test Plan steps and rows with `fr tester gate --run <run>` when an fr run delivered the
pull request, or to pass it by hand: walking the rows alone passes nothing that a recorded
step still holds. A card in a lane, and a Tester or DevOps gated
pull request, shows the short pill `waits for you · reviewer` and its owners on a line below,
or `(unassigned)`.

Under its hint each card has a dwell line: `in PR open 3h 12m · waits for ci 45m`. A Done
card, which waits for no one, shows its column time only. Times read `45m`, `3h 12m` or
`2d 4h`. A `≥` in front means the board first saw that state when it was already under way, so
the real time is at least that long. After the merge queue, the page has a "Time per wave"
section. It has one block for each wave, and one for the batches with no wave. Each block
lists the time the wave's batches spent in each column and waiting for each party, and the
batch that spent the longest in each column. The Done column is left out of Time per wave,
because its time only grows once a batch is finished.
Time per wave, and the merge queue reports above it, show the waves that are not finished.
A finished wave shows on the History page instead, and the 30-day toggle does not apply to
it.

The times come from `dwell.json`, a ledger in the state directory that the state branch
carries. Each render compares the board with the ledger. When a batch changed its column or
its wait, the render closes the old interval and starts a new one. A batch keeps its last 200
intervals. Only one kind of process stores the ledger: the driver, or a render while no
driver runs anywhere. "No driver" means that no live driver holds the local `drive.lock` and
that `lease.yaml`, which the state branch carries from other hosts and cloud sessions, holds no
lease that is still valid. Any other render, such as `fr triage batches` beside a driver on this
host or on another one, works out the times in memory and writes nothing, so it pushes nothing.
This is not a lock: a driver that starts while such a render runs can lose at most one
observation, which the next render makes again. A fetch of the state branch takes the branch's `dwell.json` over the local one and
never refuses over it, because the file is observation, not your work. A file fr cannot read
starts the times over and puts one note on the page, naming the file and the first error. When the
process that stores the ledger finds such a file, it first moves it to `dwell.json.bad`, which
replaces an older copy and never rides on the state branch. A ledger that cannot be written is
one more note, and the page still renders. The times are only as precise as the
renders: the driver renders on each full pass, so a change is dated at the next render that
sees it, and a state shorter than the gap between two renders can go unseen.

Several scopes can work one repo, so a scope **claims** each issue it plans to act on with an
`fr:claimed` label and a marker comment. Another scope's claim is hands-off. Taking one over
(`fr triage claim take`) or releasing it is the operator's call, never yours. When a scope
has stopped for good, `fr triage scope retire <id>` releases all its claims. For a closed
issue it also removes both `fr:` labels, because that issue's work is over. The
[herdr guide](../herdr-control-sessions.md) and the [cloud guide](../cloud-setup.md) cover
runners, restarts and the cloud driver. [The wave driver](fr-wave-driver.md) walks through
what one pass does and where you act.

### History

`fr triage history render` draws `history.html`, which answers "How did we get here?". A
bar at the top of the screen stays in view and links to its three sections.

The **Replay** is the Batches board over time. Drag the slider, press play, or use the left and
right arrow keys while the slider has focus, and every batch sits in the column where it stood
at that moment. The board is the Batches board's own columns: it takes the page's whole
width, each column header shows how many issues the column's batches hold at that moment, and a click
on the header folds the column or opens it again. A column you never clicked is folded while it
holds no card; one you fold or open stays that way as the slider moves. Each wave has its own colour, and each
card shows a shade of its wave's colour as a thin line under its title, so the cards of one
wave read as a family as they move between columns. A card keeps its colour at every step. A
column's title takes the colour of the card that arrived in it last. The colours come from the
page's theme, so they read on a light and a dark screen. The step menu sets how far one step goes: 1 hour, 6 hours, 1 day, 1 week or
the next change. Each card shows the batch, its title, its wave and how long it has run. Each
stored snapshot is a mark on the slider. Click one and the figures and changes of that
snapshot show under the board. Between marks, the panel shows the latest snapshot before the
slider's time, with that snapshot's time at its top.

Two sources feed the replay. The dwell ledger knows the exact column of a batch, but only
since the ledger began. Before that, fr rebuilds the column from the events in the
judgements file, such as a dispatch, a merge or a cancel. A rebuilt figure is marked `≈`, and the
slider shades the stretch where the whole replay is rebuilt. In that stretch the Needs you
lanes stay empty, because fr never recorded when a gate label arrived. Without JavaScript the
section says the replay needs it.

The **Finished waves** section is one table with a row per wave: its first dispatch, its end,
how many batches merged, were cancelled or ended another way, its wall time, its CI cycles and
its longest batch. A `≈` means the end of a batch was estimated from its last event. Press a
wave's name to open its batches, the part of the merge queue report that holds its batches'
pull requests, and its time per column. A repo's queue is one continuous record, so one report
can hold several waves. The Batches page shows each repo's newest report without a finished
wave's pull requests; the older reports it no longer shows are in one fold below the table,
"Earlier queue reports".

The **Archive** section links every page under `history/archive/` in the state directory,
newest name first, or says "No archived pages." A linked page is a frozen record. The
History page never copies its text into itself.

## fr-origins: where did the bugs come from?

You can read an issue and the code it names. A classification done in chat dies with the
session; `fr triage origins` keeps it, so a re-run costs only what arrived.

```bash
fr triage origins collect --repo example-org/example-repo --since 2026-10-01
fr triage origins check   --repo example-org/example-repo
fr triage origins render  --repo example-org/example-repo
```

`collect` writes `origins-facts.json`; you write `origins.yaml`, one classification per
issue; `render` builds `origins.html`. Collect refuses a window wider than one page, and
names a `--since` that the page does cover. It also keeps the pull requests merged since
that date, so the page can show each one's title and merge date. Collect keeps a title only
when the author is trusted. For any other author the page shows "title withheld". The "Every issue" section
has a filter for open, closed or all issues and one fold for each category below, each with
its count; the filter updates the counts. In the list of pull requests that left work
behind, each row opens to the issues that name it. The PR list is read once per repo,
newest created first. When it comes back full, collect warns: a PR created before the
oldest one read but merged inside the window can lie beyond it, and then shows
"not collected". A pull request the file does not hold
(merged before the window, or collected by an older fr) shows "not collected". The categories describe what the defect *is*, not who noticed it:

- **latent**: always there, nothing changed it;
- **regression**: a change broke something that worked, and you can name the pull request;
- **new-feature**: a defect in something recently added;
- **leftover**: work a PR should have finished and did not;
- **gap**: a missing capability or test nobody claimed;
- **duplicate**: the same defect as another issue; name it.

Each entry also carries a source (`pipeline`, `recording` or `hand`) and a severity. A
regression with no `pr:` is invalid, and one bad entry makes every verb that reads the file
exit 2. Read the body and the code; a title is a hypothesis. The page ends with `causes:`,
each linked to the batch that addresses it and a one-line process change.

## What does triage not do?

- The engine ranks nothing. Every tier is your judgement.
- `check` is as current as the last `collect`.
- Each render rewrites the pages; hand-written analysis goes in the fragments listed in
  each page's `manifest.yaml`, never in an edited page.
- Keep state and pages local for any repo that is not yours. A privacy guard refuses to
  batch a private repo's issue into a scope whose state repo is public, and refuses to push
  or export a file that names such a repo.

## Where do you go next?

- [fr-goal](01-fr-goal.md) is the run a batch becomes (fr-debugging for a batch created
  with the debug skill).
- [fr-audit](fr-audit.md) draws the architecture page and the cost of a run.
- [fr-acceptance](fr-acceptance.md) covers the post-merge walks that keep an issue open.
