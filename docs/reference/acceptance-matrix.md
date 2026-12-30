---
title: "The acceptance matrix"
tldr: |
  One row per thing an operator should be able to do, each with the tests that prove it and an honest status. The commands that keep it true and the statuses that mean debt.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/acceptance/**
  - packages/fr/src/fr/commands/acceptance_cmd.py
---

# The acceptance matrix

Unit tests that pass do not tell you if the product does what you promised. The
acceptance matrix tells you. It has one row for each business-level promise ("an operator
can X"), the tests at each level that prove it, and a status. The status tells you how much
you can trust the row. The skill that drives it is [fr-acceptance](../explainers/fr-acceptance.md).

## Where the rows live

Each row belongs to the feature that created it. The row lives in that feature's
**fragment**. Under the quiet and stealth placements the fragment is the `acceptance.yaml`
in the feature's own directory on the placement branch. That is the `fr` branch under quiet
and the tracking repo's branch under stealth. The default branch holds no fragment. Under
`repo` it is `docs/acceptance/features/<spec-slug>.yaml` on the product branch. A fragment
names its feature (`feature:`), the repo (`repo: <org>/<repo>`) and its rows. The rows that
cite no single spec, such as those born from a debug journal, are the legacy rows. Under
quiet and stealth they are in `repo/legacy-acceptance.yaml` on the placement branch. Under
`repo` they are in `legacy.yaml` beside the fragments.

The matrix you read is never stored. fr **folds** every fragment. Under quiet and stealth
it folds them in the order that the features merged (below). Under `repo` it uses the order
in which the default branch's history added them. Every reader (`check`, `status`, `fr debt`, plan
self-review, the PR body, close-out) reads that fold. Two features that edit their own
fragments no longer touch the same file.

When a merged row takes its verification strategy from a run, the run's recorded
workflow version matters. Installing new workflow defaults does not reassign the
row to a different gate.

Under quiet and stealth, a feature counts as
merged when its code branch merged. The proof is a head of its own on the default branch, past
the `base` that its `feature.yaml` records. For a squash or rebase merge, the proof is the forge's merged pull
request.

The amendments of a merged feature apply in the order of the default branch's first-parent
commit that merged it. They are read as they were pushed at that merge. A feature that is
not merged yet adds its own amendments only to its own branch's view. `fr acceptance
check` does not accept an in-place edit of its merged row.

For a quiet queue push, the branch view includes every contributing pull request's
pending fragments, in queue order. The branch and fork owner together identify a feature.
A known head without artifacts adds nothing. Missing or inconsistent queue identity fails
the check rather than silently checking merged rows alone. An explicitly release-only
slot directly on the default branch has no pending features.

A moved spec can have merged rows before a branch adopts it. Those rows and
amendments keep their original merge order. Only new rows and amendments enter
when the adopting branch merges. The same rule applies if it takes over from a
branch that never merged.

The check rejects changes to the original rows, fragment identity or amendment
history. A hidden adoption or a conflicting merge date leaves the affected rows
visible as contested debt. If the original snapshot is suspect, fr names the
feature and stops. This prevents a suspect amendment from retiring a row.

The offline check trusts a matching late head and merge record written for the
branch holding the feature at that time. It cannot distinguish an authentic pair
from one copied together from another branch. This is the existing placement
trust boundary (#2006, #1971), not independent proof from the forge.

Under quiet and stealth, after a feature merges, its files are frozen. A later status
change for that feature
goes to `after-merge/acceptance.yaml` in its directory.
`fr acceptance set-status --feature <slug>` writes it there and pushes it, from any branch.
For a feature that is not merged, the command refuses and names the feature's branch. That
file holds amendments only. Every view applies them after the feature's frozen
amendments, in the order that they were recorded. A post-merge gate holds some rows. The
spec of the row gives the gate in `## Verification`, and fr reads the spec as it was at the
merge. If the spec gives no post-merge gate, the gate of the row's strategy applies. On such
a row, some amendments remove the debt status or retire the
row. Such an amendment counts only when the merged pull request that owns the row has a
passed label for each gate instance on it. The label is `gate:<gate>-passed`, or
`gate:<gate>@<env>-passed` for each environment. The label must count ([what a pass label
needs](../explainers/fr-exit-gates.md#what-a-pass-label-needs)). An amendment from after the merge cannot
change the strategy of such a row. If fr cannot find the gate, the amendment does not count. Until then,
the row does not change and the fold tells you why. Only the check of that gate (a gate
command or the wave driver) counts a walk that has no other problem than the missing label. The pull request of a
row is the one of the branch in the `feature.yaml` of its feature. If that file names no branch,
or if a different feature delivered the spec, the amendment does not
count. If no merged feature holds a spec that the row cites, the amendment does not count. A
different spec of the row can give the gate. The pull request that owns the row must then
also have the label. A later feature can open a row again after its gate passed. If the spec
of that feature does not gate the row, no second gate does a check of it. The label from
before then counts for the new walk. The fold does not read an
`after-merge/acceptance.yaml` that has rows, that does not parse, or that names a different repo. It also does not read one that names a
feature when the merged feature has no fragment and no spec of that name.

An amendment that does not count yet still increases the revision of the row. Thus a second
walk before the label has the correct base. If the amendment links an issue, all views show
the link immediately.

`fr acceptance set-status --issue` without `--status` keeps a walk that has no label yet.
The walk can wait for the label of a different pull request. Then fr refuses the link and
shows the `--feature` to use. `--status` with a debt status removes that walk.

A branch can be behind the default ref. Then `fr acceptance check` resolves only the refs
that the branch's own fragments give. Other refs come from newer history on the default
ref, so they can name paths that the branch does not have. `check` skips these refs and
shows one warning with the count. To check them, merge the default ref.

`fr acceptance status` lists the merged features in that order, and the unmerged ones with
the reason why. A row that another merged feature created changes only by an amendment in
your feature's fragment (`fr acceptance amend`, or `set-status`, which writes one).

A row that is still pending on your branch has no history yet. Thus you can correct a
mistyped origin in place with `fr acceptance amend --id <row> --op reword --origin
spec:<slug>#R<n> --why "<reason>"`. This command rewrites the row. If the corrected origin
names another spec, the command also moves the row to the fragment of that spec. The
command changes only the origin: the row keeps its own statement, also when a pending
reword amendment of the row exists. The
origins of a merged row are history: for such a row, `--origin` stops with an error.

Rows cite fr's own artifacts **logically**: `spec:<slug>#R<n>` for a spec requirement,
`plan:<slug>` for a plan. Under quiet and stealth a spec's slug is its feature's id (for
example `2026-12-my-feature`) and a plan's is `<feature id>--<plan>`. Under `repo` the slug
is the spec's file name without `-design.md`. So the slug does not change when a spec
moves (`fr archive` moves it under `repo`), and a move never
rewrites a row. `epic:<slug>#D<n>` and `epic:<slug>#S<n>` name an epic's decision or
sub-feature. Unlike a spec anchor, an epic anchor is checked, and an id the epic does not
hold does not resolve. An origin can use the whole file stem, `spec:<slug>-design#R<n>`. It names
the same spec, and fr stores it as `spec:<slug>#R<n>` in that spec's fragment. Code keeps
its path form, `<repo>:<path>#<test>`.

fr refuses a run's step record when the origin of a new row is wrong. The origin is wrong when it
names no spec, plan or epic, or a requirement that its spec does not list. Then fr writes nothing
and the step stays open, so you correct the origin and resolve again. A code path is not judged
there.

Some origins give a warning only: one that fr cannot read, or one whose spec has no
`## Requirements` list. While your checkout lacks fetched commits, every wrong origin is a warning,
because the missing commits may hold what it names. There is one exception: fr always refuses a
requirement that the run's own spec does not list. `fr acceptance check` does not check the
requirement number, because a merged row keeps its origin when its spec changes.

A repo can turn the matrix off with `artifacts.acceptance: off` in `.fr/settings.yaml`. That
file is in its configuration space: on `fr-config` under quiet, and `fr settings show` names it.
fr then writes no rows, reports or matrix CI. `fr acceptance add` and
`set-status` stop and name the setting. `check`, `status`, `fr debt` and the session-start
nag say "disabled by repo setting" and report no debt.

### Older layouts (the `repo` placement)

The single matrix file and the `-design` fragment names below are the `repo` placement's
product files from earlier fr versions. A quiet or stealth repo never has them.

`fr migrate artifacts --yes` migrates a repo that still has the single
`docs/acceptance/matrix.yaml` of earlier fr versions. It splits the rows by origin spec,
and it makes the path references to specs and plans logical. Then it deletes the matrix and
its committed reports.

A branch that still edited `matrix.yaml` when its base split it keeps the file through
`git merge`. The next fr command splits it again, and carries over only what the fragments
do not have. A row that the fragments do not know goes to its spec's fragment. A row that
they hold identically is dropped. A row that they hold *differently* stops the migration.
The migration names the row and leaves every file as it was.

To continue, put that row back as the fragments hold it, or delete it from `matrix.yaml`.
Then run `fr migrate artifacts --yes`, and then apply your change again with
`fr acceptance set-status`.

Earlier fr versions named a fragment `<slug>-design.yaml`, with `feature: <slug>-design`.
`fr migrate artifacts --yes` renames such a fragment to `<slug>.yaml` and sets its
`feature:` key to `<slug>`. If `<slug>.yaml` exists, the migration merges the two files.
The rows and amendments of `<slug>.yaml` come first. An entry that the two files hold
identically stays once.

A row that the two files hold *differently* stops the migration.
The migration names the row and leaves both files as they were. The migration also stops
if the matrix after it is not the matrix before it. To continue, make the two files hold
that row the same way, or remove it from one of them. Then run `fr migrate artifacts --yes`.

Until the branch that ran the repair merges, the default branch still holds
`<slug>-design.yaml`. While your branch holds `<slug>.yaml` and not the `-design` file,
`fr acceptance check` and `deliver` read the default branch's file as `<slug>.yaml`. So
the rename is not an in-place edit of a merged row.

## Statuses

| Status | Meaning |
|---|---|
| `ci`, `scheduled` | Automated, so it cannot quietly drift. |
| `walked` | Proven live; dated by its latest passing walk. |
| `manual` | A process that will never be automated. Listed, not debt. |
| `local` | A test that anyone can run, in a repo with no CI. Listed, not debt, while its stamp is current. |
| `unwired` | A test exists but CI does not run it. Debt. |
| `walk-owed` | A live or post-merge walk is still owed. Debt. |
| `not-implemented` | Nothing exists yet. Debt. |
| `failing` | Known red. Fails CI on purpose until fixed or reclassified with a reason. |

A post-merge gate counts a row as walked only when its status is `walked` and its latest walk passed.
The latest walk is the walk with the latest `at`. If a later walk failed, the row is not
walked, and the gate stays held.

A Test Plan step can name the rows it proves: `(rows: <id>, …)`. When you record the step
with `fr closeout outcome --ran`, fr also adds a passing walk to each row that the step
names, in the same commit. When that walk frees an issue, the command prints the close
commands, the same as `set-status --walk`. Both withhold the commands for a GitHub
parent with open children or when the child list cannot be verified.

A pre-merge op can name rows the same way: `rows: [<id>, …]` in `ops.yaml`, or in a debug
run's `followup`. Closing the op (`fr ops apply`, `attest` or `prove`) adds a passing walk to
each row it names, once every op that names the row is closed and one of them is DONE. The walk
is in the same commit as the evidence of the op that closed last. The `ops-pre` gate judges those
rows by the ops and their walks each time, never by the row's status (see the
[fr ops guide](../ops.md), "Rows a person walks before the merge").

### The `local` status

Use `local` only in a repo with no CI (`fr services` shows `ci none`).

- A row that moves to `local` must have a level ref. Each level ref must name a test
  that is in this repo. If not, all writers stop the move.
- All writers stop a move to `local` when the repo has CI. Use `ci` or `unwired`. All
  writers also stop the move when fr cannot read the CI declaration.
- A write that keeps a row `local` (a link-only `--issue` or a note) does not do these
  checks again. The row keeps its stamp.
- `deliver` stamps each `local` row that the run's feature added or set. The stamp is
  `local: {at, tree, log, files}`. `files` has the HEAD blob of each file that the level
  refs name. `deliver` stamps only from a fresh suite log with no uncommitted code path,
  or from `tests: reuse`. Other test evidence stops `deliver` (exit 2).
- A fresh suite log must be newer than each code change. If a code file changed after
  the suite wrote its log, `deliver` stops (exit 2), also when that change is committed.
- `deliver` does not change a row or an amendment that is on the default ref. For a
  merged row, it writes the stamp in a new `set-status` amendment in the feature's
  fragment.
- A `local` row is debt when it has no stamp (`local, unstamped`). It is debt when a
  stamped file changed or is not at HEAD, or when its level refs changed
  (`local, stale: <path>`). It is debt when git cannot read HEAD
  (`local, stale: HEAD unreadable`). It is debt when the repo has CI
  (`local, promote to ci`). It is debt when fr cannot read the CI declaration
  (`local, ci unknown`). `fr acceptance check` shows each of these rows.
- To make a stale row current again, set it to `local` again and deliver.
- With no CI, the `deliver` leftover refusal gives the `set-status --status local`
  command first.

## How rows are born and move

Rows are proposed at brainstorm time, linked to plan phases through each phase's
`acceptance:` list, and moved up the ladder as phases complete.
`fr plan edit --complete-phase` warns about a phase that completes but does not move its
rows. A row added mid-flight is allowed and visible: `fr acceptance check --added-since <ref>`
lists it, and the PR body defends it.

## Commands

A pre-commit hook can invoke `fr acceptance check` directly. The hook's Git
environment does not redirect the placement reads to the committing worktree.

```bash
fr acceptance init                   # repo: scaffold docs/acceptance/features/, the backfill rule and (with CI present) the workflow; quiet and stealth: nothing to scaffold
fr acceptance backfill               # print an inventory and the protocol for an existing repo
fr acceptance add --id ... --capability ... --acceptance ... --origin spec:<slug>#R1 --status ...   # a row, in its spec's fragment
fr acceptance set-status --id ... --status ... --notes "why"                 # move a row, with a reason
fr acceptance check                  # refs, staleness, statuses; exit 2 on any failing row
fr acceptance status                 # the open debt, briefly (a session-start hook shows it)
fr acceptance report [--open]        # render the derived report locally and print its path (never committed; --format md)
fr acceptance pages-check            # exit 0 only if a Pages site would be no wider than the repo (fails closed)
fr acceptance comment --pr N --yes   # keep one PR comment with the Markdown report (forge.report_comment: on)
```

Never edit a fragment by hand. `add` and `set-status` validate the row and commit only the
fragment that they changed. A row whose origins name no single spec needs `--feature <slug>`
(`legacy` for none). Test references are anchored on the name of a test, for example
`repo:tests/unit/test_x.py#test_y`, never on a line number. A line number slides onto
whatever test lands there next.

For both HTML and Markdown, `--link-mode github --ref <ref>` pins product files to
`<ref>` and sibling repositories to `main`. Under quiet, links to moved artifacts use
the paths on the fetched `fr` branch, not an unpublished rename or a local conversion.
Logical names, former paths and archived references work both with a local `fr`
worktree and in detached CI. A Python test name links to its line in the linked file.

Reports are never committed. Under quiet the report goes to the `fr` worktree, below the
feature's directory from a workspace. Under stealth it goes to the tracking clone, below
the feature's directory there. `fr acceptance report` prints the path either way. Under
`repo` it goes to `docs/acceptance/report.html`, which git ignores. Under the `repo`
placement, the CI that `fr acceptance init` scaffolds
shows the report as a job summary (GitHub,
Gitea) or an exposed artifact (GitLab). It publishes the HTML on Pages only when
`fr acceptance pages-check` proves that the site is no wider than the repo. The Pages job
checks again before every deploy. Under quiet and stealth `init` scaffolds no CI; a repo
that moved to quiet keeps the workflow it already had.

The per-PR gate that `init` scaffolds under `repo` is
`.github/workflows/acceptance-report.yml`. On a weekly schedule, it also
runs `fr debt issue`, which keeps one "Technical debt" issue up to date. Its Acceptance
section lists the rows still owed. Rows can also name a verification strategy and a walk
scenario. The [verification strategies guide](../verification-strategies.md) covers them.

A schema-2 record can write the first fragment without scaffolding. Under
`repo`, `fr acceptance init` refuses while a gate, review or delivery ticket
pins the product code. Run it before the gate for CI and rule files, or put
the rows in the gate record.

## Pins in the scaffolded CI

`fr acceptance init` scaffolds this pipeline under the `repo` placement only: under quiet
and stealth it writes none, and `--refresh-ci` is refused. It pins these items in the
pipeline:

- Each action is a full commit SHA with a `# vX.Y.Z` comment.
- The `fr` install line names the commit of the release tag of the `fr` that wrote it,
  not `main`.
- On GitLab, each job downloads one uv release and checks its recorded SHA-256. On GitHub
  and Gitea, the pinned `setup-uv` action installs uv.
- The debt job installs `tea` (Gitea) or `glab` (GitLab) at one version, with a recorded
  SHA-256.
- On GitHub and Gitea, no checkout keeps its token in `.git/config`
  (`persist-credentials: false`).

The GitLab job image `python:3.14` is a tag, and a tag can move. `init` reads the `fr`
commit with `git ls-remote`. If the read fails, `init` exits 2 and writes nothing.

To move the pins, run `fr acceptance init --refresh-ci`. If the read of the tag fails, it
also exits 2 and writes nothing. On GitLab, `--refresh-ci` prints the jobs to paste over the
old ones. It never rewrites `.gitlab-ci.yml`.

The scaffolded pipeline is the `consumer-pipeline` artifact kind. Its version comes from
its content:

- Version 1: an `fr` install line names a branch (for example `@main`), or a checkout does
  not fetch full history. A line with a commit but no `# v…` comment is version 1 too. The
  migration replaces that commit with that of the current `fr`.
- Version 2: every `fr` install line is pinned, every GitHub or Gitea checkout sets
  `fetch-depth: 0`, and every GitLab job that installs `fr` gets `GIT_DEPTH: "0"`.

A GitLab job is a top-level key that holds a mapping and is none of GitLab's own keywords.
Those are `default`, `variables`, `include`, `stages`, `workflow`, `image`, `services`,
`cache`, `before_script`, `after_script` and `spec`. The **shared install** is an install line
in the `before_script:` that every job shares: the top-level one or the one in `default:`. A
job installs `fr` in each of these cases:

- its own lines hold an install line, even a copy of the shared one.
- a YAML alias, a merge key or `!reference` brings one into its scripts, and it is not the
  shared one.
- the job is `acceptance-report`, and a script that it runs holds one, wherever the script comes
  from.

`acceptance-report` runs the nearest `before_script:`. That is its own, else that of the jobs it
names in `extends:`, else the shared one. An `inherit: default:` that is `false` or a list
without `before_script` keeps the shared one out.

`fr` cannot tell which other jobs use an install that every job shares, so it leaves their
depth alone. If another job there runs an `fr` command that reads the history, set
`GIT_DEPTH: "0"` in it, or in the top-level `variables:`.

A template that holds an install line is itself such a job. A job that only names it in
`extends:` is not, unless it is `acceptance-report`. It gets the depth of the template, or
keeps its own.

A GitLab job gets `GIT_DEPTH` from its own `variables:`, or from a YAML anchor or merge key.
Else it gets that of the nearest job of the file it names in `extends:`, the last one named
first. Without any of these it gets the top-level `variables:`. An `inherit: variables:` that is
`false` or a list without `GIT_DEPTH` keeps those out.

The reading leaves out a `spec:` header before the pipeline. It reads a file that is not YAML
line by line, only to tell its version.

`fr migrate artifacts --yes` (or the CLI-entry gate) moves a version 1 pipeline to
version 2. It changes only those lines. The depth goes into the job, never into `default:`.
`fr acceptance check` reports an error for each version 1 pipeline at `HEAD`, and names
`fr migrate artifacts --yes`.

An install line written by hand must be a `uv tool install` command with the `fr` URL in
double quotes. It can have flags before the URL (`uv tool install --python "3.12" "git+…"`), a
command after it (`&& fr --version`), or both. The migration replaces the URL and the trailing
comment with the pinned URL and `# <tag>`. It keeps the rest of the line.

The migration refuses, and writes nothing, for each of these install lines:

- the URL has single quotes or none.
- the command is another one, such as `uvx --from`.
- the command continues on the next line.
- a `#` after the URL is not a comment outside every quote.
- a quoted flag holds a `#` or an escaped quote.
- a quote does not close.

It also refuses a GitLab job that needs the depth when the job is written on one line. The same
holds for a job that gets its whole `variables:` through a merge key, because a `variables:` of
its own would replace that mapping. If the job merges a template that gets the depth, the job
has the depth from there.

Before it writes, the migration reads the new text beside the old one. Both must be YAML, and
the new one must be version 2 and change only the pin and the depth. Otherwise the migration
refuses and writes nothing. Examples are:

- an install line inside a folded (`>`), plain or quoted string of more than one line. The
  comment would become part of the command there. A literal block (`|`) is accepted, and
  so is a folded one in which nothing is folded after the install line.
- a quoted key such as `"GIT_DEPTH": "5"`, which would be written a second time.
- a GitLab job that merges two templates, one with the install line and one with
  `variables:`. The depth in the first would hide the variables of the second.
- a GitLab file in which a job lacks full history and the variables of the jobs cannot be
  read. One cause is a key that is a list.

To move an older pin to the current `fr`, run `fr acceptance repin`. `fr run start` does
the same move before it writes the run, as a separate commit. Neither command moves a pin
to an older release. On a line that it moves, only the commit of each `fr` URL and the tag
change.

If the read of the tag fails, `fr acceptance repin` exits 2 and `fr run start` stops
before it makes the workspace. Nothing is written. `FR_SKIP_MIGRATION=1` makes
`fr run start` skip the move. `fr acceptance check` warns when the pinned `fr` is older
than the current one. The warning never fails the check.

On GitHub, a push that changes a workflow file needs a credential with workflow
permission. If GitHub does not accept the push for this reason, `fr push` names the fix:
`gh auth refresh -s workflow`, or a token with workflows permission.

## Credentials of the weekly debt job

The debt job of the scaffolded pipeline (under `repo`) needs a token that can push a branch
and open a pull request. Its `fr debt archive-pr` step pushes the branch that archives
long-merged plans. Under quiet and stealth nothing is archived by pull request, so that
command prints `skipped:` and pushes nothing. Set the secret
or variable `FR_DEBT_TOKEN`. `fr debt archive-pr` uses it for its Git calls. It passes the
token in the process environment. The token is never in a command line or in `.git/config`.
Without it, the command uses the forge's own variable: `GH_TOKEN`, `GITLAB_TOKEN` or
`GITEA_TOKEN`.

The command sends the token only to a host that it trusts. It trusts the forge host
that fr found for the checkout. In CI, it also trusts the host of the CI server: GitLab's
`CI_SERVER_HOST`, or the host of `GITHUB_SERVER_URL` (GitHub and Gitea) or
`GITEA_SERVER_URL`. For a different host, such as a mirror, it pushes without the token and
prints one warning. It also clears an `extraheader` that checkout kept in
`.git/config`, so Git sends one `Authorization` header.

- GitHub: checkout keeps no credential. `FR_DEBT_TOKEN` reaches the archive step only.
  When `FR_DEBT_TOKEN` is unset, the archive step uses `GH_TOKEN`, which is the job's own
  token.
- Gitea: the job installs a pinned `tea` and logs in with `FR_DEBT_TOKEN`, or with the
  job's own token when that secret is unset. `tea` keeps the login in the job's temporary
  folder, and the last step logs out.
- GitLab: the job installs a pinned `glab`. It stops with one line when the masked CI/CD
  variable `FR_DEBT_TOKEN` (scope `api`) is not set. Before the first `fr` command, the job
  logs `glab` in to its own server with `FR_DEBT_TOKEN`, in a temporary config folder. The
  `fr` command sends `glab` only to a host that `glab` is logged in to. A `GITLAB_TOKEN`
  alone is not a login.
