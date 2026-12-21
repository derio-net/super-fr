---
title: "fr-acceptance: A Ledger of What the Product Really Does"
date: 2026-11-11
draft: false
tldr: |
  Passing tests say the code does what the tests expect. The acceptance matrix says
  what a person can do with the product, and how well you have proven each of those
  claims. It is a registry you read, a gate CI enforces, and a scale that makes
  overclaiming awkward.
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-acceptance/SKILL.md
  - packages/fr/src/fr/commands/acceptance_cmd.py
  - packages/fr/src/fr/acceptance/**
  - .claude/rules/acceptance-matrix.md
reviewed: 2026-12-21 the quiet report path is below the feature's directory from a workspace, else below the artifact root, and the command prints it (review p4-r3); 2026-12-21 the fragment, the old matrix file, init, the report file, the CI publishing and pin sections, the weekly archive PR and the settings key say which placement they mean, quiet first (docs-placement-accuracy); 2026-12-16 still true; the fold also names the features it left out unread (`Effective.dropped`), which the ops-gap check refuses on, and no reader this page names changed (gates-and-queue R29h); 2026-12-15 still true; the quiet ops-gap check folds the pinned feature root over every merged feature's rows, so an amendment of another feature's row no longer refuses stage 1 (fix ops-gap-quiet-cross-feature-rows); 2026-12-14 a feature's files are in one directory, features/<month>/<name>/ (fr-branch-layout); 2026-12-13 rows whose merge cannot be told are contested, never left out (fr-branch-layout); 2026-12-13 still true; one module now says where each of fr's files is, and no file moved (fr-branch-layout); 2026-12-13 still true; the fold reads git once for all the merged features instead of once for each, and gives the same rows (#2024); 2026-12-12 a waiting amendment takes its revision, a link keeps a waiting walk, and the driver reads the ledger (walks-after-merge); 2026-12-12 still true; the scaffold's GitHub action pins moved to a file that Dependabot updates, the rendered workflow is the same (quiet-tests-ci); 2026-12-12 which gate holds a ledger row comes from its spec as merged, the gate's own check counts a walk that waits only for its label, and a moved row is owned by the one run that wrote its spec (gate-after-move-to-quiet); 2026-12-11 still true; the fold's order is unchanged, fr placement move now dates a moved feature by the commit that introduced its newest amendment (move-verify-fold-order); quiet-cutover phase 2, the artifact root is docs/fr and a level ref below the old root docs/superpowers resolves below the new one, so rows keep their bytes; the root's spelling in prose follows in phase 3; still true; 2026-12-09 epics-off-repo, an `epic:` ref resolves in the shared epic root under quiet and stealth, and the fold still reads a closed-out feature's fragments; page still true; 2026-12-08 metadata-off-product-branch, a merged feature's later amendments go to its ledger root under quiet and stealth, and a gate can pass with its walks owed; 2026-12-03 epics, `epic:` joins `spec:` and `plan:` as a logical kind, rows still cite a spec; page still true (read again after merging main with consumer-ci-pin); 2026-12-02 consumer-ci-pin, a consumer pipeline pins the fr that last wrote the repo, `fr migrate artifacts` moves an `@main` or shallow one, `fr run start` and `fr acceptance repin` move an older pin forward, `fr push` names the workflow-permission refusal; 2026-11-29 still true; check skips refs only newer default-ref history holds when a branch is behind (batch ci-evidence-truth); 2026-11-29 batch gitea-ci, the Gitea matrix job keeps no report artifact and the summary carries it, CI names the default branch, still true; 2026-11-28 a spec's `## Requirements` is now the `| ID | Requirement |` table, and `fr migrate artifacts` rewrites an `R<n>.` list into it (spec kind 2, spec-requirements-table R8); 2026-11-28 still true; a row counts as walked for a gate only when its latest walk passed, and `fr closeout outcome` can record a walk too (ops-gate-truth R9, R10); the statuses here are unchanged; 2026-11-25 still true; the `local` status refusals now name `.fr/profiles.yaml` (S1 R9), and the skill's fixture plumbing names `FR_SHIPPED_DEFAULTS_DIR` (R16); 2026-11-25 still true after the scaffolded GitLab debt job started logging glab in before its fr commands (gh#1691); 2026-11-19 still true after the scaffolded Gitea matrix job stopped keeping its checkout token (batch consumer-followups, gh#1553); 2026-11-19 batch docs-wording changes help text and docstrings only (bracketed help renders, first lines shortened for STE, `fr ops gate` hint names the full scaffold command); still true; 2026-11-18 the scaffolded CI now pins its actions and fr by commit (consumer-delivery); 2026-11-17 still true after the origin-only reword and -design fragment fixes (gh#1439, gh#1461); 2026-11-15 still true after deliver started stamping merged local rows by amendment (gh#1462)
---

<!-- site:illustration acceptance-board -->

## What does the matrix record?

A green suite can sit on top of a product that does not do what anyone asked. The tests
can be about anything. The acceptance matrix is a different kind of list. Each **row** is
one business-level claim, written the way an operator would say it ("an operator can
resume a stopped workspace"). The row also names where the claim came from and the tests
that verify it at each level (unit, api, int, ui). Its **status** says how well you have
actually proven it.

The rows are kept per feature. Each spec that creates rows owns a **fragment**: under the
quiet placement, `acceptance.yaml` in the feature's directory on the `fr` branch
(`features/<YYYY-MM>/<name>/`); under `repo`, `docs/acceptance/features/<spec-slug>.yaml`.
The matrix you read is a **fold** of every
fragment, never a stored file. So two branches that add rows for different features never
conflict: each edits its own fragment. A row cites its spec logically, as
`spec:<slug>#R<n>`, so moving the spec (an archive under `repo`) moves nothing in the row.
(If a `repo`-placement repo still has the old single `docs/acceptance/matrix.yaml`,
`fr migrate artifacts --yes` splits it into fragments.)

You reach for the matrix in three situations:

- A repo has behaviour, and nobody has written down what it promises (backfill).
- Work is shipping, and its claims need to move up the scale (flip statuses).
- Only a real system you are not on can prove a claim (live verification).

After that, the CI gate keeps all of it honest.

## How honest is each status?

Pausing a run at a design or review does not satisfy a row. Its verification
requirements still apply, using the workflow version recorded for that run.

Statuses move explicitly, with a reason, never silently:

| Status | Meaning |
|---|---|
| `ci`, `scheduled` | automated: the safe end |
| `walked` | proven live, dated by its latest passing walk |
| `manual` | a process that will never be automatable |
| `local` | a test anyone can run, in a repo with no CI, stamped when it was delivered |
| `unwired` | a test exists, but not in CI (debt) |
| `walk-owed` | a live or post-merge run is owed (debt) |
| `not-implemented` | nothing exists yet (debt) |
| `failing` | known red; `fr acceptance check` exits 2 |

When you cannot decide between `ci` and `unwired`, choose `unwired`. The skill's own rule
is that you must not inflate coverage, because the operator audits the statuses at review.

`local` exists because a repo with no CI could not honestly hold a tested row: fr
refused `ci` and `unwired` counted it as debt forever. A `local` row must name a real test in
the repo, and fr refuses to move a row to `local` once the repo has CI. Adding a note or
an issue link to a row that is already `local` still works, and the row keeps its stamp. When the run delivers, fr stamps the row
with the suite log it ran and the version of each test file at that commit. If a test file
changes later, the row turns back into debt (`local, stale`) until a run sets it `local`
again and delivers.
A `local` row that no delivery stamped is debt too, and so is one in a repo that now has CI,
which should move it to `ci`.

## A worked example

A phase of your plan advances the row `webhook-rate-limit`. When the phase's tests land,
you move the row up:

```bash
fr acceptance set-status --id webhook-rate-limit --status ci \
    --notes "limiter tests run in the unit job" \
    --level unit=example-repo:tests/test_limiter.py#test_rejects_over_budget
```

One command moves the row, adds the test reference that justifies the move, and commits
only one fragment. fr rewrites a row in place when your own branch created it. When an
earlier feature already merged the row, fr amends it instead (next section). You must give
`--notes`, because a status that moved for no recorded reason is the silent change the
matrix forbids. fr refuses an unknown id rather than create it; `add` creates.

Then run the gate:

```bash
fr acceptance check
fr acceptance status
```

`check` verifies that references resolve, finds stale rows, and exits 2 on any `failing`
row. `status` is the terminal nag: counts by status plus the open debt, oldest first, and the
rows that a walk proved or that hold a fresh `local` stamp, with their dates. A
`--brief` form exists for session start.

You can run `fr acceptance check` in a linked worktree's pre-commit hook just as
in your shell. Under quiet it reads the matrix from `fr` and configuration from
`fr-config`, even when the commit uses a temporary index.

## How do you change a row another feature merged?

Once a feature merges, its rows are history. A later feature never edits them in place.
It appends an **amendment** to its own fragment, and the fold applies it. Every amendment
goes to the fragment of the feature that makes it, never to the row owner's. So two
branches that amend the same row touch two different files, and the order they merged in
decides the result.

```bash
fr acceptance amend --id webhook-rate-limit --op reword \
    --acceptance "Webhooks over budget are rejected with a 429" \
    --why "the response code is now part of the contract"
```

The five ops are `reword`, `set-status`, `add-level`, `drop-level` and `retire`.
`set-status` on a merged row writes the same amendments for you, so the worked example
above works either way.

The fragment is your branch's feature: `--feature <spec-slug>`, or
the spec of the run this branch carries. With neither, `set-status` refuses, as `amend`
does. A walk recorded after the merge belongs to the feature whose gate it closes. So the
commands fr prints for one (the walk close-out, `fr gate pass --keep`, deliver's issue
link) name that feature's `--feature` for you. An agent's step record says the same thing
with an `acceptance:` entry `{row, op, why, ...}`.

Each amendment records the **revision** of the row it was written against: how many
amendments the row had then. If another feature amends the row and merges first, your
amendment's base is stale. `fr acceptance check` and `deliver` fetch the default branch
and refuse it (exit 2), and name both revisions.

When the fetch fails but the checkout already holds the default branch, the check reads
that local ref and prints which one,
`default ref: the local ref origin/main at <sha> (fetch failed)`. That happens in a CI job
that checked out full history without credentials, or on a laptop offline. With no local
copy, CI refuses. Look at what the other feature changed, then run
`fr acceptance amend --rebase`.

A stale amendment that merges anyway still applies, but it marks the row **contested**.
That is debt in `fr acceptance status` and `fr debt`, whatever its status, until the next
amendment at the row's current revision settles it.

Retired rows keep the same rule. A
stale amendment can name a row another feature has since retired, or be a stale `retire`
itself. That is the same debt: the row stays listed, shown as `retired, contested`, though
it has left the matrix, until an amendment at its current revision settles it. Amendments
that land in one commit (a merge commit, a squash) apply in order of their base. So a
branch's own sequence on one row applies as written.

Under quiet and stealth, fr also marks rows contested when it cannot tell which merge they
belong to. One cause is a feature's `feature.yaml` that is not valid. The same happens when
someone later changes what says that a feature merged, or takes a recorded amendment out
again. The rows stay visible, they count as debt, and a notice gives the reason.

### After the merge, under quiet and stealth

A spec moved here before work started can already have merged rows. When you
adopt it, amend those rows rather than editing them in place. Your additions
appear on your branch first and in every view once your branch merges. The
original amendments keep their place, before any intervening changes.

Under the quiet and stealth placements, fr keeps its files on a branch of their own, one
folder per feature. Once a feature merges, its folder is frozen: nothing may edit what merged, so
every view of the matrix reads the same rows. A status change that comes later, such as a
walk run after the merge, goes to `after-merge/acceptance.yaml` in that folder instead: the
one part of it that may still change. It holds amendments only.
`fr acceptance set-status --feature <slug>` writes it there and pushes it, from any
branch. For a feature that has not merged yet, it refuses and names that feature's own
branch, because the change belongs in its folder.

Every view folds that file after the feature's frozen amendments, ordered by when
each one was recorded. One more rule protects the gate. When a gate after the merge (a
tester or a DevOps gate) holds a row, an amendment that takes it out of debt
(to `walked`, `manual` or `ci`, say) or retires it counts only once the merged pull request
that owns the row has passed every instance of that gate it holds: `gate:<gate>-passed`, or
`gate:<gate>@<env>-passed` for each environment. An amendment made after the merge may not change such a
row's strategy at all. Until then, the row stays as it was, and the fold prints why. The
amendment still counts in the row's revision, so a second walk recorded before the label
has the right base and leaves no contested row.

Which gate holds a row? The one its spec declares in `## Verification`, read as it was at the
merge, so a later edit cannot move the gate. If the spec names none, the gate of the row's
strategy holds it. If a row cites two specs and only the second names a gate, that
gate still holds the row, and the label belongs on the row's own pull request. The second
spec's gate may have passed before the row existed, so its label proves nothing about the
row. If fr cannot tell which gate holds a row, the change does not count.

The gate needs the walk, and
the walk needs the gate's label, so one reader is different: when fr checks whether that gate
can pass, it reads the row as it will stand once the label is there. The triage driver makes the same check. A walk that was taken
back still counts for nothing. No other view reads the row this way.

You can link an issue to a row while its walk waits. `fr acceptance set-status --issue`
without `--status` says nothing about the status, so the walk stands, and every view shows
the link at once. fr refuses the link for a feature whose own label does not
decide that walk, and tells you the `--feature` to use. To take a walk back, give a `--status`.

The pull request that owns a row is that of its feature's branch. `feature.yaml` names the
branch. Some features name none, for example a spec that nobody started when `fr placement
move` carried it over. A spec can also have been delivered through another feature. In both
cases fr cannot tell whose label counts, so a walk of that row does not count and the fold
says so.

These rules catch mistakes. They do not stop a person who means to cheat: the `fr` branch has
no review, so anyone who can push to the repo can rewrite it, or add the passed label by hand.

A gate can pass with its walks still owed: `fr gate pass --walks owed --tracker
<owner/repo#n>`. The close-out then records none of that gate's Test Plan steps as run.
It does not wait for them either: it leaves them open and says so. It links the tracker
issue to each of the gate's rows, which stay `walk-owed`, so the debt stays visible. Under
quiet, fr records the pass in the feature's `after-merge/` folder, and the link is an amendment
there. Under stealth, fr refuses `fr gate pass --yes`, so there is no owed pass to read.

## How do you backfill a repo that has no matrix?

For a new design, a schema-2 brainstorm writes its first rows directly.
Under `repo`, run the optional scaffold before the gate opens, not while it
holds your answers. Its CI files and rules change the code the ticket names.

1. `fr acceptance init`: under quiet and stealth there is nothing to scaffold, and it says
    so. The first `fr acceptance add` makes the feature's `acceptance.yaml`, and fr writes
    no CI workflow, rule file, gitignore line or badge on the product branches. Under
    `repo` it creates the fragments directory, `docs/acceptance/features/`, the
    rule and the gitignore entry, and adds a CI workflow and a README badge only beside
    existing CI, or with `--with-ci`. It is idempotent.
2. `fr acceptance backfill` prints an inventory and the protocol to follow. The inventory
    lists specs with a Test Plan no row cites yet, plans with no linked rows, and hints
    from the test tree. A row retired by amendment still cites its spec: the retirement is
    that Test Plan's recorded outcome.
3. Draft **one row per business acceptance, not per test**:

        fr acceptance add --id resume-stopped-workspace --capability isolation \
            --acceptance "An operator can resume a stopped workspace" \
            --origin spec:some-spec#R3 \
            --level unit=example-repo:tests/test_up.py#test_resume \
            --status unwired --notes "test exists, not yet in CI"

    `add` validates the shape and inserts the row after its capability's last row. Never
    hand-edit the YAML.

4. Run `fr acceptance check` until only honest warnings remain.
5. Open a review PR. The operator audits every status.

Python references name the test, `#test_y` or `#TestX::test_y`, never a line number. A
line number slides onto whatever test lands there next, and nothing notices.

## Where do rows come from?

A row that comes from a spec's `## Requirements` table cites the requirement
(`--origin spec:<slug>#R<n>`). So you can trace a claim to the sentence that demanded it.
`fr-brainstorming` creates these rows and shows them to you at the end of the design. See
[fr-brainstorming-and-plan](fr-brainstorming-and-plan.md).

During planning or building, add a row the moment a real business need appears: a missed
edge case, a failure mode a review found. Do not widen or narrow scope silently. The PR
body lists every addition under "rows added since brainstorm"
(`fr acceptance check --added-since <base-ref>`), with a one-line defense.

## What if only a live run can prove a claim?

Some claims need a real run to prove them: a real binary, a real model, a real forge.
Mark such a row `--verify live`, or any strategy `fr verification list` shows. The pull
request body lists a row whose strategy runs after the merge (`live`) under "Post-merge
verification owed". It lists one whose strategy runs before the merge under "Pre-merge
verification owed". `fr acceptance status` lists the row as open only while its status is debt or
the fold marks the row contested. See [verification strategies](../verification-strategies.md).

To record the proof, use a walk:

```bash
fr acceptance set-status --id <row> --walk <log-or-note> \
    --harness <h> --model <m> --strategy <s> --status walked --notes "<what was proven>"
```

A row is **walk-verified** once it has a passing walk on every harness it names (or on any
one, if it names none). Until then, a post-merge row holds its issues open, and the PR says
`Refs` instead of `Closes`. When a walk completes the proof, `set-status` prints the
commands to close an eligible issue. If a GitHub child is open or fr cannot check
the children, it withholds those commands. The walk itself never closes an issue.

You can pay a live debt without being on the target harness. The session that does the
work steers a second session in a neighbouring terminal. The rules that matter:

- Build a scratch fixture from real archived artifacts, never from hand-made ones.
- **Clean the target's environment first.** fr detects the harness from environment keys.
  A key leaked from the driver makes it record the driver and go green on the wrong thing.
- Give the target a closed list of commands. Judge from the files on disk, never from its
  own summary.
- Record which harness and version. Say whether you proved the command, or that the agent
  followed the skill's prose over a long run. Those are different claims.

<!-- site:illustration night-scan -->

## Where do the reports go?

fr derives reports from the fold and never commits them. `fr acceptance report --open`
renders one locally whenever you want to look, and prints the path it wrote. Under quiet
it writes it in the `fr` worktree, never in the product checkout: from a workspace, below
the feature's directory (`$FR_FEATURE_DIR/docs/acceptance/report.html`), and from a
checkout with no feature, below `$FR_ARTIFACT_ROOT`. Under `repo` it writes
`docs/acceptance/report.html`, which git ignores.
`--format md` writes Markdown. `fr acceptance check` fails if git
ever tracks a report file, because a committed copy is a second source that drifts.

With `--link-mode github`, a single row can point to two branches. Under quiet, the
origin opens the spec on `fr`, even if the row still names it by its old path. Evidence
moved with the spec opens there too. A link to a test in the product stays on `--ref`.

Under the `repo` placement, the CI workflow that `fr acceptance init` scaffolds
publishes the same render where people already look (under quiet and stealth init
scaffolds no workflow). Every pull request gets the
summary in its job (GitHub and Gitea Actions) or an exposed artifact (GitLab CI). The HTML
goes to Pages from the default branch, but only where the site can be no more visible than
the repo: the repo is public, or the forge reports the Pages site as access-controlled.
`fr acceptance pages-check` makes that call and fails closed. Gitea, a missing token or
any failed read means no Pages job, and the README badge points at the latest CI run
instead.

The scaffolded job asks again before every deploy. When the answer is no, it fails the job
with an error that says how to unpublish. The re-check stops new deploys, but it cannot
unpublish a site that is already live. So a repo that later turns private keeps its
published site until you delete it by hand.

On GitHub, delete the Pages site in the repo
settings, or call `DELETE /repos/{owner}/{repo}/pages` as an admin. On GitLab, remove Pages
in the project settings. The job exists only where init allowed Pages, so a refusal means
the visibility changed, and it should be loud.

On GitLab the job reads the forge with a masked CI variable, `FR_PAGES_TOKEN`
(`read_api` scope), that you create yourself. A self-managed host also needs `glab`
authenticated in the image. With `forge.report_comment: on` (and comments on), CI also
keeps one PR comment with the Markdown report. CI finds the comment by its marker and edits
it in place only when this identity wrote it.

CI runs the gate on every pull request and every branch push. Super-fr narrows pushes to
`main` and `fr-queue/**`. Under quiet, the queue check folds the unmerged features of
**all** the pull requests in the slot, in landing order. If a previous entry or a change
already on `main` made an amendment stale, the slot fails before landing.
A weekly run upserts one `<repo>: Technical debt`
issue (`fr debt issue`). That issue's Acceptance debt section is what
`fr acceptance digest` renders. Under `repo` the weekly run also refreshes a draft PR
that archives long-merged plans; under quiet and stealth nothing moves on archive, so
`fr debt archive-pr` says so and does nothing.

The scaffolded workflow (under `repo` only, as above) runs code with your repo's tokens,
so it pins what it runs. Every
action is a commit SHA with a version comment. The `fr` it installs is the commit of the
release tag of the `fr` that wrote the file, not `main`. On GitLab, each job also installs
one uv release and checks its SHA-256. The debt job pins its `tea` and `glab` the same
way. The pins leave one thing open: the GitLab job image `python:3.14` is a tag, and a tag
can move.

A moving branch could change what your CI runs between two runs. A commit cannot. To move
the pins, run `fr acceptance init --refresh-ci`. On GitLab, `--refresh-ci` prints the jobs to
paste over the old ones. It never rewrites `.gitlab-ci.yml`.

### Which fr does your pipeline run?

This section is about the pipeline `fr acceptance init` scaffolds under the `repo`
placement. Your pipeline runs the release of the `fr` that last wrote your repo. When that `fr` is a
release candidate, the pin is its release candidate tag. Why that one? Each `fr` writes its files in a
shape it can read, and an older `fr` refuses a file a newer one wrote. A pipeline that
installed `main` had the opposite problem: it ran rules that nobody had moved your repo to
yet.

Old pipelines that install `main`, or check out only the latest commit, move once. The
next `fr` command in a workspace (or `fr migrate artifacts --yes`) rewrites the install
line to the pinned one and adds full history, and changes nothing else in the file.
Until you commit that change, `fr acceptance check` fails and names the command.

After that, the pin moves forward with the `fr` you use. `fr run start` moves an older pin
to its own release and commits that as its own commit, before the run's first commit.
`fr acceptance repin` does the same on demand. Neither moves a pin back: a pin that is
equal to or newer than your `fr` stays as it is. When fr cannot read the release tag (no
network, or nobody has pushed the tag yet), it writes nothing: `fr run start` stops
before it makes a workspace, and `FR_SKIP_MIGRATION=1` starts the run without the move.
`fr acceptance check` warns when the pin is older than the `fr` you run, and never fails
because of it.

On GitHub, a push that changes a file under `.github/workflows/` needs a credential that
may change workflows. When git refuses the push for that reason, `fr push` says so and
names the fix: `gh auth refresh -s workflow`, or a token with workflows permission.

super-fr's own CI is not one of these pipelines. It installs `fr` from its own checkout,
so each pull request tests the code it changes.

The weekly debt job needs a token that can push and open a pull request. Name it
`FR_DEBT_TOKEN`. On Gitea and GitLab, the debt job installs its own pinned CLI. On GitLab,
only the debt job stops, with one line, when that masked variable is missing.

## What can the matrix not do?

- A row is a claim you wrote. The matrix makes it hard to overstate one, not impossible.
- It records business behaviour. A process directive ("delivered in one phase") is not a row.
- fr verifies sibling-repo references only where a checkout exists (`--sibling-root`).
- A repo can turn the matrix off with `artifacts.acceptance: off` in `.fr/settings.yaml`,
  in its configuration space (`fr-config` under quiet; `fr settings show`). Every
  acceptance surface then reports "disabled by repo setting",
  and `fr acceptance add`, `set-status` and `init` refuse. This is not the same as having no
  matrix yet, which is debt to backfill.

## Where do you go next?

- [fr-brainstorming-and-plan](fr-brainstorming-and-plan.md) creates the rows.
- [fr-devops-gate](fr-devops-gate.md) covers claims that hold a merge for an operator.
- [fr-progress](fr-progress.md) reports plan progress alongside acceptance debt.
