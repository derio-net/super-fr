---
title: "The fr command line"
tldr: |
  Every fr command and subcommand with its one-line purpose, generated from the CLI itself, plus the handful you will actually type.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/cli.py
  - packages/fr/src/fr/commands/*.py
  - scripts/sync-readme.py
reviewed: 2026-12-23 adds `fr hosts capacity` and `release` (#2187); 2026-12-23 `fr run ready` is in the command table (#2186); 2026-12-23 still true, no command or option changed; the wave driver waits for a release-only train it built (#2181), and lens and debt configuration is read on a fresh clone (#2010); 2026-12-22 still true, no option changed; the DevOps host reads whether a review covers a head (#2174); 2026-12-22 still true on the merged tree, the `fr init scaffold` refusal and the `fr ops gate` profile hint change no one-line entry (gh#2147); 2026-12-22 the long help changes for `fr validate plans` (gh#2071) and the quiet and stealth refusal in `fr init scaffold` (gh#2147) leave both one-line entries unchanged; 2026-12-22 fr skills now lists fr-wayfinding and its epic and journal verbs; 2026-12-21 still true, no help line changed, the inventory reader only answers retained slot claims (gh#2158); 2026-12-21 the report, init scaffold and validator-wrapper help lines say where each placement puts the file or refuses (review p5-r1..r3); 2026-12-21 the `fr archive` row and the help lines of archive, acceptance init, init scaffold and agents, journal add, run cost, usage backfill and debt archive-pr say which placement they describe; `settings init --stealth` names the `<branch>-config` destination (docs-placement-accuracy); 2026-12-21 the tree gains `fr lenses reset`, and the `lenses` group says it writes configuration (docs-placement-accuracy R11, R13); 2026-12-20 `fr docs check` also fails a page that gives the `repo` layout unqualified in a quiet or stealth repo (its help and the row above say so; docs-placement-accuracy); 2026-12-20 triage check adds parent and epic diagnostics without changing commands or flags (#2083); isolation verify-merge and down report superseded paths without changing commands or flags (#2123); 2026-12-20 fr ops trust, status, apply, attest and prove take --run; fr gate pass binds a schema-2 run's pass (spec 2026-12-batch-workflow-solo §D); triage check adds parent and epic diagnostics without changing commands or flags (#2083); isolation verify-merge and down report superseded paths without changing commands or flags (#2123); 2026-12-19 acceptance reads no longer trigger automatic migrations, with no command or flag changes (#2121); settings init defaults to quiet on a fresh origin; release status no longer judges queue holds; the move’s PR hint under git.pr ask (p4-r15)
---

# The fr command line

`fr` is the engine behind the skills: plans, isolation, the run cursor, the acceptance
matrix, triage and the rest. You rarely type it for a normal feature, because the skills
call it for you. But every step that they take is a plain command that you can run
yourself. Add `--help` to any command for its flags.

Inside a clone of this repo, run `uv run fr ...`. Then you get the CLI of the code that you
read, not the one that was installed globally.

In a linked worktree's Git hook, run `fr acceptance check` directly. You do not
need to unset Git's checkout or index variables for fr to read the quiet worktrees.

## The ones you will meet first

Under quiet or stealth, if `fr pickup --run` says the branch merged before
`deliver` resolved, use `fr archive --branch <branch>` to record the closure.
This is not verified delivery, even if the feature was already archived.

| Command | What it does |
|---|---|
| `fr isolation up --branch <b>` | Create the isolated workspace for a branch. See [fr-isolation](../explainers/fr-isolation.md). |
| `fr isolation exec -- <cmd>` | Run a build, test or lint command inside that workspace: in its container in devcontainer mode, in the workspace's checkout in the docker-less modes. |
| `fr status` | Read-only report on every plan: phases, steps, tracking issues. Never writes. |
| `fr apply <plan>` | Mirror a plan to tracking issues. Dry run unless you add `--yes`; `--to <runner>` also queues its phases. Under quiet, queue a plan on `origin/fr` by id or folder, or use `--all` for every live plan; it first proposes a dispatch pin on `fr-config` that a person reviews and merges. See [dispatch](../explainers/fr-dispatch.md). |
| `fr acceptance status` | The open acceptance debt in one screen. See [the acceptance matrix](acceptance-matrix.md). |
| `fr debt issue` | Preview the Technical debt issue. In a quiet checkout on the default branch, fr checks the merged acceptance fragments against `origin` without creating a feature. |
| `fr run status <run-id>` | Where a workflow run's cursor is. See [workflow shapes](workflow-shapes.md). |
| `fr docs check` | Fail when code a page covers changed and the page did not, or, in a quiet or stealth repo, when a page gives the `repo` layout without saying which placement it means. See [docs currency](../docs-currency.md). |
| `fr archive` | Under `repo`, move finished plans and their specs under `implemented/`. Under quiet and stealth nothing moves: `fr archive --branch <b>` records that a branch merged. |

Some commands write to the forge or rewrite many files at once (`fr apply`, `fr repair`,
`fr migrate`, `fr undispatch`, `fr repos sync`). They preview by default and say what they
would do. Add `--yes` to apply. Commands that make one named change (`fr plan create`,
`fr plan edit`, `fr acceptance add`, `fr acceptance set-status`, `fr isolation up`) act at
once. `fr skills` prints a short map of the skills and the commands each one drives.


## Move between placements

`fr placement move --to repo|quiet|stealth [--tracking <repo>@<branch>]` moves a whole
repository's fr files to another placement. It copies, checks (files, acceptance fold and
`fr validate artifacts` must agree), switches and removes. Each step is idempotent, and the
state lives under the git directory. So if the move stops, the same command run again
finishes it. The removal names each file that the default branch got after the copy, and
leaves it there.

The move does not start while any workspace has uncommitted work, and it never
force-pushes. Out of `repo`, it removes the files through a pushed branch and prints how to
open its PR: `fr pr create` under `git.pr: auto`. Under `ask` that branch has no run to
record an approval on. So a move to quiet prints its `--open-removal-pr` command; any other
move leaves the draft to you. `--run <id>`, in a stealth workspace, moves that one run. Only
that workspace can finish such a move.

A branch left under the old placement is stopped by fr's CLI-entry gate, `fr push`,
`deliver` and `fr validate artifacts`. The gate covers every command except the read-only
ones, `fr migrate` and `fr placement`. This continues until `fr placement migrate-branch`,
run in its workspace, moves its files (one commit on each side, both pushed). Nothing else
migrates it, CI included.

## Every command

`fr migrate` previews by default: `fr migrate artifacts` lists what it would change and
`--yes` applies it (`--adopt` also gives every in-flight plan with no run a cursor).
`fr validate artifacts` is the read-only counterpart CI runs; `--kind <kind>` narrows it to
one artifact kind.

After a placement change, a carried journal can still have an older stamp. Validation
names the owning feature's workspace, for example
`fr isolation exec --branch fix/example -- fr migrate artifacts --yes`. Run it from
the product repo with that workspace active. Merged features stay frozen.

Review the paths before committing. `fr migrate artifacts --yes` prints separate
`git -C` commands for uncommitted changes in the product and in the quiet `fr`
worktree or stealth tracking clone. Each commit is limited to the listed paths.
Files already on the configuration branch need no second commit there; a deletion
in the product checkout can still need one. Ignored edits and moves of untracked
files stay local. Review both paths if either has staged changes or the destination
is ignored or already has uncommitted changes. The commands omit that pair.
A stale shared epic needs the whole migration, without `--path`.

<!-- generated:cli-tree -->
- `fr apply`: Render + observe + diff + apply for a plan.
- `fr status`: Read-only plan report (allowlist-safe; never mutates).
- `fr archive`: Move finished plans (and specs) to implemented/ under repo; under quiet and stealth, --branch records a merged branch and moves nothing.
- `fr undispatch`: Close a plan's tracking Issues and null the fields.
- `fr pickup`: Output phase scope (markdown) for an agent.
- `fr repair`: Normalize stale plan/spec refs + strip dead plan-config keys (dry-run; --yes to write).
- `fr push`: Push this run's feature branch under the repo's git policy.
- `fr skills`: Show the CLI surface and a summary of each skill.
- `fr services`: Read-only: the resolved forge / ci / tracking services.
- `fr acceptance`: Acceptance matrix: business-level acceptance tests × verification levels.
  - `fr acceptance check`: The gate: refs resolve, staleness, exit 2 on failing rows.
  - `fr acceptance report`: Render the report from the folded matrix and print its path.
  - `fr acceptance comment`: Keep ONE comment on a PR carrying the Markdown report (forge.report_comment: on).
  - `fr acceptance pages-check`: Exit 0 when a Pages site for the report would be no wider than the repo, 1 when not.
  - `fr acceptance status`: Terminal nag: counts by status + the open acceptance debt rows.
  - `fr acceptance summary`: GitHub Actions-friendly Markdown summary: compact counts + collapsible debt.
  - `fr acceptance set-status`: Move an existing row's status, with a reason.
  - `fr acceptance amend`: Append an amendment of a row to this feature's fragment.
  - `fr acceptance add`: Insert a schema-validated row into the fragment of the feature that owns it.
  - `fr acceptance init`: Scaffold the fragments directory, CI workflow, backfill rule and gitignore under repo; under quiet and stealth there is nothing to scaffold (idempotent).
  - `fr acceptance repin`: Move the consumer pipeline's fr pin to this fr's release.
  - `fr acceptance backfill`: Emit the agent backfill protocol + deterministic inventory (markdown).
  - `fr acceptance digest`: Markdown for the upserted "Acceptance debt" issue (idempotence marker included; zero debt prints a closable body).
- `fr plan`: Create, edit, review and rework plans.
  - `fr plan create`: Scaffold a new v2 plan folder + append spec row.
  - `fr plan edit`: Mutate plan state — tick a step OR complete a phase.
  - `fr plan rework`: Scaffold a sibling rework plan + append spec row.
  - `fr plan rework-add`: Append an origin item to a rework plan's _meta.origin_items.
  - `fr plan rework-list`: List rework plans in the current repo.
  - `fr plan self-review`: Soft lints beyond schema validation.
  - `fr plan proportionality`: Compare the branch's diff with the plan: unreferenced new files, out-of-plan touches, size vs estimate.
- `fr spec`: Spec status: which specs are planned, in progress or shipped.
  - `fr spec status`: Compute and print spec status (markdown).
  - `fr spec show`: Print where a spec is: its absolute path and its forge link.
- `fr migrate`: Migrations: bring plans, layouts and artifacts up to this fr (preview by default).
  - `fr migrate v1-to-v2`: Convert every v1 .md plan in this repo to a v2 folder + rewrite spec tables.
  - `fr migrate dirs`: Migrate the legacy archived-plans/ layout to implemented/{plans,specs}/.
  - `fr migrate artifacts`: Bring every live artifact up to the version this fr writes.
- `fr isolation`: Isolated workspaces: git worktree + devcontainer.
  - `fr isolation up`: Create worktree + start the profile's devcontainer against it.
  - `fr isolation exec`: Run a command inside the isolation container (exit code passthrough).
  - `fr isolation restart`: Bounce a resource-wedged devcontainer, keeping the worktree intact.
  - `fr isolation rebuild`: Recreate the devcontainer against the existing worktree.
  - `fr isolation stop`: Stop a workspace's devcontainer to free its resources, keeping the rest.
  - `fr isolation status`: Show worktree, container, PR, and bound-session state for isolation workspaces.
  - `fr isolation down`: Stop the container, remove the worktree, drop the state.
  - `fr isolation attach`: Bind a session to a workspace (traceability; idempotent).
  - `fr isolation detach`: Unbind a session (idempotent; exit 0 when nothing was bound).
  - `fr isolation verify-merge`: Verify a merged branch's changes actually reached the base branch.
  - `fr isolation gc`: Reconcile isolation workspaces host-wide.
- `fr init`: Repo initialization: devcontainer profile scaffolding (driven by fr-init).
  - `fr init scaffold`: Write `.devcontainer/<profile>/`, its profile declaration entry and host secrets placeholders.
  - `fr init agents`: Render fr's two dispatched agents into .claude/agents/.
  - `fr init validator-wrapper`: Write scripts/validate-plans.sh (0755) and stage it; refused under stealth.
- `fr cloud`: Claude Code cloud sessions: check the environment, print its setup script.
  - `fr cloud doctor`: Print every cloud prerequisite and its state; exits 1 when any fails.
  - `fr cloud setup-script`: Print the cloud environment setup script (paste it into the environment's Setup script; new sessions run it).
- `fr repos`: Instrument locally-checked-out repos (driven by the operator's collection).
  - `fr repos sync`: Write .fr/plan-config.yaml into each checked-out repo (a pull request to the configuration branch under quiet and stealth).
- `fr journal`: Scope-keyed durable run-state (spec\|plan\|debug\|epic): add / render / check.
  - `fr journal add`: Append one entry to a journal.
  - `fr journal resolve`: Append a resolution record closing one finding.
  - `fr journal file`: File leftovers as issues before `deliver`.
  - `fr journal render`: Emit journal entries as Markdown (fail-open: missing/bad file → nothing).
  - `fr journal check`: Freshness gate.
  - `fr journal handoff`: Compose the curated executor handoff for one phase (fail-closed).
- `fr models`: Tier→model bindings for fr-goal subagent dispatch (harness-keyed).
  - `fr models set`: Persist a binding to ~/.config/fr/models.yaml, then materialize it into any on-disk OpenCode agent files it affects.
  - `fr models check`: Report every binding's live state, with a replacement for each dead one and any upgrade offer.
  - `fr models get`: Print the user model config (optionally one harness).
  - `fr models resolve`: Print the bound model, or nothing (exit 0) when unbound.
  - `fr models apply`: Re-run the materialiser for one harness over the current resolved config.
- `fr harness`: Declared harness-parity matrix: which surfaces are wired on which harness.
  - `fr harness parity`: Render the declared harness-parity matrix (`fr.harness.parity.yaml`).
- `fr hermes`: Install/uninstall super-fr into a Hermes Agent home.
  - `fr hermes install`: Merge super-fr's hooks, allowlist them, and apply the SOUL.md block.
  - `fr hermes uninstall`: Reverse install: strip super-fr's hooks, allowlist, SOUL block, hook tree.
- `fr workflow`: Workflow shape manifests: resolve (repo > shipped) and validate.
  - `fr workflow check`: Validate one shape by name, or every discoverable shape with --all.
- `fr verification`: Verification strategies: resolve (repo > shipped) and validate.
  - `fr verification list`: Every strategy that resolves, and where it came from.
  - `fr verification check`: Validate one strategy by name, or every discoverable one with --all.
  - `fr verification exit`: Print a run's (or spec's) exit: its kinds, its gates and the gated rows.
  - `fr verification set`: Insert or rewrite one `strategy:`, row bullet or `gate:` line of the spec's `## Verification`, journal why, commit and re-sync the PR labels.
  - `fr verification walk`: Install the candidate into a throwaway prefix, smoke it, run each row's scenario, and write the log `deliver` verifies.
  - `fr verification prerelease`: Cut an on-demand pre-release of BRANCH.
- `fr run`: Durable workflow-run cursor: start / status / advance / resolve / check.
  - `fr run start`: Start a run: resolve the shape, ensure isolation, write run state in it.
  - `fr run reshape`: Move a drifted cursor onto the shape's current step list.
  - `fr run adopt`: Give in-flight work a run cursor, inferred from artifacts that exist.
  - `fr run target`: Record the merge target before lens review, preserving the existing run.
  - `fr run status`: Print the cursor, every step's state, who is holding each dispatched unit, since when, and whether it has returned.
  - `fr run cost`: Print what a run cost, per step and per model, from its usage file.
  - `fr run advance`: Advance the cursor by one step.
  - `fr run resolve`: Record the outcome of an `agent` step, or answer a step's operator gate.
  - `fr run claim`: Put the orchestrator's reported identity onto the dispatch for a unit.
  - `fr run dispatch-model`: Print the model this branch's run bound for the agent about to be spawned (read-only).
  - `fr run check`: Freshness gate: non-zero when the cursor sits on a failed step.
  - `fr run gates`: Every `gate: operator` step this run's manifest declares, and who cleared it — the source `fr-goal`'s `deliver` step reads for the PR body's "Operator gates" section.
  - `fr run dod`: Print a run's Definition of Done, derived from its gates, plan and journals.
  - `fr run ready`: List the next ticket of every live run, whether it can start here or elsewhere, and why not.
- `fr validate`: Structural validation of generated artifacts.
  - `fr validate artifacts`: Structurally validate every live artifact against the version this fr writes.
  - `fr validate plans`: Run the plan-file validator bundled with this fr: `[--profile <yaml>] [FILE]...`.
- `fr triage`: Backlog triage: collect forge facts, check judgements, render a board.
  - `fr triage collect`: Read the forge and write facts.json for the scope.
  - `fr triage check`: Report unranked issues and PRs, settled, orphaned, unreachable, stale, unplaced, duplicate candidates, duplicates, awaiting live and more.
  - `fr triage clean-labels`: Remove `fr:in-progress` and `fr:claimed` from closed issues that still carry them.
  - `fr triage backlog`: Write the Backlog and Issues pages from facts.json and judgements.yaml.
  - `fr triage admit`: Admit an outside author's issue for batching: label it ready-fr and pin its content.
  - `fr triage batches`: Write the Batches page: one card per batch in its lifecycle column (`fr.triage.kanban.COLUMN_TITLES`), with live session status and a jump command.
  - `fr triage reconcile-closeout`: Preview or record the outcome of one legacy collected close-out holding a move.
  - `fr triage batch`: Batches: groups of judged issues delivered as one run.
    - `fr triage batch focus`: Switch the terminal to a batch's live session, through the runner that dispatched it.
    - `fr triage batch list`: Print one line per batch in judgements.yaml, or "no batches".
    - `fr triage batch create`: Add a proposed batch of judged issues.
    - `fr triage batch edit`: Change a proposed batch; past `proposed`, only --order (and, until it merges, --wave and --after) may change.
    - `fr triage batch cancel`: Withdraw a batch: unlabel and comment on each member, append a cancel event.
    - `fr triage batch suggest`: Print candidate groupings and the overlaps within one wave.
    - `fr triage batch replace`: Replace a managed batch harness/model in place, or reconcile without replay.
    - `fr triage batch dispatch`: Hand a batch to a runner as one fr-goal run, and mark its issues taken.
    - `fr triage batch adopt`: Put a running session under the wave driver as an existing batch; launches nothing.
    - `fr triage batch merge`: Merge pr-open batch PRs through the wave merge queue, in the foreground.
    - `fr triage batch drive`: Drive batches to completion: merge what is ready, close out what merged, dispatch what may start (wave order, then merge order, then id).
  - `fr triage architecture`: The architecture page: measured sections plus authored fragments.
    - `fr triage architecture render`: Write the Architecture page: the summary, subsystem cards and size table, with the authored fragments `architecture/manifest.yaml` places among them.
  - `fr triage scope`: This triage scope's identity and config.
    - `fr triage scope show`: Print the scope's name, id, state directory and scope config.
    - `fr triage scope retire`: Release every claim another scope holds in this scope's facts, in one pass: the operator's way to retire a scope that stopped.
  - `fr triage claim`: Claims: which scope may act on an issue (fr:claimed plus a marker comment).
    - `fr triage claim list`: This scope's held-elsewhere, expired and owed claims, from facts.
    - `fr triage claim sync`: Write every owed claim, due refresh and owed release.
    - `fr triage claim take`: Replace another scope's EXPIRED claim with this scope's, for *batch*; with --stale, a live one whose holder stopped refreshing.
    - `fr triage claim release`: Withdraw this scope's claim on *key* at any time, or another scope's once expired; with --stale, once its heartbeat is stale.
  - `fr triage lease`: The drive lease: which driver runs this scope (one per scope).
    - `fr triage lease show`: Who holds the scope's drive lease, since when and until when; or `free`.
    - `fr triage lease take`: Take the scope's drive lease for this machine's driver, from whoever holds it: the operator's take-over of a lease another driver left.
  - `fr triage drive`: The cloud driver's one pass per wake, and the record of its session results.
    - `fr triage drive pass`: One pass of the cloud driver.
    - `fr triage drive record`: Apply the agent's recorded results to the scope's state, then push the state ref.
    - `fr triage drive failures`: The wave driver's failure ledger, most frequent cause first.
    - `fr triage drive status`: Whether a driver holds the scope, read-only.
    - `fr triage drive log`: Show the last N lines of the scope's `drive.log`, newest last.
  - `fr triage history`: The history page: the board replay, the finished waves table and the archive.
    - `fr triage history render`: Write the History page: the board replay, the finished waves table and the archive links.
  - `fr triage issue`: Read an issue with what outside authors wrote withheld.
    - `fr triage issue show`: Print an issue, its labels, author and intake verdict; outside text is withheld.
  - `fr triage origins`: Defect origins: collect issues filed since a date, classify them, render the page.
    - `fr triage origins collect`: Read the issues created since a date and write origins-facts.json.
    - `fr triage origins check`: List issues with no classification, and classifications for issues not in the facts.
    - `fr triage origins render`: Write the Origins page from origins-facts.json, origins.yaml and (for links) judgements.yaml, with the fragments `origins/manifest.yaml` places among the sections.
  - `fr triage queue`: Put a PR in the wave merge queue, take it out, or list each PR's state.
    - `fr triage queue add`: Put an open PR of this repo into the wave merge queue as an operator entry.
    - `fr triage queue list`: Print each PR the merge queue knows, in queue order, with its one state.
    - `fr triage queue remove`: Take a PR `queue add` put in out again: the driver ejects it from a combination with reason `operator`, and a batch PR's preapproval ends.
    - `fr triage queue retry`: Let a halted merge queue try again.
    - `fr triage queue release`: Lift a blocked release, or ask the queue for a release with a number you name.
  - `fr triage state`: Copy a scope's durable state (judgements, origins, manifests, fragments, snapshots) to a repo directory and back, or push and fetch its state ref.
    - `fr triage state export`: Copy the scope's durable state to <dir>/<scope>/.
    - `fr triage state push`: Push the scope's state to its ref, refs/heads/fr-triage/<scope-id>.
    - `fr triage state fetch`: Restore the scope's state from its ref, refs/heads/fr-triage/<scope-id>.
    - `fr triage state import`: Copy <dir>/<scope>/ back into the state directory.
- `fr usage`: What harness sessions and runs cost, split by activity and step (read-only).
  - `fr usage collect`: Normalize sessions into the usage cache (`$HOME/.cache/fr/usage/`).
  - `fr usage report`: Render collected usage (reading live for any session not yet collected).
  - `fr usage backfill`: Write a usage file for every archived run that has none: `implemented/usage/<run>.yaml` under repo, the merged feature's `after-merge/usage/<run>.yaml` under quiet and stealth.
  - `fr usage compare`: Compare two sets of runs: phases, turns, main/subagent tokens, cost, review findings per phase and re-opened findings (read-only, deterministic).
- `fr debt`: What this repo owes: acceptance, plans and owed actions (read-only).
  - `fr debt issue`: Keep the one open `<repo>: Technical debt` issue current.
  - `fr debt archive-pr`: Open or refresh the one draft PR archiving long-merged plans under repo; under quiet and stealth nothing is archived by PR, so it skips.
- `fr settings`: Per-repo feature settings: init, show, paths, check, trust.
  - `fr settings init`: Set up quiet on a fresh origin, or write product settings with --repo.
  - `fr settings trust`: Inspect or manage the github.com owner's local grant for quiet configuration.
  - `fr settings show`: Print the effective settings and each key's source.
  - `fr settings paths`: Print the artifact path resolver's answers, for hooks and plugins.
  - `fr settings sync`: Bring the old settings copy in step after a reviewed change (retired in fr 9.2).
  - `fr settings check`: Validate the settings: schema, servable placement, coherence.
- `fr placement`: Move fr's artifacts between placements, and convert the placement branch.
  - `fr placement move`: Copy, verify, switch, then remove: every step idempotent and resumable.
  - `fr placement convert`: Convert the placement branch from the old layout to the clean one.
  - `fr placement migrate-branch`: Move this workspace branch's artifacts to the repo's current placement.
- `fr docs`: Docs currency: pages must keep up with the code they cover (read-only).
  - `fr docs check`: Fail when a covered path changed and its page was neither edited nor stamped (exit 1).
  - `fr docs status`: List every page with its covered globs and its latest review stamp.
- `fr lenses`: Review lenses: the angles a feature is reviewed from (read-only, but `reset` writes configuration).
  - `fr lenses list`: Print the effective lenses and where each comes from.
  - `fr lenses show`: Print one lens's instruction text.
  - `fr lenses check`: Fail (exit 1) when .fr/lenses.yaml has a problem.
  - `fr lenses status`: Print the feature's lens set.
  - `fr lenses reset`: Drop the repo's own definition of a shipped lens, so the shipped text applies.
- `fr hosts`: This host: who staffs a repo's stations, and its count of agent sessions.
  - `fr hosts capacity`: Ask the runners, free the slots of absent sessions, then show slots, load, memory, the container runtime, holders and waiters.
  - `fr hosts release`: Release a stuck slot after asking its runner again.
  - `fr hosts check`: Name every binding and fallback on this host that cannot staff its station (exit 1).
- `fr change`: Change fragments: the bump and release note of a feature.
  - `fr change add`: Add or replace this feature's change fragment where the placement keeps it.
- `fr epic`: Epics: a charted design with decisions and sub-features (create, check, status, render, publish, close, edit, save).
  - `fr epic create`: Write an empty epic file and its journal.
  - `fr epic render`: Print the epic's issue index without writing it.
  - `fr epic publish`: Preview issue creation, links and index updates; publish only with --yes.
  - `fr epic check`: Fail (exit 1) when an epic has a problem.
  - `fr epic status`: Print each sub-feature's issue, spec, plan and run.
  - `fr epic edit`: Copy an epic outside every checkout to edit it (quiet and stealth).
  - `fr epic save`: Check an edited copy and land it in one pushed commit (quiet and stealth).
  - `fr epic close`: Close a delivered epic: archive it under repo, record it closed under quiet and stealth.
- `fr gate`: Post-merge gates: record that a gate passed on its PR (the gate ledger).
  - `fr gate pass`: Comment why PR <n>'s gate <g> passed, then swap gate:<g> for gate:<g>-passed.
  - `fr gate backfill`: Bring pre-v6 owed work into the gate lanes.
- `fr ops`: Manual operations of a plan: check, apply, attest, prove.
  - `fr ops status`: Report each selected op's state, running its probes.
  - `fr ops apply`: Apply one op, or a whole phase, in `needs` order; stop at the first failure.
  - `fr ops attest`: Close an UNVERIFIABLE op as DONE (attested), at a terminal, in an ops profile.
  - `fr ops prove`: Record the proof of a `check: proof` op as DONE (proof), at a terminal, in an ops profile.
  - `fr ops trust`: Show every probe and command of the selected ops, then record your trust.
  - `fr ops seal`: Encrypt stdin into --target without ever leaving plaintext behind.
  - `fr ops secret`: Read a value live and pass it to COMMAND on stdin; never to stdout.
  - `fr ops clip`: Put a value on the clipboard.
  - `fr ops scratch`: Run COMMAND, then --cleanup on success, failure, Ctrl-C or SIGTERM.
  - `fr ops stub`: Propose an op stub per ops-post command step of a plan's spec, or with --run preview a planless fix's checklist.
  - `fr ops gate`: The DevOps stage, in 8 recorded stages.
- `fr tester`: The tester gate: walk a delivered run's post-merge tester steps, or a planless fix's pre-merge ones.
  - `fr tester gate`: Walk the next held tester gate instance of a delivered run, or with --phase pre-merge a planless fix's pre-merge steps.
- `fr release`: Release gating: what still waits on a post-merge gate since the last final.
  - `fr release status`: List every PR merged since the last final tag that still waits on a post-merge gate.
  - `fr release protection`: Judge a branch's rules: exit 0 when they enforce an approved-pull-request rule, 1 if not.
- `fr closeout`: Close-out: one outcome per spec Test Plan step, and a feature's close-out.
  - `fr closeout outcome`: Record one outcome for each Test Plan step in --step.
  - `fr closeout feature`: Close a merged feature out under quiet or stealth: one write to the placement branch.
- `fr pr`: Pull requests fr opens (always drafts).
  - `fr pr create`: Open this run's PR as a draft and record it on the run cursor.
  - `fr pr settle`: Wait until this branch's PR merges cleanly and its CI has finished.
  - `fr pr request-ci`: Request CI on this branch's PR: add the request label, re-run a cancelled run.
<!-- /generated:cli-tree -->

`scripts/sync-readme.py` generates the list above from the command tree. A test fails when
the list is stale, so it cannot drift from the code.
