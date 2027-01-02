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
  - packages/fr/src/fr/commands/triage_state_cmd.py
  - packages/fr/src/fr/commands/triage_batch_cmd.py
  - packages/fr/src/fr/commands/triage_origins_cmd.py
  - packages/fr/src/fr/commands/triage_kanban_cmd.py
  - packages/fr/src/fr/commands/triage_drive_loop.py
---

For the checks on a queue slot, including how quiet CI identifies each contributing
pull request, see [the wave driver](fr-wave-driver.md).

`fr triage check` reports an unstated `queue.release` separately from the retired
`workflow` mode. Unstated means `none` (drive without releases). For `workflow`,
fr refuses dispatch, adoption, queue admission and foreground merge in that repo until
you set `train` or `none`. The board shows the refusal even without `queue.ci` and
the driver keeps serving the rest of the scope.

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

The consequence is cheap sync. A second triage is the same loop. `check` compares the facts
of the last collect with your judgements and names what is still open to act on: what has no
judgement, what shipped and what went missing. An issue that you judged is not in the work
queue again. A finding that nobody acted on is, on every run, because `check` keeps no record
of what it told you before.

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
schema: 23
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
Some lists in the file are the engine's alone, and you never write them: the batches' events,
the merge queues, and `baselines:`, where the driver keeps the commit each merged gated PR
landed with (schema 19), so it judges the PR's gates by what that commit held. From schema 20
an approval also holds the digest of the PR's change fragment on `fr`. Schema 21 adds a batch's
`waivers`, which only `fr triage batch waive` writes. From schema 22 a merge queue also records
each re-run of a combination whose CI ran out of time, and the hold that follows them (see
[the wave driver](fr-wave-driver.md)).

Then draw the pages:

```bash
fr triage overview --repo example-org/example-repo --open
```

You get three pages. `overview.html`, the Overview, holds the decisions. Three sections start
open: what needs you right now, grouped by the kind of need (failing CI, a stale dispatch, an
unplaced issue, and so on); the active waves, each with how many of its batches are merged,
merged with issues still open, in flight, waiting or ended without merging, and how many need
you; and the driver's order for what is next. Three start closed: the other unfinished waves,
what changed since the last report, and all the batches. The page remembers in your browser each
section you open or close, and marks a closed one `changed` when its contents differ from what
you last saw. A long group or list shows its first rows and keeps the rest behind "Show all".
`roadmap.html`, the Roadmap, answers "What matters most, and why?", and `issues.html` holds the
lists, on two sides: **Issues**, with the one list of every issue, the possible duplicates,
patterns and debt, and **Pull requests**, with the open pull requests. (`fr triage backlog` and
`fr triage render` are old names of this command; each says so, then does the same, and a
render deletes the old `backlog.html`.)

### What does the issue list hold?

Every issue of the forge facts is in the list exactly once, as a row that opens in the
inspector, closed issues included. Grouped by tier, the default, its groups are Unranked, each
tier, Parked, Awaiting live, Duplicates, Debt and Other, and an issue is in the first of these
that applies: awaiting its live walk; debt (owed, `fr:owed`, or a debt report); judged a
duplicate (the row names its original); parked while open; its tier; unranked while open and
admitted; anything else. Unranked and every tier are listed, even when empty, while nothing
filters the list; another group only when it holds an issue.

A parked row says why in the ranking's own words: its note, else its detail, named as the
ranking's note or detail, at most two lines in the row and whole in the inspector. With
neither, the row says that no reason was recorded; fr never words or guesses one, and the
search finds the reason's words. An issue has one state: Awaiting live, else Done (its stage is
closed or merged), else Not done.

### How do you read an issue and filter a list?

Click an issue, an Issues row or an issue key on any page, and it opens in the inspector, a
panel at the right edge; the list stays where it was and marks the issue you opened. A click
with Ctrl, Cmd, Shift or Alt held, or with the middle button, follows the key to the forge
instead. The copy of the Batches page that `fr triage batches --publish` hands out has no
inspector: its keys link to the forge.

The inspector shows what the page's sources hold of the issue: its stage, kind,
severity, size, theme, tier, whether it was verified, the dates it was filed and closed, the
ranking's detail and note, patterns, duplicates, labels, the parent issue, its pull requests
and the batches it is in, each with the batch's wave and stage. An unranked issue shows the
start of its text instead. On Origins it shows the issue from the defect facts and its
classification from `origins.yaml`; an issue the defect facts do not hold yet is shown from
the forge facts, as on the other pages. It names each source it read and that source's time.
Every page but Issues links the same issue there, when the Issues page exists and the forge
facts hold the issue.

**Previous** and **Next** step through the issues the page shows, with the position ("3 of
48") beside them, and **Full width** gives the inspector the whole window below the top bar.
Drag its left edge, or use the arrow keys on it, to set its width, up to 70% of the window;
the width is remembered for every page of the scope. Below 900px it covers the window, and its
Back control returns to the list.

The address names the issue: `issues.html#inspect=super-fr%232311`, the `#` of the key
written `%23`; a key names one issue, as a group may not hold two repos of one name. Open
that address and the page opens the issue in the inspector, and brings its row into view when
the side's filters show it. A row they hide stays hidden, and the position reads "not in the
list": on a first visit the starting filter, State: Not done or Awaiting live, hides every
done issue. The browser's Back closes an inspector you opened with a click or a key, and
Forward opens it again; one its address opened closes with **Close** or `Esc`. A reload keeps
the issue, the page's position and the sections you opened.

| Key | What it does |
|-----|--------------|
| `j`, `k` | the next or previous issue the page shows; in the inspector while it is open |
| `Enter` | open the issue in focus; again, move into the inspector |
| `Esc` | close an open menu or the key list, then the inspector |
| `/` | go to the search field of the side or page that shows |
| `?` | list the keys |

The keys do nothing while you type in a field or hold a modifier key. The Keys button opens
the same list, which can turn the letter and symbol keys off for every page.

Overview, Roadmap, Issues and Origins each have a filter bar: a search field, **Add filter**, a
chip for each filter in use, **Views**, on Issues **Group by** and the sort, **Clear** and how
many items it shows of how many. Where the bar is narrow, on a phone or beside the open
inspector, the grouping and the sort are in the Views menu. Values of one filter are
alternatives; different filters all have to match. An item with no value for a filter matches
none of its values, except "not set", which size, severity, theme, kind and tier offer.
Overview filters the batches of its two wave sections and of All batches by the kinds of their
issues and by their stage; the planned merge order follows the cards. Origins filters "Every
issue" by state and category. Roadmap filters its initiatives by progress (open, awaiting
design, unknown or completed), main stage, dependency (waiting on a prerequisite, unknown
prerequisite, has other initiatives waiting, has a suggested link), ranking, parking and source (an epic,
a chart or a group; one that is both an epic and a chart matches either), in both its views, and
its search finds the titles of their issues too; a stage with no initiative left is hidden with
its heading. While a filter or the search is in use, a section of Roadmap you have closed opens
when it holds a match, and closes again after.

Issues has two sides, and a switch above all its sections names both with their counts. One
side shows at a time, each with its own bar: nothing set on one changes what the other shows,
and each remembers its own filters, grouping and sort. The **Issues** side filters the list by
state, stage, tier, size, severity, theme, kind, parked (with a reason, no reason recorded, not
parked), duplicates (judged a duplicate, has judged duplicates, possible duplicate, none), debt
(owed, debt report, none), whether it was verified and, in a scope of several repos, repo. The
tier "unranked" is the Unranked group; an issue with no judgement in any other group has the
tier "not set". It groups by tier, state, stage, theme, severity, size, kind, repo (in a scope
of several repos) or not at all, every issue in one group, "not set" last, and sorts by
priority, cheapest first, oldest, number, most severe or newest inside each group. It starts
with the filter State: Not done or Awaiting live, a chip like any other, used only while
neither the address nor your browser holds a choice: clear it and it stays cleared. Under a
filter or a search, a group no issue matches is left out, and the list says how many of the
groups that hold issues were. The **Pull requests** side filters the open pull requests by CI
and merge conflicts and groups them by either, in a scope of several repos by repo too, and
sorts them as listed, oldest first or by number. The Debt section keeps its figures per repo,
and each repo with an owed issue or a debt report has a link that shows exactly those in the
list.

On Issues, Overview and Origins every count reads `total (matching)`, `147 (33)`: the total is
every item, the number in brackets those that pass the search and the filters now, and while
nothing filters a count is the total alone. It stands on the two sides of the switch, on the
issue list and the pull requests, on each group, on Overview's Active waves and Other
unfinished waves (which count waves, one matching when one of its batches does), each wave and
All batches, and on Origins' groups. Each value in a filter's menu shows its own count the same
way: how many items have it, and how many of those pass the search and the other filters, so
you see what choosing it would show. Each item counts once per heading, however often the page
shows it. Roadmap's section counts stay the number of initiatives each holds.

Once you change a filter, the address carries the side (`show=prs` for the pull requests),
the grouping (`group=theme`), the filters, the search and the sort, so a copied address shows
the same list: `issues.html#stage=pr-ready,in-progress&sort=cheap`, or `filter=none` when you
cleared them. A filter or value the bar does not know is left out, and the bar says so; a value
it knows that no item on the page holds selects nothing. The filters, grouping and sort you
used last come back on your next visit, per scope, page and side; the search does not. An
address that carries a filter, a search or a sort wins for that visit, without the starting
filter, and is not remembered until you change something; one that carries only a grouping
takes that grouping and keeps your last filters, or the starting one. Addresses, views and
remembered filters from before the two sides still work: one whose filters are all pull
request filters opens, or is listed, on the Pull requests side, and one with no grouping groups
by tier. A link to a section, tier, group, wave, batch or card turns to the side and the
grouping that hold it and, when the filters hide it, clears them first, and the bar says so. A
link that names only an issue or pull request to open in the inspector turns to the side that
lists it, which keeps its own filters, search and grouping.

**Views** saves the current filters, search, sort and grouping under a name, and applies,
replaces or deletes a saved view. Views are kept in your browser per scope, page and side. The
Issues side has built-in views that cannot be deleted: Not done, Awaiting live, Parked,
Duplicates, Debt, Done, In flight, Untouched, Verified and XS and S; the Pull requests side has
Red CI and Conflicts; Roadmap has two, Parked and Unranked. Where the browser keeps nothing,
the inspector, the keys and the filters still work, nothing is remembered, and saving a view
says why it cannot. With scripts off every page but History's Replay is complete: Issues shows
both sides one under the other, grouped by tier, with the totals, its rows open in place, keys
are links to the forge, and there is no switch, bar or Group by.

When several judged issues share a subsystem, propose them as a batch:

```bash
fr triage batch create merged-trust --repo example-org/example-repo --title "Stop trusting merged state" \
    --issue "example-repo#435" --issue "example-repo#469"
```

## When an old collected close-out blocks a placement move

A move or the quiet rollout inventory may still show a `chore/closeout-…` start
from an older driver. On the host that owns that scope, stop the driver and preview
the exact item the refusal names. Use the original `--org` or `--repo` (including
the whole list for a group), not just the repository being moved.

```bash
fr triage reconcile-closeout --org example --item example/widgets/run/closeout-2026-01-02-1
```

fr checks the batches' dispatch PRs and the archive PR on the forge, looking up the
exact archive branch even if its PR number was never recorded. Both kinds of PR must
come from this repo and an allowed author (`pr_authors`, or the authenticated user
when no list is configured). If no PR was opened,
first check that the session has stopped, then add `--inactive`. Only when the
branch is also absent and there is no evidence of an outstanding archive can fr
record **closed without an archive**, not merged. An open, conflicting or unreadable
PR still holds the move. No elapsed time settles a start. A prior cancelled dispatch
or a closed, unmerged collection does not rule out a later retry. A PR claimed by
another archive or a collected branch shared by two repos is ambiguous and refuses.

Review the result and repeat with `--yes` to record it. A scope with a state branch
must be in sync first (`fr triage state fetch` with the same scope); fr pushes the
outcome there too, refusing a deleted state branch or unrelated local edits. If the
push landed but the local base could not be saved, run the same state fetch to repair
it. A local-only scope stays local. For a pre-S1 cache, confirm which copy is live
before naming it explicitly with `--dir`. Retry the inventory or move:
another scope or an independent batch close-out can still hold it. Neither the move
nor inventory performs reconciliation.

Of the scopes in this host's triage cache, the move reads only those that cover the repo:
the repo's own, its owner's, or a group that lists it. fr also reads a scope when it cannot
tell what the scope covers. It then reads every triage state branch on origin and on the
state repos that those scopes or the repo's own settings name, and a branch it cannot read holds the move.

A scope may keep its state in a repo that fr cannot read, for example one that was deleted.
fr then refuses, because "not found" does not prove that nothing is in flight. The refusal
names each scope directory that recorded the state repo. If that repo is gone for good, move
each named directory out of `~/.cache/fr/triage/`. fr then no longer reads that scope on this
host, and its files are kept. Its claims on issues stay until you run
`fr triage scope retire <id> --yes` from another scope (`fr triage claim list` shows the id;
add `--force` while one of its claims is still fresh). When the repo's own settings name the
state repo, the refusal names the `triage.state_repo` setting instead: change it there.

## Which files hold the state, and who writes them?

The first collection under the new debug rules fixes one cutover for the
whole scope. `debug-cutover.yaml` on the state branch records which
placement tips were readable then. A legacy planless debug fix needs the
same delivered run, branch, PR and head there and now, and an independent
debug dispatch. A missing clone or later addition gets no retrospective
credit. Until the writer publishes that snapshot, the queue holds the fix.
An explicit operations hold still applies.

Everything lives in the scope's state directory, `~/.cache/fr/triage/<scope>/` (`--dir`
picks another). A scope is `owner--repo` for `--repo`, or the owner for `--org`;
`--repo A/B,C/D` is a group. The directory is its own git repository. It holds the objects
of the scope's state branch and the remote it pushes to, so fr syncs the state with no
product clone. A repo's `.fr/` holds configuration only, never triage state.

Under quiet, `collect` can read guarded `.fr/triage.yaml` values such as `pr_authors`,
`queue` and `post_merge` at the exact commit of a current
[owner grant](../merge-protection.md#trust-one-quiet-configuration-commit).
These values are available to the collecting process for that pass only. The driver
can use them after reloading its facts, but `facts.json` omits them: a separate
command cannot inherit trusted authors or commands from a previous grant. Where
the grant supplied trusted authors, saved facts also omit claims, closed-issue
settlements and admissions, and withhold text that needed that trust. The refusal
for retired `queue.release: workflow` is kept even in saved facts.
The setting `triage.state_repo` still needs real protection.

| File | Written by | Holds |
|---|---|---|
| `facts.json` | `fr triage collect` | forge data: issues, labels, PRs (it only reads the forge) |
| `judgements.yaml` | **you**, plus the `batch` verbs | tiers, rankings, kinds, patterns, batches |
| `overview.html`, `roadmap.html`, `issues.html`, `batches.html` | `overview`, `batches` | the pages |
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
name, even over a newer state file, and removes one the repo deleted. Nothing runs that import
for you: the wave driver no longer exports or imports, so do it by hand after the edit lands
on the default branch. To keep the state's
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
<owner>/<repo>` in that repo's `.fr/settings.yaml` (in its configuration space: on
`fr-config` under quiet), which then declares `schema: 2`. fr uses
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

It prints sets, not verdicts. Whatever they hold, it exits 0. It exits 2 when it cannot read its
inputs: no `facts.json` yet (run `fr triage collect` first), facts of another scope, or a
`judgements.yaml` that does not load. The sets are:

- **unranked**, issues and PRs: your work queue;
- **settled**: judged, and now at the stage closed or merged. An issue is at the stage merged as
  soon as a pull request linked to it merged, so it can still be open. A parent issue is not,
  while one of its child issues is open or could not be read. Report what shipped and keep the
  judgement;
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
- **obsolete batches**: batches never dispatched whose members are all closed or waiting for a
  live walk (`fr:awaiting-live`: the fix merged, and the issue stays open until someone walks
  it). They no longer hold up a wave. A batch not yet dispatched that waits on one is blocked
  until you waive that prerequisite (`fr triage batch waive`) or remove it from `after`
  (`fr triage batch edit`). Retire one with `fr triage batch cancel <id> --yes`, which closes
  nothing;
- **stale members**: closed members of a batch still proposed, listed by batch, so you can
  edit them out before you dispatch it;
- **plan overlap**: two unmerged batches whose plans name the same file. Each plan lists the
  files its phases will touch, and that list is on the batch's branch long before its pull
  request is ready. `check` compares the lists of every batch that is dispatched or has an open
  pull request. A file one plan names exactly and the other names by a pattern counts as
  shared. Two patterns never count, because they would flag almost every pair. Files the repo
  generates, files every batch bumps, and batches ordered with `after` are left out.
  Standalone reports can still show generated and version files if the exclusions
  came only from an owner grant: those settings are not saved in facts. It is
  advice only: it reads the branches your local clone already has, never fetches, and changes
  nothing. `check` reads only the clone you run it in, so it compares only the batches of that
  clone's repo. The Batches page does the same when you run `fr triage batches` yourself, and
  reads every clone the driver was given when the driver writes it. A batch it
  could not read is listed with the reason, so an empty set means nothing overlaps, not that
  nothing was read. To fix an overlap, merge the
  two batches, or run `fr triage batch edit <id> --after <other>`, or give one a later wave;
- **unplaced**: open issues that have no place yet. Only a batch that is still open is a
  place: the open members of a cancelled, abandoned or finished batch count as unplaced. The
  set leaves out a member of a feature group, an issue you parked, one you judged a duplicate, and
  the issues that have a set of their own (awaiting live, debt digests, owed and untrusted);
- **stale dispatch**, **awaiting live**, **duplicate candidates**: batches
  that went quiet, issues waiting on a post-merge walk, and pairs the
  engine proposes as duplicates. A proposal is not a verdict: you judge every group.

### Roadmap

Roadmap has one card for each initiative: a ranked entry under `features:`, a tracked epic (a
published index, or an issue an entry or a chart names as its epic) or a chart on the chart
branch. Whatever names it, and however often, an initiative has one card, and its address stays
the same when its chart is published (collect again then: until you do, its progress is
unknown). The cards come in three sections: the ranked ones,
grouped by rank, then the ones nobody has ranked, then, folded, the completed ones. A rank held by
more than one says how many tie: they are equally important, and their order is by title only.
Rank is importance: not readiness, and not the order of work. fr never computes a rank.

A card shows the entry's `why` and `start`, when the entry was assessed and, on a line of its own,
when the issue states were collected and the chart branch was committed. It counts the issues as
closed, open and unknown, says what is unknown and why (with the reason collect recorded),
names the issues it shares with another card and the epic it is part of, and lists its open issues first. An initiative is completed only
on evidence: nothing of it open or unknown, no sub-feature without an issue unless its chart
is recorded closed, and no merged work of it, its epic's own issue's included, that still holds
a post-merge gate (the card then says `Not completed:` and names the gate and the issue; one
its epic's own merged work holds, open or closed, is named whatever else keeps it open). An
epic's own issue must be closed too, and a chart with no issue must be recorded closed. An epic
nested in it (a member that is another initiative's own issue) must itself be completed: while
it is not, the card names it; while its progress is unknown, so is this one's, and epics that
nest each other in a loop are of unknown progress, as is whatever nests them. One whose progress
is unknown stays in the open sections.

#### Stages

Each issue of an initiative, and each sub-feature of its chart with no issue yet, is a
workstream, and each workstream is at one stage. What proves each:

| Stage | What puts a workstream there |
|-------|------------------------------|
| Exploring | a sub-feature with no issue that no archived spec delivered |
| Planned | an open issue nobody started (its stage is `backlog` or `blocked`) |
| Building | dispatched (`fr:in-progress`), or its pull request is a draft. A draft whose run cursor could not be read says that whether its run delivered was not read |
| In review | its pull request is ready for review, or a draft whose run has delivered |
| Merged | merged, and it says what it still waits for: a named post-merge gate still owed, its live walk (`fr:awaiting-live`), its issue still open (with any gate its merged work owes), no post-merge check asked for, or that whether one was asked for is not recorded (its labels cannot be told, or it is in a repo the scope does not collect, or the issue itself was not collected) |
| Verified | closed, a post-merge gate of its merged pull request has a recorded pass that counts, and no gate is held |
| Closed | no stage: closed with no merged pull request on record (an issue the facts do not hold says its pull requests were not collected), or a sub-feature with no issue that an archived spec delivered (named) or whose chart is recorded closed |
| Unknown | no stage: its state is not known, with why (an issue not collected, a chart or the specs that could deliver it not read) |

Merged is not Verified. A closed issue, a merge, or labels that were not read never read as
Verified: only a counted pass does. A held gate (`gate:tester`, `gate:ops-post`, a pass that
does not count, a malformed hold) keeps the initiative out of Completed; verification that is
merely not recorded does not, and the card says how many of its workstreams that concerns.

An initiative's main stage is decided in order: the least advanced of its workstreams under way
(Building, In review, or Merged with a gate owed, a live walk awaited or its issue still open);
else Exploring before Planned; else Unknown, when one is unknown or its list was not read in
full; else, all finished, Merged if any is, else Closed, else Verified. What is known decides
first: beside work under way or not started, an unknown workstream does not change the main
stage, and the breakdown says how many could. A workstream that is another initiative's epic
takes that one's main stage and links to its card. Parking hides no stage: a parked initiative
or issue keeps its stage, marked parked beside it.

Each card shows its main stage beside its progress, how many workstreams are at each stage, and
**Workstreams**, which lists each one under its stage with what it rests on. Roadmap has two
views of the same initiatives: **Priority**, the default, is the cards by rank; **Lifecycle**
lists each initiative that is not completed once, under its main stage in the order above, with
its rank, its breakdown, its workstreams and a link to its card, and the completed ones in a
closed section of their own. `roadmap.html#lifecycle` opens Lifecycle with the view switch in
sight. A step through the history that opens or closes an issue (closing it with Esc or Close
is one) keeps the view on screen; any other step Back or Forward, an issue open on both sides
included, shows the view the reader left that entry in, or the one its address names when none
was kept. **Expand all workstreams**
opens the list of every initiative the filters show at once without remembering it, and its label always says what a
click does: **Collapse all workstreams** once every list is open; it leaves the lists of the
closed Completed section alone unless they are the only ones, when it opens that section. With
scripts off both views show, one after the other, and each list opens on its own. A view or an
expanded list never changes how many initiatives are counted.

#### Dependencies

Each card also shows how its workstreams depend on those of other initiatives, from the
relationships of the charts ([Link one epic to another](../epics.md#link-one-epic-to-another)),
closed charts included. Roadmap reads them by the rule `fr epic check --ready` and `fr epic
links` use, so a link reads the same on the page as in a terminal:

- **Waits on** lists each prerequisite of its unfinished workstreams, a confirmed `needs` row
  or a `Needs` inside the chart: *blocking* while the work it needs is not delivered, *unknown*
  when that cannot be told, and *satisfied* once it is delivered (its issue closed, or, with no
  issue, an archived spec that names it). Blocking and unknown ones come first; the satisfied
  ones are behind a control of their own. A row whose `From` is empty, or names no child of the
  chart, holds every sub-feature of the chart, as `fr epic check --ready` reads it.
- **Suggested** lists the rows no decision confirms, either way, whatever their state: a row
  with no decision whose `To` names nothing is still a suggestion. A suggestion never blocks and
  nothing waits on it. A shared overview, a wave, a batch order or related work is never a
  prerequisite.
- **Of finished work** lists the links whose work, of the workstreams this card holds of them, is
  finished: they hold none of its work, set no filter value and are never shown as blocking,
  and keep their evidence. A row that holds several workstreams may be finished on one card and
  not on another; when the card also holds what such a link needs, and the work of another card
  still waits through it, the link stands under **Waiting on this** too. An issue no card has a
  workstream of is finished when it is closed and its merged work owes nothing, as a closed
  workstream would be.
- **Waiting on this** says how many unfinished workstreams of other initiatives wait on its
  work, through confirmed links that are not satisfied, directly and through others, each
  counted once however many paths reach it, and names every initiative they are workstreams of;
  **Workstreams of other initiatives waiting** lists them. A cycle ends the count. What waits
  only through a link of unknown state is counted apart, as what may wait. Its own unfinished
  workstreams that wait on others of its own are counted apart again, in a sentence of their
  own, those that wait only through a link of unknown state apart from the rest. Then each
  link of another card that needs its work, with a link to that link's evidence.
- **Overview** and **Related** name the chart it is part of and its related work, under their
  own names, on the card of the chart that declares them only; related work that is an epic
  with a card of its own links to that card, which lists the relation too.

Each link names the workstream at both ends, with its issue, its stage and whether it is parked,
and links to the card of the chart or index that names that end: one issue is one workstream,
counted once, on every card that holds it, but an end a chart names belongs to that chart's
initiative. A chart's card holds every child of the chart, whether or not it joins an epic. Under it is its evidence: the row's reason and the
decision that confirmed it, or that no decision confirms it, or that the chart's `Needs` column
declares it; where it was read, the chart and the commit date of its branch; what its state
rests on, in the words of the rule; and, for a satisfied prerequisite, what its work still owes
of its verification, asked of the work whatever its stage: each post-merge gate still held and
each live walk still awaited, of its own issue and of every issue nested below it at any depth
(what its card holds, its native children, its index's rows and the children of every chart that
names it, with or without a card), and whether a check was asked for when that is not recorded. Each link's row on the card of the workstream that
needs it has an address of its own, such as `roadmap.html#link-triage-l2` for row `L2` of chart
`triage`, which opens whatever folds it.

What cannot be read is unknown with why, never satisfied and never absent: a target in a chart
that cannot be read or is not there, a child the chart does not hold, an issue whose state was
not collected, and a target with no issue when an archived spec that could deliver it cannot be
read. A target in a chart that cannot be read is placed through that epic's published index when
there is one, so what waits on it counts on its card. A card whose chart was not read says its
links were not read. When any chart that could hold a link was not read, its own chart file
apart, a whole branch of its own repo or another included, or which chart is its own is
ambiguous, every sentence that says nothing waits, or nothing is linked, says it of the charts
that were read and names what was not. A card whose ranked entry identifies nothing (its repo
is ambiguous or names none of the scope, for the epic, the chart or every id) says its links are
not known and claims nothing absent; a group that identifies only some of its ids names the
others in each such sentence. For an epic whose chart was not read but whose index is published, the card reads
the index instead and says so: an index gives no reason, does not name a target chart that has
no issue (that prerequisite is unknown) and cannot list what charts that are not published need
of it, so links may be missing. Facts older than schema 28 do not hold an index's relationships:
a card read from an index then says they were not collected and claims nothing absent, keeping
the Needs of its sub-features, and every other card names them among what was not read. An
index is never read when a chart of its epic was: when two
charts name one epic, or its index names a chart that does not name it, the card says which
chart is its own is ambiguous, so its links are not known here: they stand on the charts'
cards. A chart nobody ranked
or published still has its card, and is named as the other end of a link, on Roadmap only.

Charts are read from the clone the command runs in (or the driver's), at the last fetched commit
of the branch that holds them. A repo whose charts were not read is a note at the top, never an
empty list, and its published epics that would read as completed or as `awaiting design` are
unknown, because only the chart can confirm it: run the command in a clone of that repo. In a
stealth repo run it in the stealth workspace. An ordinary clone is read as `repo`: its charts are missing and no note says
so. A file whose name is no epic slug is a note too. Like Overview and Issues, Roadmap says at
the top which repos were skipped and which lists may have been cut. A chart nobody ranked or
published shows on Roadmap only.

Overview's Next up offers the ranked initiatives that are not parked and have an open issue to
start (for an epic, an open native child), and links each to its card. It leaves out an epic
whose child list was not read in full. The old address of the ranked
features, `issues.html#ranked-features`, lands on a line that links to Roadmap.

For a ranked feature backed by a [GitHub epic](../epics.md#read-relationships-on-the-triage-board),
use `epic: "example-repo#1189"` in `features`, instead of `ids`, and for a chart, published or
not, `chart: "example-repo:<slug>"`: an entry names one of the three. Keep the rank, title, why
and start. Membership comes from native children when the board is read. A Roadmap card also
lists and counts the issues its index or chart names. An incomplete child list says `child
list not collected`, not zero children. An open epic whose child list was read in full and is
empty shows `awaiting design`, ranked or not, unless its index or its chart lists a sub-feature. Recollect if your facts
predate schema 26.

Two more keys of an entry need judgements schema 23. `assessed_at: 2026-12-30` is the day you
last weighed its rank and `why`: set it whenever you do, and the card shows it and its age;
without it the card names the whole ranking's `ranked_at`. `parked: "waits for the Q3 budget"`
puts the whole initiative aside: its card and counts stay, and it leaves Next up. An initiative
whose open issues are all judged `kind: parked` is parked too, unless something of it is unknown
or a sub-feature has no issue yet; the judgement of an epic's own
issue never parks it.

`check` reports a closed parent with open children, a parent whose complete nonempty child list
is all closed, and an open trusted epic without a ranked feature. Old merged PRs stay in the
history but do not settle an open parent whose children are outstanding or unread.

For `check`, Next up and the order of batches, an index from an identified, trusted author
supplies order, not membership.
If only a local owner grant qualifies the author, the index lasts for that pass.
Neither saved facts nor a partial refresh carries it forward. Native children and
their states remain, even for parents outside the issue list. An index from the
viewer or a verified owner, member or collaborator keeps its independent authority.

The board warns when an open batch member has a direct indexed need that is open,
including an unbatched need. An explicit `after` naming a batch that holds the
prerequisite covers the warning;
an earlier wave alone does not. This advice does not schedule work, change readiness or
replace the independent rules for closing a parent.

A binding prerequisite in another chart, as the index discloses it, counts as a need too.
When the index has no issue for it, or its issue's state cannot be read, the warning says it
cannot be judged. An `after` naming the batch that holds a known issue covers it, whatever
its state. Facts keep these
from schema 28; recollect if yours predate it.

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

A driver checking an older batch reads its recorded workflow version. Installing a
newer default does not change what an earlier run delivered. A run paused after a
review still owes delivery.

A **batch** is a group of judged issues delivered as one [fr-goal](01-fr-goal.md) run (an
fr-debugging run for a batch created or edited with `--skill debug`) and one pull request. The `fr triage batch` verbs are `list`, `create`, `edit`, `cancel`, `waive`,
`suggest` (candidate groupings, and each pair of batches in one wave of one repo that expect to change the same file, where an issue such as `owner/repo#12`, `origin/main`, and the name of a repo that the scope collects or that the same text cites with an issue number are no files; input, never the answer), `dispatch`, `adopt`, `merge`,
`drive`, `replace` and `focus` (`closeout`, `defer` and `requeue` are gone, and `queue-retry` is now `fr triage queue retry`). `dispatch`, `merge` and `cancel` write to the
forge only with `--yes`; without it they print the plan. A `cancel` of a batch that was never
dispatched labels and comments nothing, needs no clone, and only releases the claims of this scope.

`dispatch` reads the target repo's model bindings and your user bindings before starting
the runner. A missing `models.yaml` supplies no bindings. A clone that
cannot tell whether the repo has one (it is shallow, or fetches some branches only) stops
dispatch and names the fetch to run. An unreadable file, invalid UTF-8
or malformed YAML stops dispatch with exit 2. The message names the file and problem,
including the YAML line and column when available. Fix the file and retry; the batch has
not been marked in progress.

`create` and `edit` check proposed members against the forge. Use a child instead of
an issue with native children (even closed ones) or a trusted [epic index](../epics.md).
An unreadable relationship is not an empty child list. If an issue gains an open
child after admission, the dispatch brief uses `Refs` rather than asking the PR to close it.

`adopt` takes a session that is already on the batch's branch. With `--branch <default branch>`
it takes one that works in the base clone, when that clone is clean and has nothing unpushed, and
moves it to a workspace on the batch's branch. It takes no other branch: under quiet and stealth,
the only placements the batch engine serves, a branch name is the feature's path below the
placement's root, and renaming one is not built yet, so `adopt` refuses a rename before it calls
the forge.
Only that rename pushes a branch, opens a pull request, closes the old one or deletes the old
remote branch, so no adoption makes these writes, or asks about them, today. For the rename, a
push and the deletion of the branch count as `git.push` writes, and the two pull request writes
as `git.pr` ones. Where the batch's repo sets one of them to `ask`, `adopt` lists those writes
without `--yes`; with `--yes` it asks you once on the terminal, and refuses with no terminal.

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
`after`. A batch with prerequisites starts only once each one's merge commit is on its
repository's default branch; for a prerequisite in the batch's own repository, it must also be
in the branch the worker starts from. A waived prerequisite's landing is not checked. Until then
the batch is held and the driver says why ([fr-wave-driver](fr-wave-driver.md) says how to
recover, and how to waive a prerequisite).
The driver merges ready pull requests through one merge queue per repo: it tests each
ready pull request on top of the ones ahead of it, in the order they became ready, and lands
the tested result. A pull request that changes a file one ahead of it also changes waits behind
the others (fr-wave-driver says how, and how a trial merge hands it back early). A repo needs a `queue:` block in `.fr/triage.yaml`, in its configuration space (on `fr-config` under quiet); without one the driver
holds every merge and says so under Needs you now. The driver also closes out what has landed
and dispatches what may start. Merging a batch pull request needs the operator's `approved-fr`
label, added by an account with write permission on the repo (and, where `.fr/triage.yaml` lists
[`approvers:`](../merge-protection.md#who-approves-a-merge), on that list), which holds while the pull request's own diff stays the same and,
under quiet, its change fragment on `fr` does too. A clean merge of the default
branch or an empty commit keeps it. A block of changes moved to another place in the file voids
it, even when the block itself is unchanged. The driver never writes to a pull request's branch.
It approves nothing by its own judgement: it adds the label only where you approved in advance
with `fr triage queue add --preapproved`. In a repo with an `approvers:` list, that needs a
`preapproved-fr` label from a login on the list too.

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

A batch's stage does not say what its session does now. While a driver runs, its session
watch reads every batch session each 15 seconds. A card of a batch in flight shows its facts,
each with its age: it waits for your answer, works (with the run's step), runs CI, waits in the
merge queue, and so on. Each open wait for your answer is a row under **Needs you now**, with the
batch, its issues, the tab to read, the command that reaches the session, its age, and the
last notice to the orchestrator. When the scope's `alert` command failed for the wait, the row
and the card end with `; the alert command failed: <cause>`. On herdr-core, the row also says
when no Herdr tab shows the worker, or when fr cannot tell. The driver tells the orchestrator
at once, after 5 minutes and after 15 minutes.
[fr-wave-driver](fr-wave-driver.md#what-does-each-batch-in-flight-do) lists the facts, and
[Waits and notices](../herdr-control-sessions.md#waits-and-notices) says how a notice is given.
On herdr-core the text of a question never leaves its session. A blocked Claude cloud session has
a **Session blocked** row on Overview, with the text that the cloud gives.

The board is drawn from the collected facts, but three of the driver's decisions need a live
read, so the Batches page, Overview's **Needs you now** and `fr triage queue list` make it
when they render, and only where it can change what they show:

- whether an `approved-fr` label counts, as
  [told below](#does-an-approval-count-on-the-page);
- a red PR whose CI failed only on cancelled jobs is the driver's to re-run. Its card says
  `re-run CI`, or that the re-run is under way, leaves the Reviewer lane, and it is no
  Failing CI row;
- a repo whose settings say `git.push: ask` or `git.pr: ask`, or whose settings cannot be
  read, shows its queue as held with the driver's reason. None of its PRs is ready or merging
  next.

The settings, and the gate checks that `.fr/ci.yaml` names, are read from the clone you run the
command in. For another repo of the scope a note says that they were not read, and a pull
request there whose CI failed only on cancelled jobs can still show red.

A read that fails never makes the board more optimistic: a first label that was not read does not
count and unread checks stay red. When a forge gives no answer, the render stops asking it about that
repo, so a dead forge costs these answers one timeout per repo. Each cause is one note per repo, naming its PRs, at the top of the
page, or one `note:` line on stderr for `fr triage queue list`, with any secret masked. Every
render reads these answers on the facts it draws; the pages the driver writes read them through
the driver's clones. A red PR of a batch the driver does not select keeps its Failing CI row.

`fr triage batches --watch` asks the forge what changed every `--interval` seconds while no
driver runs, and collects and renders again when something did or 15 minutes have passed. With
a low quota it waits four times as long. A driver keeps the board fresh itself, so the watch looks for one again after
its probes, once the collect has read the forge, before it renders and before it publishes.
When a driver has started, the watch stops that iteration there: it writes nothing more,
publishes nothing, and says once that a driver holds the lock. Found before the collect
writes, the driver costs that iteration its facts, its page and its pacing state; found later,
what is already written stays.

`fr triage batches` draws `batches.html`, a Kanban of every batch by lifecycle column. It has
four "Needs you" lanes (developer, reviewer, tester, devops), which the board decides from
the run's cursor, the PR's approval, whether the driver re-runs its CI, and the merged PR's
gate labels, never from a session's status. Below the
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
name who owns each Needs-you lane in `.fr/triage.yaml`, in its configuration space:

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

Under its hint each card has a dwell line: how long it is in its column, and what it waits for.
A card of a batch in flight shows the batch's facts there: `in PR open 3h 12m · CI running 45m`.
Any other card names the party it waits for, for example `waits for you 45m`. A Done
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
renders: the driver renders on each pass that is not quiet, and on a quiet one after a wait for
your answer or its notice changed, unless the quota is low. So a change is dated at the next
render that sees it, and a state shorter than the gap between two renders can go unseen.

Several scopes can work one repo, so a scope **claims** each issue it plans to act on with an
`fr:claimed` label and a marker comment. Another scope's claim is hands-off. Taking one over
(`fr triage claim take`) or releasing it is the operator's call, never yours. When a scope
has stopped for good, `fr triage scope retire <id>` releases all its claims. For a closed
issue it also removes both `fr:` labels, because that issue's work is over. The
[herdr guide](../herdr-control-sessions.md) and the [cloud guide](../cloud-setup.md) cover
runners, restarts and the cloud driver. [The wave driver](fr-wave-driver.md) walks through
what one pass does and where you act.

### Does an approval count on the page?

A page shows an `approved-fr` label in one of three ways:

- **It counts.** The queue shows the pull request as `ready`, and nothing is asked of you.
- **It does not count.** The queue shows `unapproved`. The card of a batch is in the Reviewer
  lane, and a Need says why and what to do.
- **The page could not tell.** The card and the queue's `waiting` line say what was not read. It
  is in no lane and is no Need, because the driver decides it on its next pass. The
  driver's own pages have this answer in every repo, also when the diff or the change fragment
  could not be read. A page that you draw has it only in a repo with an `approvers:` list.

The driver decides, and a page only shows. A page that you draw compares no diff and reads no change
fragment. So after a later push it can ask you to label again although the driver still counts the
approval. It can also show an approval as counted although the driver refuses or holds it because
the change fragment changed or could not be read. The driver's pages and its output say so.

For a pull request that you added to the queue, only its line in the queue shows this. In a repo
without an `approvers:` list, that line can say `unapproved` although the driver counts the label.
[Who approves a merge](../merge-protection.md#who-approves-a-merge) has the rules.

### History

`fr triage history render` draws `history.html`, which answers "How did we get here?". The bar
at the top of every page links the pages. On History, a second bar below it stays in view and
links to its three sections.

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
issue, and set its `classified_at:` to the date each time you classify; `render` builds
`origins.html`. Rendering only redraws the page: it neither collects nor classifies, so the
page dates its sources apart: `defect facts` (when collect ran), `classification`
(`classified_at`, or `never`), `forge facts` (when the scope's `facts.json` was collected:
`never` with no file, `unreadable` or `for another scope` with no date) and `rendered`. Its
Coverage section (first, unless `origins/manifest.yaml` gives an order; a manifest that does
not name it gets it after its entries) gives three figures: issues classified (count and share),
unclassified, and not collected yet. The last two are also in the masthead. Not collected
yet are the issues in `facts.json` filed on or after `--since` that the defect facts do not
hold. They count in no category, share or chart. `facts.json` holds open and judged issues
only, so there can be more. When it is missing, unreadable, for another scope, collected
before the defect facts, or did not read every repo or the whole window, the figure is a dash
with the reason, never 0. Where reading it again can help, the page gives the
`fr triage collect` command. Coverage lists the
unclassified issues and the ones not collected yet, ten each and the rest behind "Show all",
and gives the collect, check and render commands for the page's scope. `check` prints the
classification date and the issues not collected yet too.

Collect refuses a window wider than one page, and names a `--since` that the page does cover. It also keeps the pull requests merged since
that date, so the page can show each one's title and merge date. Collect keeps a title only
when the author is trusted. For any other author the page shows "title withheld". The "Every issue" section
has one fold for each category below, each with its count, under the filter bar (by state
and category); while a filter or the search is in use a count reads `total (matching)`. In the
list of pull requests that left work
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
  each page's `manifest.yaml` (Roadmap and Batches take none), never in an edited page. Give
  a fragment the day you wrote it, `{fragment: <file>, authored: YYYY-MM-DD}`, and the page
  shows it; fr never guesses it.
  On Architecture a fragment without one says `Authorship date not recorded`.
- Architecture keeps one record of its own: `definitions/`, one file for each change of
  `subsystems.yaml`, so a redefinition is never shown as growth. A render never changes or
  removes an entry.
- Upgrade every host of a shared scope together. A push by an older fr leaves `definitions/`
  out of the state branch, and the next fetch then removes it here. An older fr also refuses
  `origins.yaml` with `schema: 3` and a manifest with `authored:`.
- Keep state and pages local for any repo that is not yours. A privacy guard refuses to
  batch a private repo's issue into a scope whose state repo is public, and refuses to push
  or export a file that names such a repo.

## Where do you go next?

- [fr-goal](01-fr-goal.md) is the run a batch becomes (fr-debugging for a batch created
  with the debug skill).
- [fr-audit](fr-audit.md) draws the architecture page and the cost of a run.
- [fr-acceptance](fr-acceptance.md) covers the post-merge walks that keep an issue open.
