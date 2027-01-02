# Agent instructions — super-fr

Internal working notes for agents maintaining **this repo** (super-fr itself,
not a repo that merely installs it). User-facing rules the plugin ships to
*consumer* repos live in `plugins/super-fr/rules/`; this file is for agents
changing super-fr's own source. Claude Code reads this via `CLAUDE.md`'s
`@AGENTS.md` import; OpenCode reads it directly plus `opencode.json`'s
`instructions` array (`.opencode/instructions/*.md` — generated, see below).

## Repo shape

uv workspace monorepo, version lockstepped across every manifest (see
"Release / version bumping"). `packages/`:

- `fr` — the CLI/engine: plan-as-folder model, GitHub tracking (render →
  observe → diff → apply, single mutation path in `apply.py`, dry-run by
  default), isolation lifecycle. Entrypoint `fr = "fr.cli:app"`. `fr.cli` names every root
  command and group in `_ENTRIES` and loads an entry's module only when the entry is read
  (`_FrGroup.commands` stays a complete mapping, so help, completion, `fr skills` and
  `scripts/sync-readme.py` see the whole tree); a new root entry is one line there, and
  the generated tree of `docs/reference/cli.md` pins every command path (`tests/cli_tree.py`, #2354).
  - **Caches of one command** — `fr.git_cache.scope` (every command: git answers, stamped by
    stat), `fr.artifacts.clean_index.one_reading` (read commands and the placement checks: one
    reading of the features per root, and `runner.one_migration`, each text dated and
    migrated once) and `fr.settings.load.read_once` (the conversion check alone, whose two
    commits nothing changes): none keeps a result past its command. `fr.settings.load._show`
    keeps a file read at a commit's object id for the process, since that file never changes.
  - **`fr journal`** (`fr/journal/`, `commands/journal_cmd.py`) — scope-keyed
    (`spec|plan|debug|epic`) durable run-state under
    `docs/fr/journals/{specs,plans,debug,epics}/` (one subdir per scope so
    the tree is glanceable; archived to `implemented/journals/<scope>/`).
    `add` (create-only on `--id` — re-adding an existing id fails loudly and
    directs the caller to `resolve`) / `resolve` (appends a
    RESOLUTION RECORD closing a finding — fixed | refuted | deferred, the last
    needing `--tracked-by <issue>`; append-only, so the original entry is
    never rewritten) / `render` (raw, feeds PR bodies) / `check` (fail-closed on
    findings whose **effective** state — the fold of every record naming them,
    last one wins — is still open). `fr plan create` seeds a plan journal;
    parsing never depends on one (back-compat), and a journal with no resolution
    records folds to exactly what it did before `resolve` existed. fr-goal &
    fr-debugging write it as they run. The matrix's counterpart verb is
    `fr acceptance set-status` (in-place, beside `add`): a registry of CURRENT
    state, deliberately not a log. The `journal` kind is at version 8: `owed` (2),
    `op` (3) and `lens` (4, spec `2026-11-12-review-lenses` §3.B) are entry kinds a
    lower stamp cannot hold, so the write that appends one stamps the journal. A
    `lens` entry (`lens=<id>`, `step=<step>` when a step record added it, title = the
    reason, id `lens-<id>-<n>` assigned by fr) adds a review lens to the feature; it
    is append-only and nothing resolves it. Version 5 (spec `2026-11-29-epics-architect`
    R5) adds the `epic` scope (an epic's decision log, `journals/epics/<slug>.md`) and
    two header tokens valid only on an epic-scope `decision`: `supersedes=<entry id>`
    (the decision it replaces) and `imported=<scope>:<slug>#<entry id>` (the entry it
    was copied from); `input` is valid on an epic-scope `discovery` too. An epic-scope
    entry, or one carrying either token, stamps the journal at the current version on write.
    Version 6 (spec `2026-12-09-gates-and-queue` R29b, R57) writes the gate `ops-post` where
    5 wrote `devops`, in a `gate=` token and the `exit-baseline` block; its hop
    (`fr.artifacts.gate_names`) rewrites them, and a write that raises a lower stamp rewrites
    them in the same write. Version 7 (spec `2026-12-batch-review-convergence` R16) adds the
    header token `same-as=<id>` on a finding that came back as a later one; a write carrying
    it stamps the journal, and `fr.journal.model.superseded` is the one reader of the link
    (stamp-only hop `fr.artifacts.journal_same_as`). Version 8 (spec
    `2026-12-batch-premerge-ops-coverage` R11, R15) adds the `op` entry's body lines `head`,
    `text`, `harness` and `model`: what a proof or an attestation of an op that names rows is
    bound to (`fr.ops.binding`); `fr.ops.evidence.unbound` is the one predicate that says whether
    it still counts (stamp-only hop `fr.artifacts.journal_op_binding`).
  - **`fr/epic`** (spec `2026-11-29-epics-architect`) — the `epic` artifact kind
    (`docs/fr/epics/<slug>.md` under `repo`, the shared epic root's `epics/` on the placement
    branch under quiet and stealth; stamp `fr_schema` in the front matter, born
    at 1; 2 adds the optional `## Relationships` table, stamp-only hop
    `fr.artifacts.epic_relationships`): `model.py` (`parse_epic`, `Epic`, the three tables
    and the optional fourth, `needs_cycle`, the shared reference expressions), its
    structure validator `fr.artifacts.structure.validate_epic` (R3), `check.py`
    (`check_epic`: the decisions and their journal entries, R6/R7, the cross-file
    rules, R9, and the relationships, one function per rule group; `check_spec_links`, the
    repo-wide spec keys, and `checkout_charts`, every chart, read once per command;
    `Problem`), `links.py` (relationships across charts, spec
    `2026-12-batch-epic-relationships`: `Charts` and its one constructor `charts_from`, the
    states, `held` for readiness, `problems` for check, `view`/`document`/`lines` for
    `fr epic links`), `ready.py` (`IssueStates`, the
    one port through which an issue's state enters, `OfflineIssues`, `delivered`,
    `undelivered`, `ready`: R10, R19 share them), `status.py` (R11, stores nothing),
    `close.py` (`close_plan`/`apply_close`: R19's offline half), `speclink.py` (the
    spec's `epic: <slug>#S<n>` key, R9), `intake.py` (which child an issue is, read from
    what landed, for `fr epic child` and `fr run start --issue`; `ForgeIssues` adapts the
    forge client to `IssueStates`) and `create.py`. `commands/epic_cmd.py` is the group
    (`create`, `check`, `child`, `links`, `status`, `render`, `publish`, `close`, `edit`, `save`;
    `render` and `links` only read, so the trigger refuses them over stale artifacts). Under quiet and stealth every epic is in the
    shared epic root on the placement branch, written through `fr.epic.root` (spec
    `2026-12-09-epics-off-repo`; `edit` and `save` are for these alone): in a private checkout
    of the published tip (`fr.scratch`, `paths.moved_space`), never in the shared worktree,
    which holds other sessions' unpublished work; `fr.placement.published_epics` gives a
    reader the published epics beside it (spec `2026-12-batch-epic-write-isolation`). Under `repo`,
    `close --yes` reads `default_branch_answer`, where
    "cannot tell" refuses. `epic` is a logical reference kind
    (`fr.acceptance.logical`, `epic:<slug>#D<n>|#S<n>`, the anchor checked, R8). Pure:
    `fr.epic` imports no `typer`, no `rich.console`, no `fr.commands`
    (`tests/unit/test_epic_layering.py`). Not in `READ_ONLY_COMMANDS`: the artifact
    trigger gates it. Author doc: `docs/epics.md`.
  - **`fr/capacity`** (spec `2026-12-batch-host-capacity`) — one ledger of agent sessions per
    host, `~/.cache/fr/host/capacity.json` (`FR_HOST_CACHE_DIR` moves it; `tests/conftest.py`
    sandboxes it for every test). `model.py` (frozen, `extra="forbid"`, `version: 1`),
    `admission.py` (pure: `decide` and `queue` share one walk, oldest waiter first),
    `host.py` (`slots:` through `fr.stations.resolve.load_host`, load, memory, `docker info`; an unread
    sample is a reason, never an exception), `sessions.py` (`RunnerAnswers`: present, absent,
    silent, elsewhere, server-gone; an `absent` counts only from the terminal server the slot
    was reserved from) and `ledger.py` (the `HostCapacity` port, `FileHostCapacity` under
    `fr.file_lock`, whose `open_lock_file` opens only the user's own private regular file in a
    directory the user owns, else `FileLockUnsafe`; runners are asked outside the lock, so an answer applies only to the same
    token and `launched_at` it was asked about). It imports no runner, no `fr.triage` and no
    console (`tests/unit/test_capacity_layering.py`); `commands/hosts_capacity_cmd.py` is a
    `fr_dispatch` soft point of its own. `fr hosts` is in `READ_ONLY_COMMANDS`. Beside it one
    count of CPUs for local tests and builds (spec `2026-12-batch-compute-admission`),
    `compute.json` under the same lock (`store.py`, shared by both ledgers): `compute.py` (pure:
    `decide_compute` and `compute_queue` share one walk), `parallel.py` (pure: the worker count
    of a command line, the line that fits a grant, `undeclared` (the line that tells a program
    fr does not know how to declare its workers, spec `2027-01-batch-custom-compute-budget`) and
    `cpus_filled` (whether a `fast_tier` puts `{cpus}` behind `fr hosts run --cpus`); the option
    grammars of `env`, `nice`, `uv run` and `fr hosts run` are in `fr.command_prefix`, which
    `fr.run.telemetry` reads too), `alive.py` (a hold ends only when no
    process has its lock file or its id), `compute_config.py` (`~/.config/fr/compute.yaml`) and
    `host_compute.py` (the `HostCompute` port; `ask_for`, `take` and `granted_env` are the one
    way a caller claims). `fr hosts run` becomes its command; `fr verification walk` and
    `tests/conftest.py` claim in process and call `end`. Just before the `exec`, `fr hosts run`
    starts a helper, `watch.py` (a fresh `python -P -m fr.capacity.watch`, no child of the
    command, holding nothing of fr's but stderr), that measures what the command uses and warns
    once when that stays above the grant (spec `2027-01-batch-custom-compute-budget`):
    `cpu_time.py` (one reading of every process: pid, parent, start, CPU time, ids), `use.py`
    (pure: `Tree` says who belongs, `Usage` when use is over) and `use_file.py`
    (`compute/<id>.use.json`, written only by the helper while it holds `<id>.use.lock`;
    `compute.json` does not change). `tests/conftest.py` ends every helper a test left behind;
    `tests/unit/test_compute_watch.py` and `tests/scenarios/host-overuse.sh` prove that one
    ends by itself. Operator doc: `docs/host-capacity.md`.
  - **`fr models`** (`fr/models.py`, `commands/models_cmd.py`) — `tier → model`
    bindings (`~/.config/fr/models.yaml`, repo override > user) for fr-goal
    subagent dispatch; `PhaseHeader.tier` is the harness-neutral hint.
  - **`fr.bindings`** (`fr/bindings/`, 2026-10-06 spec
    `model-binding-churn`) — whether a bound model is still SERVED, beside
    `fr/models.py` (which stays the config layer). `catalogue.py` parses
    `opencode models --verbose` for lineage and price (never its `status`)
    and keeps last-known snapshots; `probe.py` asks the provider live
    (`live`/`dead`/`unknown`; `dead` only on positive provider evidence) and
    caches verdicts for 6 h; `choose.py` is pure — R4's family → tier → hint
    rules and `is_autonomous`, the one bound fr may act on unasked; `health.py`'s
    `check_bindings` is the one report every caller reads; `wording.py` the one
    substitution line and journal decision body. The cache lives under
    `$HOME/.cache/fr/models/` (`FR_MODELS_CACHE_DIR` overrides). Only OpenCode is
    probed: `prober_for` (the one factory, and the name tests monkeypatch) gives
    `None` elsewhere, which reports `unprobed`. Callers: `fr models set/check`,
    `fr run start`'s notice, the gated brief's `dead_bindings`/`binding_offers`,
    and `run_cmd._guard_dispatch_binding`, which checks the exact tier both
    dispatch paths open and substitutes a dead USER binding autonomously
    (journal decision first, then the binding, restored on failure) or refuses.
  - **fr-goal subagent execution** (2026-07-22 spec): fr-goal dispatches each
    phase to the `plugins/super-fr/agents/fr-phase-executor` agent (serial,
    shared workspace); `scripts/ensure-phase-executor-allowlist.sh` (called by
    install.sh) allowlists it in the org agent-worktree hook, else fr-goal
    falls back to inline.
  - **`fr/workflow`** (2026-08-14 spec, `workflow-shapes-and-workitem-dispatch`)
    — the shape axis: `model.py` (`WorkflowManifest`/`Step` schema,
    `parse_manifest`), `resolve.py` (repo > shipped resolution — `fr run
    start`'s real call site), `check.py` (`fr workflow check`: duplicate
    ids, dangling `needs`, cycles, unknown capabilities), `artifacts.py`
    (`REPO_TRACKED_ARTIFACTS`/`IMPLIED_INPUTS_BY_UNIT`/`required_inputs` —
    the vocabulary reachability derives from), `reachability.py`
    (path-level "is this on `origin/HEAD`", no item type — `fr_dispatch`'s
    item-level gate calls into it, never the reverse), `shapes.py`
    (`FR_GOAL_PHASE_DISPATCH` — the default phase-granularity shape `fr
    apply`/the bridge still dispatch against; not yet resolved from a real
    manifest end to end, see the acceptance matrix). `fr.capabilities`
    (`CAPABILITIES`, the closed set `requires:` validates against) is a
    sibling of `fr/workflow`, not inside it; `fr_dispatch.capabilities` is
    a two-line re-export kept for import back-compat.
  - **Gate names** (`fr/gates.py`, 2026-11-16 spec `architecture-review-sweep`): `Gate` is the
    vocabulary and `PostMergeGate` (`tester`, `ops-post`) the post-merge subset; `ops-pre` holds
    a merge and is never written by hand, and the old name `devops` reads as `ops-post` through
    `read_old_gate` alone (spec `2026-12-09-gates-and-queue` R29a, R29b). `fr migrate artifacts`
    rewrites it in the live carriers (`fr.artifacts.gate_names`, R57: spec 3 -> 4, journal 5 -> 6,
    a strategy manifest by a `Repair`); a merged feature's frozen root keeps it on disk and is
    rewritten in memory when read across features. The step tag of a Test
    Plan line (`fr.spec.StepGate`, `_TAG_RE`), the ops stub's leading tag, a strategy manifest's `gate:`
    and a triage `exit:` remap value all derive from them (`tests/unit/test_gate_vocabulary.py`).
  - **`fr/verification`** (2026-10-06 spec, `verification-strategies`) — how a change
    is proven: `model.py` (`StrategyManifest`, closed placeholders), `resolve.py`
    (repo > env > wheel > marketplace, same order as workflows), `check.py`
    (`fr verification check`), `spec_section.py` (the spec's `## Verification`
    grammar, a prose-only section counts as none), `effective.py`
    (`effective_strategy`/`is_post_merge`, the ONE place a row's strategy is
    decided, in R7's order), `rows.py`, and `walk.py` (`fr verification walk`:
    install through the repo's `.fr/candidate-install` into a tmp prefix, smoke,
    each row's scenario, a log bound to the run, strategy, manifest hash and code
    tree; `fr/run/observed.py`'s allowlist decides which walk command `deliver` will
    witness). `commands/verification_cmd.py` also owns `prerelease` (the
    `prerelease.yml` dispatch). The matrix rows carry `verify`, `scenario`,
    `issues`, `harnesses` and `walks` (`fr/acceptance/walks.py`).
    Author-facing doc: `docs/verification-strategies.md`; this
    repo's own contract and scenarios are `.fr/candidate-install` and
    `tests/scenarios/`, run in CI by `tests/integration/test_scenarios.py`.
  - **`fr/run`** — the durable cursor (`docs/fr/runs/<run-id>.yaml`,
    git-tracked), driven by `fr run {start,adopt,status,advance,resolve,check,cost}`
    (`model.py`'s `RunState`/`StepRecord`, `commands/run_cmd.py`). `advance`
    executes a `kind: cli` step directly and never a `kind: agent` one — it
    emits a dispatch brief instead; `resolve` is the only way an `agent`
    step's cursor moves past `running`. `cost` prints a run's cost per step
    and model from its usage file (`fr/run/cost.py`; run 7 moved every figure
    out of the cursor — the v5/v6 shape is frozen as
    `fr.run.legacy.RunStateV6`); `deliver`'s derived
    `proportionality` evidence runs `fr plan proportionality`
    (`fr/proportionality.py`). `plugins/super-fr/defaults/workflows/` ships
    the manifests this resolves (`fr-goal.yaml`, the pipeline `/fr-goal`
    itself now narrates); a repo may override one wholesale under
    `.fr/workflows/<name>.yaml`. Shipped manifests are NOT
    mirrored to OpenCode/Hermes like skills/rules are — `fr run` is a CLI
    surface every harness drives the same way, not a per-harness prompt.
    `fr-goal` and `fr-goal-light` run `lens-review` between `journal-check` and
    `deliver` (spec `2026-11-12-review-lenses` §3.C):
    `fr.run.evidence.target.evidence_target` has a third, FEATURE-level target (a flat step emitting `journal:plan`: the plan
    journal, no phase, `feature=True`), which reads `reviewer` as a
    `<lens>=<dispatch-id>` map over `lens_set` recomputed at resolve, gates
    only `l-<lens>-r<k>` findings, and derives `lenses` (per lens, files
    examined and findings raised; `none` for an empty set, which owes no
    `review`/`reviewer`). Adoption never infers the lens review done. The
    `fr-debugging` shape has no `lens-review` step.
    **What `fr/run` decides and `commands/run_cmd.py` prints** (spec
    `2026-11-27-run-verdict`, #1519): a check returns a `Verdict` or raises a
    `RunRefusal`, each line a `Say` (`verdict.py`) that carries the options its
    old print passed; `run_cmd`'s `_say`, `_settle` and `_refusals()` print it. The
    unobserved-gate channel is `unobserved.py`; the rest of the engine is `steps.py`
    (lookup, run ids, completion), `deliver.py` (the deliver gates), `brief.py` (the
    dispatch briefs and records), `provenance.py` (the operator gate's provenance,
    with `GATE_DECISIONS`) and `evidence/` (the evidence verifiers). `fr/run`
    imports no `typer`, no console and no `fr.commands` (`rich.markup` alone is
    allowed), held over the whole package by `tests/unit/test_run_writes_layering.py`.
    `fr/run/liveness.py` (2026-09-20 unit-record-unification §4.G, gh#518) is
    the ONE definition of "idle" — a run that is advanceable with nobody
    working on it: `is_idle` (pure) behind `fr run check --idle` (exit **3**),
    plus `--stalled-after` (reported, never failed). It also owns the three
    predicates `advance` shares with it (`gate_pending`, `next_step_id`,
    `hold_on`). Two adapters call that CLI and re-derive nothing:
    `plugins/super-fr/hooks/fr-run-idle-guard.sh` (Claude Code `Stop` — BLOCKS;
    always exits 0, deliberately no `set -e`, because exit 2 from a Stop hook
    is itself a block and `fr` exits 2 on every refusal) and
    `packages/fr-opencode-plugin/src/idle.ts` (`session.idle` on 2.0.32,
    `session.execution.succeeded` on 2.1.x — CONTINUES; live-proven 2026-10-23,
    so `enforced`). Both act at most once per run `position`.
    **Ready tickets** (spec `2026-12-batch-ready-tickets`): one decision
    (`tickets.decide`/`project`) reads its inputs from a `TicketSource`
    (`ticket_source.py`): `checkout(root)`, or `published(...)`, a temporary byte
    copy of one placement commit and one product commit, gone with what the
    process remembers of it after the block. `run/ready/` lists every live run for
    `fr run ready` (`commands/run_ready_cmd.py`): its unit, a `here` and an
    `elsewhere` answer, what withholds it, and every run it cannot read, named.
    **The fix check** (spec `2026-12-batch-review-convergence`; the procedure is
    `docs/reference/workflow-shapes.md`, "When a review finds a defect"): a held review
    stays open while its findings are fixed. `fix_check.py` opens and counts the rounds
    (`fr run fix-check`), `rounds.py` gives a pending round one state and its rule,
    `checkers.py` reads who answered and what the review's agents returned, `review_limit.py`
    holds the limit of 3 rounds and the operator's one answer at it, and `review_lineage.py`
    keeps an abandoned review's findings (written with the cursor by
    `writes.save_run_state_noted`), never reuses an id and checks `same-as` links; its
    `lineage` is the one answer to which findings are earlier ones, read from the attempts and
    `Ticket.journaled`, never from time stamps. The `run` kind is at version 15 for these
    transitions (stamp-only hop `fr.artifacts.run_fix_check`). A ticket pins a stamped input
    with its stamp at `ArtifactKind.pinned_at`, so a stamp-only hop moves no held unit's input.
    `ready/refresh.py` is the one fetch before a listing, for the command and
    `RunSource`; the listing's git processes follow the live runs, never the merged.
    What only this host cannot read (`Reader.lose`, `Run.unread`) is named, and the run
    is judged as published. A tip counts as fetched only inside the listing
    (`protection.settled`), and no copy it makes outlives it (`leaving_no_copy`).
    `fr/placement/live.py` holds the one rule for live, landed and waiting that
    quiet plan discovery (`placement/dispatch.py`) shares. `fr_dispatch.run_source.
    RunSource` yields the offered tickets as run items and reads again only when
    a ref, a checkout or a workspace record moved.
  - **`fr/tracker`** — the tracker protocol (`model.py`'s `Tracker` Protocol
    + `TrackedItem`, a structural stand-in for `WorkItem` so `fr` never
    imports `fr_dispatch`; `github.py`'s `GithubTracker` is the one
    concrete adapter). No second adapter exists yet — protocol-level only.
  - **`fr.harness`** (2026-09-18 spec, `harness-parity-matrix`) — a fourth
    closed vocabulary, sibling to `fr/workflow` and `fr.capabilities`: the
    shipped `parity.yaml` (`src/fr/harness/parity.yaml`, loaded via
    `importlib.resources`, never mirrored — it ships inside the `fr` wheel
    like any other package data) declares which enforcement/interaction
    surface is wired on which harness; `observe.py` reads the real
    registration files (`hooks.json`, `.hermes/config.snippet.yaml`,
    `fr-opencode-plugin`'s marker comments) independently of the
    declaration, and `check.py` is the only bridge between the two. CLI:
    `fr harness parity` (`commands/harness_cmd.py`). `prose.py`'s
    `scan_prose` is the sibling tool/argument-neutrality scanner (`TOOL_VOCABULARY`,
    `ARGUMENT_VOCABULARY`) over skill, agent and rule prose.
  - **`fr/triage`** (2026-09-21 spec, `fr-triage`) — backlog triage, split
    into a deterministic **engine** (`fr triage {collect,check,render}`,
    `commands/triage_cmd.py`, the names its sibling command modules share; `commands/triage.py`
    imports every sibling so each registers its commands, and `fr.cli` takes `triage_app` from
    there, so every `fr.commands` module imports on its own) and a thin **skill**
    (`plugins/super-fr/skills/fr-triage/`) that holds only the judgement
    discipline. The split is forced: the OpenCode/Hermes mirrors copy only
    `SKILL.md`, so a script bundled beside a skill never reaches them — only
    the `fr` wheel reaches every harness. State lives in the scope's state
    directory, `$HOME/.cache/fr/triage/<scope>/` (`owner--repo` or `owner`,
    lowercased; `--dir` overrides), which is its own git repository, so it syncs
    `refs/heads/fr-triage/<scope-id>` with no product clone (`triage_cmd.resolve_state_dir`,
    2026-10-07 cloud-triage spec; 2026-11-19 S1 R17). `fr/triage/state_home.py` moves an
    older clone's `.fr/triage-state/<scope>/` there on first use (R18: refused while a live
    `drive.lock` names a driver, an older cache set aside as `<scope>.pre-s1`, a tombstone
    file left for an fr below S1 to fail on; restart the driver after upgrading), and a
    one-repo scope may name its state repo as `triage.state_repo` in `.fr/settings.yaml`
    (`schema: 2`, R20): `facts.json` (collect), `judgements.yaml` (the
    agent's, shape in spec §3.D), the pages (`fr triage overview` writes Overview,
    Roadmap and Issues, `batches` the Batches page; one name each, read from
    `components.PAGES`, spec 2026-11-18-triage-pages-ux). Roadmap (spec
    2027-01-batch-roadmap-priority) is `roadmap_render.py` over `roadmap.initiatives`, the
    one join of ranked entries, published indexes and the charts `charts.read_charts` reads
    at render time; `write_overview` reads the charts and builds the initiatives once, for
    Roadmap and Next up. Judgements schema 23 adds a ranked entry's `chart`, `assessed_at`
    and `parked`. Roadmap's stages (spec 2027-01-batch-roadmap-lifecycle) are
    `lifecycle.py`: `merged_work`, the one reading of what an issue's merged pull requests
    prove (a gate owed, not recorded, a counted pass, nothing asked), which `initiatives` reads
    for completion too, and `workstreams`, a stage per workstream and the main stage per
    initiative from the one table `STAGES`; `roadmap_sections.py` draws a card's stages and
    the Lifecycle view, beside Priority in one `components.tab_set`. Every page shares three modules
    (spec 2026-12-batch-triage-interactions): `records.py` renders the issue records the
    inspector shows, `inspector.py` holds the address script, the inspector and the keys as
    constants that import no renderer, and `filters.py` the one filter bar of Overview,
    Roadmap, Issues and Origins with its saved views. The state directory is never
    committed by default, so it is NOT an artifact kind. This repo keeps a
    durable copy of its own scope's inputs and history (judgements, origins,
    subsystems, snapshots, the architecture fragments' sources) in
    `docs/triage/`, which the driver no longer writes (spec 2026-12-03-metadata-off-product-branch
    R16: the state's one durable home is its `fr-triage/<scope-id>` branch, and `.fr/triage.yaml`
    refuses an `export:` key); the cache stays the working copy (see `docs/triage/README.md`).
    `collect.py`'s
    `Forge` protocol (one implementation, `ClientForge` over the forge
    adapter) is the one place a second forge lands — that backend's adapter
    implementing the reads, not an edit to the collector.
    `triage` is in `fr.artifacts.trigger.READ_ONLY_COMMANDS` (it never
    touches a registered artifact), so the migration gate never refuses it.
    `check` exits 0 whatever it finds (2 when the facts or judgements are missing or
    unreadable); its core sets are unranked (issues and PRs), settled,
    orphaned (the key names no repo collect read — the only set safe to act
    on without the forge) and unreachable (the forge would not show the issue,
    the repo was skipped, or the key was judged after the last collect). A
    DELETED issue is unreachable, not orphaned: collect views every judged key
    in a collected repo, so its failure is always recorded. The last set,
    stale dispatch, arrived with batches: an `fr:in-progress` issue whose
    batch marker comment is older than `stale_dispatch_days`, with no PR.
    **Batches** (2026-09-25 spec, `triage-batches`): `fr triage batch
    {list,create,edit,cancel,suggest,dispatch,merge,drive}`
    (`commands/triage_batch_cmd.py`) turn a group of judged issues into one
    fr-goal run with one PR. `judgements.yaml` carries `batches:` with
     engine-appended `events` (the schema is `fr.triage.model`'s, see
    the waves paragraph below) and `facts.json`
    (open-PR join with `files`/`head_oid`, `batch_prs`, per-repo `config` from
    the target repo's `.fr/triage.yaml`). The engine is `fr/triage/batch.py`
    (stages, open-batch rule, the one writer, the §3.F merge order),
    `batch_dispatch.py` (brief, marker comment, and since #1520 step 5 the verb's body,
    `dispatch_batch`), `batch_version.py` (reservations) and `batch_merge.py` (reconcile,
    refusals, execution).
    `dispatch`, `merge` and `cancel` write the forge only with `--yes`, only
    through the `GhClient` adapter (§3.J; glab/tea raise
    `UnsupportedForgeOperation`, gh#611); git runs only in
    `fr/triage/gitseam.py`, which a tripwire keeps apart from the forge ban
    that globs every `batch*` module. `triage_batch_cmd.py` is `fr`'s second
    `find_spec`-guarded soft point into `fr_dispatch`
    (`test_import_direction.py` `_SOFT_POINTS`).
    **The driver, dispatch and adopt live in `fr/triage`, behind one ports object** (2026-11-28
    spec `arch-triage-ports`, #1520): `wave_driver.py` holds `WaveDriver`, the class `batch drive`,
    `drive pass` and `batch merge` run, composed of nine section mixins, `wave_driver_{reach,
    snapshot,landing,reads,execute,recovery,queue,archive,slots}.py` (plus `wave_driver_items.py`,
    the read of a batch's run cursor), each subclassing the `DriverState` protocol so mypy checks
    it alone. Its two limits (2026-12 spec `batch-worker-capacity`, #2352) are one pure module,
    `fr/triage/drive_limits.py`: what counts against `--max-inflight` (the drive's selection in
    flight) and `--max-workers` (every active worker, a state fr cannot read included), their
    words, the hold line and `drive-limits.json` (0600, host-local); `wave_driver_slots.py` reads
    the workers through the `observe` port before each plan, counts again before each start
    from the plan's sets, and writes that record, which the pages and `drive status` read.
    `drive_limits.looked_at` is the one rule of which batches the driver still reads (an
    archived close-out and a claim release are records, not a worker's activity: `is_record`),
    and an archived `closeout` event is final (`batch_drive.closeout_of`, super-fr#2383).
    `fr/triage/page_notes.py` (pure) words every note Batches and Overview give of unread
    sessions and of the limits, as a warning or information (`Note`), from
    `read_sessions`' `Unread` and that rule; both pages ask every runner.
    `wave_driver_ports.py` defines `DriverPorts`, one frozen record of every command-layer
    effect (forge client, checkout, runner, work item, clock, state writes, console, refusal),
    and the structural protocols the moved code types against (`RunnerLike` and the session
    copies). `triage_batch_cmd.command_ports()` is the composition root: it fills each field
    with a call-time lookup of the command module's own name, so a test that patches
    `triage_batch_cmd.<name>` reaches the driver before or after it is built. `operator_entries.py`,
    `batch_dispatch.py` (the `dispatch_batch` verb body), `batch_preflight.py` (the intake,
    claim and tracking refusals that dispatch, adopt, the driver and the other verbs share)
    and `batch_adopt.py` (`adopt_batch` and its helpers) take `ports` the same way: a helper
    that refuses or prints takes `ports` first (`ports.fail`, `ports.say`), and
    `_run_adopt_steps` tells a refusal apart with `ports.is_refusal`. None of these modules
    imports a command module, `fr_dispatch` or `typer`, at any nesting level, and each but
    `operator_entries.py` stays under 1,000 lines: `tests/unit/test_triage_driver_layering.py`
    enforces both. The drive-pass
    boundary tripwire reads `wave_driver.py`, every `wave_driver_*.py` module and the functions of
    `operator_entries.py` that take the driver, and refuses a read of the system clock anywhere in
    those modules (`ports.now()` is the driver's one clock); the forge
    ban and git-seam tripwires glob `batch*.py`, so the moved code stays under them. The
    command module keeps thin delegates (`dispatch_batch`, `adopt_batch`, `_tracking_gate`
    and the rest its other callers and tests reach by name) that pass `command_ports()`;
    replace and recovery stay there, behind their own `find_spec` guard.
    **What each batch in flight does, and the notices** (2026-12 spec
    `batch-operator-wait-alerts`, #2291/#2292): `fr/triage/activity.py` is pure: the record
    (`activity.json`, 0600, host-local, no `state_ref.REF_FILES` entry), `observe`, the facts
    (`activities`, `headline`, `breakdown`), and the one rule that a notice is owed (`due`) and
    the one text of a notice (`notice_text`). `fr/triage/session_watch.py` holds `SessionWatch`,
    the only writer of that record: a looping `--yes` driver ticks it in a thread inside
    `drive.lock`; it saves a notice's intent before the send, sends in a thread of its own, and
    gives and saves nothing after a stop that outran `STOP_LIMIT_S`. Its clock, its sleep and
    its one runner loader are arguments, the seam the tests and both operator-waits
    scenarios use. It reads runners through the optional `SessionObserver` and
    `OrchestratorAlerter` (`fr_dispatch.protocols`), converted at the soft point in
    `triage_kanban_cmd`; that read never runs `herdr-app` (only a page's `session_notes` reads
    the window, and a wait's row takes the hidden note from it). `session_items` and
    `session_tabs.batch_sessions` must name the same sessions. `fr_herdr.hc_alert` finds the
    orchestrator and types only into an empty box. The record, the notices and the log hold no
    session's text, nor do the pages for a herdr-core question; a cloud session's **Session
    blocked** row on Overview does hold the text the cloud gives (`session_notes`).
    **The board's decision views** (2026-10-02 spec `wave-driver`, I): `views.py` is pure (`needs_you`, `next_up`
    over a driver `Snapshot` built from the facts and, when given, the driver's live answers
    `board_reads.BoardReads`, so the board and `drive_pass` read the same inputs; `split_unfinished_waves` splits
    Overview's unfinished waves into active and other). `board_reads.read_board` reads
    those answers at render (a label's adder, for every labelled PR in a repo with an `approvers:` list; a cancelled-only red PR's re-run verdict, a repo held under
    `git.push`/`git.pr: ask`) through the driver's own rules, never writing the forge; every render reads
    them, the driver's pages through its `checkouts`. `issue_ref.parse_issue_ref` is the one parser of an issue
    reference for `fr triage admit` and `fr triage issue show`. `snapshot.py` stores/diffs the per-render
    snapshots (`render.py` reads no clock; the command passes it),
    `shell.py`'s `page_shell` writes every page's document (fonts, top bar, masthead, source dates, page padding);
    `components.py` holds the colour tokens, the one `fold()` and the tab script authored fragments use (`[data-tabs]`). `Judgement.kind` and
    `Judgements.features` load on any schema; `check` has an `unplaced` set.
    **Timestamps:** `timestamps.py`'s `parse_aware` is the one reader of a forge or fact timestamp
    that must be timezone-aware (`None` for missing, unparseable or naive); a second function with
    its body fails `tests/unit/test_triage_timestamps.py`.
    **Origins and the architecture page** (same spec, E and F): `fr triage origins {collect,check,render}`
    (`origins.py`; classification is the `fr-origins` skill's, which sets `origins.yaml`'s
    `classified_at`; the page's Coverage section reads the scope's `facts.json` through
    `triage_origins_cmd.read_forge`, never as an error) and `fr triage architecture render`
    (`architecture.py`): measured sections (line counts via `gitseam`'s `ls-tree`/`grep` at each
    `subsystems.yaml` ref, cached by commit, in one `Measurement` the driver may reuse only under
    the same definitions; `measure_code=False` reads no directory), the Other card (issues by theme,
    unmatched files by directory), Definition changes from the append-only record `definitions/`
    (`definitions.py`: `canonical`, `load_record`, `measure_effect`, `write_entry`, numbered files;
    an `OBSERVED_FILES` entry of the state ref), and authored `architecture/` fragments where the
    manifest places them. A fragment entry or
    fold member takes `authored:` (`fragments.py`, `splice(undated=)`).
    **Waves and the driver** (2026-10-02 spec, `wave-driver`): judgements
    schema 3 adds `wave`/`after` per batch and the `post_merge`/`closeout`
    events; schema 7 adds audited `replacement` attempt/success/failure events
    that never change dispatch age or lifecycle; 8 adds `claim_taken`, which makes a
    taken member's claim owed (gh#1120); 9 the merge-train events; 10 the collected close-out
    (`closeouts:`, `closeout_handback`, `closeout_hold`, exit-gates R15/R27); 11 added
     `archive_conflict` (merge-truth R12); 12 recovery ownership/session audit metadata;
     13 the wave merge queue's `queues:` list, the batch `deferred`/`requeued` events and
     the `patch_id` of an approval and an update (wave-merge-queue R12, R24); current
     writers stamp 22 (read 1–22): 22 adds the queue's `queue_timeout` event (a confirmed CI
     timeout's retry or infrastructure hold, 2026-12-batch-ci-reliability R11-R13, R19); 21
     adds `Batch.waivers` (2026-12-batch-prerequisite-ancestry R9); 20 adds an approval's
     `fragment` and `voided_by`
     (2026-12-batch-release-fragment-pin R6, R7); 19 adds the driver's `baselines:` (2026-12-batch-landing-evidence
     R5: one `BaselineRecord` per merged gated PR, the commit it landed with, or the reason
     no later read can tell it, written only by `save_baselines`); 17 (2026-12-09-gates-and-queue R29) keeps one queue entry
     kind beside a batch, `operator`, and reads an older file's close-out, archive, export and
     housekeeping entries through the frozen `fr.triage.legacy.QueueRecordV16` as `legacy`
     entries (`was` names the old kind) that are never planned, and (R34, R57) drops a queue
     record's `wave` and adds the `queue_conflict`, `queue_trial`, `queue_wait` and
     `queue_merged` events, so every fact the executor decides on is in the record
     (`fr.triage.queue_facts`) and a `QueueExecutor` built fresh each pass decides as one
     kept alive; the queue runs only under the drive lease, which `QueuePorts.lease`
     (`lease.check_held`) reads again just before each landing (R34a); 16 added the `queue_trusted` event (2026-11-30-queue-followups-2
     R10: a lone entry's combination proven by its green PR merge ref, `fr.triage.queue_trust`,
     lands without waiting for its own CI) over 15's `handback_owed` event
     (2026-11-30-batch-driver-truth R8) and 14's `conflict` event `onto` and `reissue`
     and the operator's `queue_requests:` (`queue_add`/`queue_remove`, folded by
     `fr.triage.queue_requests`; wave-queue-gaps R11, R16). The driver's queue readers
     read every collected repo a request names, batch or not (`reader_repos`), and a
     pending operator entry counts as `pending` work (`wave_queue.operator_work`), so the
     loop never reads `done` over an undrained queue.
    `fr triage batch replace` owns scope then pane locks, checkpoints and cross-store
    repair, never replaying uncertain submission; `drive` runs waves to completion.
    `batch_drive.py` is the pure pass (a `Snapshot` in, ordered `closeout-fr`,
    `dispatch`, `blocked`, `warn` actions and one `QueuePlan` per repo out; no
    `fr_dispatch`, no git, no process, the clock passed in); the command
    re-collects the facts of the repos a pass reads (`triage_cmd.collect_into`), executes the queue
    through `fr.triage.queue_exec`, dispatches through `batch_dispatch.dispatch_batch`,
    fast-forwards, runs the repo's `post_merge` argument list through
    `gitseam.Checkout`, and closes out in process. A `drive.lock` (pid, start time) refuses a second driver.
    Under quiet and stealth a close-out is `fr.closeout.close_out` (`fr closeout feature`,
    spec `2026-12-03-metadata-off-product-branch` R8-R12): Test Plan outcomes checked, the
    run's out-of-scope findings filed by `archive_followups`' own code, the `merged:` record
    and the feature's own repriced usage files in one commit on the placement branch, one
    push, no PR; the second read of its record (`closeout: true`, never `fr archive
    --branch`'s), the filing and the writes run under the placement's lock. A held one
    returns `held` with its reasons (exit 1) and records nothing on the placement branch,
    naming any issue it filed first. The driver calls it in process (a `closeout-fr` action,
    `batch_closeout.quiet_closeout`; ports `close_out_here`, `close_out_inputs_changed`) once
    a landed batch with no post-merge gate is due: no session, no collected close-out, no
    one-per-repo wait; a closed one is recorded as the batch's archived `closeout` event,
    and `Snapshot.placements` decides the path. `WaveDriver._placement_of` is the one
    placement reader of a pass: unreadable settings are `unread: <why>` (a Need, nothing
    started), an unreadable clone `unread clone: <why>` (gh#991's handling), never `repo`.
    Each held attempt is one `closeout_hold` event (`item` the feature id, `reason`
    `close_out`'s sorted reasons joined by `; `) and a Need; it is tried again only once the
    feature's root (its `after-merge/` included) on the placement ref has a commit newer than the hold
    (`close_out_inputs_changed`, `ArtifactView.last_change`), or after a hand-run `fr
    closeout feature` the driver adopts. The collected close-out (one session and one
    housekeeping PR per wave, `fr triage batch closeout`) and the per-batch close-out tab are
    gone (gates-and-queue R30, review p5-r5): the engine refuses a `repo` repo, so
    `batch_closeout.py` keeps only `quiet_closeout`; old `closeouts:` markers are only read
    (`collected_under_way` holds a placement move). After a feature merged, what is recorded for it (a Test Plan
    outcome, a walk) goes to its `after-merge/` directory: `fr.placement.ledger.own_merged`,
    `fr.journal.model.ledger_journal_path`; `journal_entries` and `close_out` read the
    feature's journal, then the `after-merge/` one. The driver reads a merged PR's gates as the PR
    landed them (2026-12-batch-landing-evidence R1-R8): `fr.triage.baseline.find_baseline` finds the
    landing baseline, the placement branch's commit at the forge's merge time under quiet and
    stealth (`fr.placement.pushlog.PushLog` over `GhClient.branch_moves`, the forge's push log,
    whose times the server sets; no commit date decides it), the merge commit under `repo`;
    `wave_driver_landing.LandingMixin` asks it on both routes, reads each repository's push log
    once a pass and keeps what it found in `judgements.yaml` with `--yes`. `ledger.gated_rows_at(
    baseline=...)` reads the cursor, spec, plan, journals and rows at that commit, and the
    feature (`PlacementView.feature_at_tip`); the fold reads the run's own spec, cursors and fragments at
    that commit too (`CleanLayout.pins`, which `frozen_commits` answers; for an adopted feature
    the pin stands for the adoption), never where commit dates freeze them. The run is the one
    whose cursor records the PR (its `pr` or a step's emitted `pr`), else the branch's only run
    (`baseline.landed_run`). What the baseline's commit holds already counts for nothing (R7,
    R9): `baseline.landed_evidence` reads the walks of every feature's fragments there
    (`after-merge/` too, through `acceptance.walks.view_walks`, which the DevOps stage's
    artifact pin shares) and the run's spec- and plan-journal entry ids (under `repo` at the
    merge commit, below either artifact root), less a Test Plan step's outcome still owed
    there, the n/a of a step the spec there declares as nothing to walk while the spec judged has the
    same step (`Evidence.judged`), and the evidence of
    an op the plan there gives `phase: pre-merge` (`Evidence.op_entries_of`), which belong
    before the merge; `gated_rows_at` reads a row walked only when it reads walked as it stands and by a
    walk that remains once every walk of the landing is left out, whichever row it was on
    (`GatedRow.left_out` marks one that reads walked but not without those, which `pr_gates` reports as
    `gate-held`), and words a step or op open only for that as recorded before the PR merged.
    `gated_rows_at` reads what the landing commit holds inside `_landing_reads` (the cursor,
    spec, plan, fragments, journals; all of `landed_evidence`): any failure there is a
    `LandingReadError`, never an empty set, which both routes turn into an `Unknown`
    (`ledger.unread_landing`); what a tip holds (configuration, runbook, `after-merge/`, the
    run under `repo`) stays a `TriageError`. `after-merge/`'s spec and plan journals are
    appended to the copy at the tip by name (`_append_after_merge`, `ledger_of`: one plan
    journal per plan), and `landed_evidence` reads them at the landing by name too. The walks of a landing are read
    once in a process (`baseline._LANDED_WALKS`). An unknown baseline is `GateLedger.unknown`:
    the driver passes none of the PR's gates and reports `gate-held` once per stable cause
    (`Unknown.cause`, a forge failure by its type and `forge_error_kind`, else the reason)
    with the reason, the walker and, under quiet only, `fr gate pass`; under stealth
    `fr gate pass` and the walkers' pass are refused in the workspace, so the report says a
    person changes the label on the target. A label or pass
    the driver may not write (`forge.labels: off`, the stealth guard's `StealthForgeWriteError`,
    the gate order, a gate owed by typed obligations) is said once per reason and is no progress
    (`ExecuteMixin._refused`). A plan's unreadable ops hold every ops-post instance, each reported
    `gate-held` with the reason and the same way out; a planless fix's gates are left to their
    walkers and nothing is said of them (`GateLedger.planless`: the copy holds no declaration). `fr gate pass`, the walkers, `fr release status` and the close-out pass no
    baseline and read as before. The gate walker that passes the last held
    instance closes out in process through the `Gate.close_out` port after pushing its
    evidence to the placement branch (`ops.placement_writes.archive_record`), and a held one
    stops the walk with exit 1; neither walker pushes a product branch or opens a PR.
    **One merge path** (2026-11-19 spec `wave-merge-queue`, R22, R23, R32): the per-merge
    train, the forge merge-queue mode, the `enqueue` executor and the update path are
    gone, and `batch_merge.py` keeps only what the queue shares (the merge method choice,
    the required-checks rule, `unresolvable`). Every merge is an entry of
    `fr.triage.wave_queue`: a batch PR, or since spec `2026-12-09-gates-and-queue` R29 an
    `OtherEntry` that is a PR the operator added with `fr triage queue add` (`Admitted`, its
    `approved-fr` recorded as a queue `approval`, settled by `approval.settle_entry_approval`).
    Every entry is admitted by one rule (`readiness.operator_readiness` / `batch_readiness`):
    open, approved at a recorded head, its own head green, not conflicting, `gate:ops-pre`
    settled, and for a batch whose evidence relies on the merge queue the forge's enforcement
    proven this pass (`wave_queue.queue_unproven`). No close-out, archive, export or
    housekeeping PR is an entry; `closeout_revive.py` is gone. Each PR the
    queue knows has one state (R31, `wave_queue.states`, `STATE_KINDS`), which the queue line,
    the board, the PR marker comment and `fr triage queue list` print; an operator entry whose
    own head is red or conflicting is a Need at once (R32). A repo with no `queue.ci`, a forge merge queue on its base,
    or a forge that is glab or tea is `queue-held` with the reason. `fr triage batch merge`
    drives the same engine in the foreground (`WaveDriver.queue_only`). Since spec `2026-12-09-gates-and-queue`
    R28 that queue is one continuous queue per repo (`fr.triage.wave_queue.current_record`: the
    scope's latest record unless an older fr drained it; the first event with a base starts the
    next, `fr.triage.queue_record.queue_writer`), and R30 serves only a repo off the `repo`
    placement: `fr.triage.placement_gate` is the one rule the pure pass, dispatch, adopt and
    `fr triage queue add` refuse by, an unread placement refused as unread. Old `update` and
    `enqueue` events are still read (the approval verdict's `reaches` keeps judging an
    approval recorded before schema 13); nothing writes them. The queue works in trains
    (spec 2026-12-09-gates-and-queue R35b, R35d: `train_open`/`train_end` events, judgements
    17; a halt's `refused` keeps it past a move of `main`), and a gated PR of a later wave is on
    `wave_queue.waiting` (R36a, fed by `fr.triage.gated_merged`), which the outstanding limit
    (`drive_limits.outstanding`) spares;
    a combination whose CI is a confirmed timeout (`fr.triage.ci_timeout.judge`: every failure
    explained by the job time limit, GitHub's own annotation on every cancelled job, a failed
    gate excused only when its `started_at` is at or after every cut-off job's `completed_at`
    in its run (`commit_checks` records carry both; a late-starting ordinary required job reads
    the same, so the event's `excused` names every failed check excused and the hold shows
    them, `also failed: …`), asked before `ci_rerun`, whose
    cancelled-only rule for batch PRs is unchanged; a run still going with a recorded retry, or
    with a job concluded `timed_out`, is `going`: pending, nothing more read) is re-run on the
    same commit at most `queue_timeout.RETRIES` (2) retries (not run/attempt pairs) per
    (entry, head) or (version, base), each a `queue_timeout` event written before the forge is
    asked and an `asked` one (with the forge's cleaned refusal) once it answered and again
    only when the answer changed, the not-started wait running from the first, the hold
    quoting the latest; then set aside as `infrastructure hold: …` (a held
    `queue_timeout` naming its `cause`, `spent` or `unstarted`; a `STATE_KINDS` state, one
    Need, no hand-back, no release fault; only a release-only train ended by its held release
    keeps the fault streak; a release held at its version and base plans only its train end)
    until `fr triage queue retry` (a `queue_retry`, which `replay` folds to clear every count
    and hold; the verb lists only holds that stand) or a new head (a move of `main` for a
    release). An unread timeout is proven by nothing; a confirmed one keeps the merge-ref
    proof. The fold, planning pieces and executor step live in `fr.triage.queue_timeout`
    (spec 2026-12-batch-ci-reliability R10-R19);
    whether an instance holds a final is `fr.gates.holds_final` over `Settings.final_envs()`
    (`environments:`, a mapping `<name>: {holds_final: <bool>}`, settings schema 4, R36b), which
    `fr release status` reads too; the driver and the board read it through the one reader
    `fr.triage.final_envs.read_final_envs` (the board for its own clone's repo, saying so elsewhere).
  - **`fr/usage`** (2026-09-25 spec, `lean-cost-aware-process` §5.A) — what a
    session or run cost, and on what, reconstructed from the harness's own
    records: `readers/` (one per harness — Claude Code transcripts, OpenCode and
    Hermes SQLite opened read-only — each returning a `UsageRecord` and NEVER
    raising: a failure is `unavailable`, never a record of zeros), `classify.py`
    (pure `(tool, command|path) -> activity`), `rollup.py` (the harness's dollars
    split by fixed price ratios across activities and cursor step windows, plus
    turns), `render.py` (table / one HTML page, `—` for every missing figure).
    CLI: `fr usage collect|report|backfill|compare` (`commands/usage_cmd.py`;
    `compare` — `usage/compare.py`, 2026-10-06 spec `cost-evidence` §F — is the
    before/after tool: two sets of runs, selected by ISO date/timestamp or run id,
    over committed usage files, cursors of every version and plan journals; phases
    from the plan folder, `--steps` for the main session's per-step figures; pure
    engine, read-only, `—` for any missing input); the
    cache lives under `$HOME/.cache/fr/usage/`, so `usage` is in
    `READ_ONLY_COMMANDS` (`backfill` only writes archive files: it creates
    missing ones and prices sessions an archived one captured while they were
    still open, gh#756). Driver skill: `fr-audit`. Dollars always come from the harness; fr invents no list price.
    §5.B persists it: `file.py` is the `usage` artifact kind
    (`docs/fr/usage/<run-id>.yaml`, one capture per host, host label
    `h-<sha256(run+hostname)[:8]>`, an ALLOWLIST projection — never a
    `model_dump` of a record, which holds raw commands and paths), `capture.py`
    writes it at `resolve --step deliver`, a new host's first resolve and
    `fr archive` (never failing the step), `backfill.py` fills archived runs.
    **Host-side rule** (`fr/isolation/where.py`): `fr run`/`fr usage` execute
    on the harness host — `fr isolation exec` refuses them in devcontainer
    mode, and the `run`/`usage` groups refuse in-process on a devcontainer-mode
    workspace (`target: devcontainer` marker + container evidence), never on a host-worktree pod or an
    external marker.
  - **`fr/debt`** (2026-10-11 spec, `debt-engine`) — what a repo owes, as one
    `DebtReport` (`model.py`; `schema_version: 1`, frozen). `engine.compute(repo_root,
    *, forge, now, stale_days)` is pure given the forge and the clock: acceptance from
    `fr.acceptance.fold.load_effective` (an unreadable fold is `available: false`, never
    zero), plans from
    `fr.closeout.plan_sweep` (archivable with merge age from `git log` on the default ref,
    stale when the plan dir, its run branch and its PR's `updatedAt` are all older than
    `stale_days`), and owed items folded by `fold_owed(OwedSources)`, one per key
    (`spec:`, `plan:`, `row:`, `issue:`), precedence journal > row > plan > issue (a new
    source is one `OwedSources` field and one `OWED_PRECEDENCE` entry). `debt_total()`
    is the one definition of zero debt. `render.py` has `text`, `markdown` (markers
    `<!-- fr-technical-debt -->` and base64 `fr-debt-figures`) and `parse_figures`;
    `forge.py` adapts `GhClient` to the engine's `DebtForge` protocol. `.fr/debt.yaml`
    takes one key, `stale_days`. CLI: `fr debt [--json] [--stale-days N] [--offline]`
    (`commands/debt_cmd.py`), read-only, so `debt` is in `READ_ONLY_COMMANDS`;
    `fr acceptance digest` re-renders the report's Acceptance section. `DEBT_STATUSES`
    (`acceptance/model.py`) is the one status set `open_rows`, status and the digest count.
  - **`fr/gatebackfill`** (2026-11-01 spec, `gate-backfill`) — brings pre-v6 owed work
    into the gate lanes, per repo: `fr gate backfill` (`commands/gate_cmd.py`) reads the
    forge and writes a plan file OUTSIDE the repo (`$HOME/.cache/fr/gate-backfill/<owner--repo>/plan.yaml`,
    so `gate` stays forge-only and in `READ_ONLY_COMMANDS`); `--yes` applies it. `candidates.py`
    (the debt fold plus the operator manifest), `delivery.py` (the evidence chain to the merged
    PR), `model.py` (strict plan file and manifest), `render.py` (summary and the repo-file
    commands), `forge.py` (the read port and `Git`), `trackers.py` (the two marker lines
    `fr_gate_marker` reads, the adopt/link markers, the printed `fr gate pass` command) and
    `apply.py` (`apply_plan`: every forge write through the one `GhClient`; the trackers and
    comments of the viewer or of a `pr_authors` login, `config_trust.trusted_accounts`, are
    fr's own; labels ensured
    lazily, idempotent, only `owned_owed_key`-accepted trackers reused or closed; an adopted
    foreign issue gets a comment and labels only). Operator doc: `docs/gate-backfill.md`.
  - **`fr/record`** (2026-09-25 spec, `lean-cost-aware-process` §5.C) — step
    records: one YAML per agent step at
    `docs/fr/runs/<run-id>.records/<step>[__<item>].yaml` (artifact kind
    `record`, transient: committed while the step runs, deleted by the resolve
    that applies it). `model.py` (`StepRecord`; `allowed_sections` reads the
    step's `emits:` — `journal:<scope>`, `plan:ticks`, `acceptance`, the tokens in
    `fr.workflow.artifacts`), `apply.py` (`apply_record` — THE one bookkeeping
    write path: validate against the manifest and disk, build every write in
    memory, write atomically, run `fr run resolve`'s own gates in process via
    `run_cmd.resolve_in_process`, restore every byte on a refusal, commit once,
    one line), `template.py` (the pre-filled record in the dispatch brief's
    `record` key and `fr pickup`, or "record in progress"), `pr_body.py`
    (`deliver` renders `pr-body.md` and refuses a live PR missing a required
    section, read via `fr.gh.view_pr_body`), `gates.py` (the refactor gate,
    moved here from `fr plan self-review`). CLI: `fr run resolve --record`;
    `fr journal add/resolve`, `fr plan edit --tick/--complete-phase` and
    `fr acceptance add/set-status` build one-entry records through the same
    engine. The `record` kind is at version 16: 12 added the `lens` journal item
    (`{kind: lens, lens: <id>, title: <why>}`; `apply.py` checks the lens is
    effective, assigns the id and stamps `step`/`phase`), migration
    `fr.artifacts.record_lens`, stamp only; 15 adds `same_as` on a finding item
    (`fr.artifacts.record_same_as`, stamp only); 16 lets the debug step's record embed the
    `followup` declaration at its version 2, with `rows_without_op:` (spec
    `2026-12-batch-premerge-ops-coverage`, stamp only). The `ops` kind is at version 4 (an
    op's `rows:`, the file's `rows_without_op:`) and the `followup` kind at version 2 (the
    same two keys); each hop only moves the stamp (`fr.artifacts.ops_rows`).
  - **`fr.artifacts.layout`** (spec `2026-12-12-fr-branch-layout` R13) — the one module that
    says where each artifact is and what a path names. A `Layout` answers which file an id is
    and which id a file is, which features there are, who owns a row, and what merged features
    held, the last with a number of git calls that does not grow with the features (gh#2024). `layout_for(root)` is the
    checkout's own, `read_only=True` for a reader, `layout_of(space)` and `layout_at(root)` the
    other two ways in; `repo_rel(kind, name)` is the name below an artifact root. A feature's id
    is opaque: never take an id or a path apart, and take a new layout after a write. The fold,
    `compute`, `plan_sweep` and `run_exit` take a `layout=`, `read_ledgers` and `merged_features`
    a space or a layout, so a test can give them one in memory (`tests/unit/test_layout_injected.py`). `TodayLayout` serves
    `repo`, and under quiet and stealth what is still written: `layout_for(root)` for a writer, and `layout_as_written(root)` for a read that goes with a write (`fr.acceptance.fold.effective_as_written`, what `set-status`, `amend`, the record engine and `deliver`'s stamps judge by) or judges the files as they are, the one place that keeps the old quiet layout readable until phase 5 turns the writers over. A reader under quiet or stealth (`layout_for(root, read_only=True)`: the acceptance fold and check, the debt report) gets `CleanLayout`, below. `fr.artifacts.paths` keeps the placement (which root) and the folder table. Outside the layout and `paths`, no module under `packages/*/src` builds or takes apart an artifact path (spec R13): `tests/unit/test_tripwire_artifact_paths.py`'s `layout_offences` fails one, `PERMANENT_LAYOUT` names the frozen readers and old-tree movers that stay exempt whole, `PERMANENT_SITES` exempts a site per (module, function) with the reason it stays right once `repo` is all a layout serves (a tree that is `repo` by construction), and `PENDING_LAYOUT` is empty. A directory in hand is asked through `Layout.path_in` (or `layout_over(root, placement)`), a message name through `shown`/`shown_name`, a file listed in a kind's folder through `file_rel`, a tree name through `tree_of` (`Tree`: `tops`, `by_branch`, `in_entry`, `holds`, `feature_dir_of`), a feature's bookkeeping through `bookkeeping(fid, owner|base|heads)`, what is recorded after a merge through `record_dir`, `after_merge` and `record_glob`, and the README's text through `readme_layout_text`. A feature directory that links out of the features directory is no feature to `features()`: `linked_out()` names it and `fr validate artifacts` reports it. A branch gives its feature through `feature_for_branch` (checked, for a directory) or `slug_of_branch` (unchecked, for a message).
  - **The clean layout** (spec `2026-12-12-fr-branch-layout` R1-R4, R8-R10, R14, R15, R20) — `feature_kind.py` is the `feature` artifact kind (`features/<YYYY-MM>/<name>/feature.yaml`,
    stamp `fr_schema`, born at 1, quiet and stealth only; closed-world model, strict YAML, every
    branch, sha and path validated, and `RepoFormerly` for `repo/formerly.yaml`), `clean_names.py` the
    names (`name_of_branch`, `choose_name`, ids `<month>-<name>`, plan `<id>--<plan>`, run
    `<id>--run-<n>`, a slash id read as a dash id), `clean_index.py` the index (`read_disk`; `read_git`:
    one `rev-parse`, one `ls-tree -r` and one `cat-file --batch` for a commit however many features, kept
    per (repository, commit); feature id, branch and every old id from `formerly` as keys) and
    `clean_layout.py` `CleanLayout` (`clean_over(root, placement, feature, product=, pushed=)`): `path`/`id_of`
    follow R3, R5 and R8, an id two features hold raises `AmbiguousIdError` naming both, and
    `frozen_commits` is `fr.placement.merged`'s over `RefHistory`. Every path it makes or reads goes through
    `unlinked(top, path)`: no component below the root may be a link (a root reached through one is fine),
    and a `feature.yaml` is input, so a problem names its file and field (`problems()`). `clean_read.py`
    reads what a commit holds of a kind and what was recorded after a merge. **The conversion** of a branch
    in the old layout is `fr/placement`'s: `join.py` (pure: which old files make one feature, and where each
    goes; a file no rule covers is a `JoinError` that names it, and `covered(path)` asks that of a name alone;
    `lost` names what a merged directory froze and no file of the tip holds, which comes back), `convert.py`
    (`build(repo, tip, ...)`: the converted tree as commits whose first parent is the tip, every old file under
    its old blob id and its tip version the one that stays whatever the dates of the commits say, the same
    commit id for the same tip on any machine, objects only, no ref) and `unconverted.py` (`reader_layout`:
    the conversion of the checkout as it stands, its commits and files not pushed included, built once per tip
    and remembered under `~/.cache/fr/converted/`, said in one line on stderr; merges and what was recorded
    after them are read from the pushed branch alone). `ENGINE` is part of what a remembered conversion is
    found by: raise it when the same tip gives another commit, which
    `test_the_engines_number_names_what_it_makes` fails on. The pushed branch is converted first and the
    checkout's conversion is given its names (`pins.py`: matched by the old directory and what a feature is
    made of, never by the new id), so one more feature here renames none there. `forms.py` says which layout
    the names of a tree are in (`forms_of`): a pushed tree that holds both is refused by name, and old-layout
    work that only this checkout holds over a clean branch is named and not read. A file nobody added that no
    rule covers is left out of a read of the shared worktree and named; a committed one is refused.
    `as_merged.py` answers which gate holds a row from what each feature said when it merged (its names,
    who delivered its spec, the runs that emitted it), and `rows_stand.py` at which merge the rows of a
    feature stand, read from the FIRST version of `feature.yaml`: no later edit moves either. The tip says
    where to look or adds a suspicion, and never takes a merged row, an owed state or a gate away: every
    version of the bookkeeping must name one merge, a deleted fragment is read from its history
    (`Layout.versions`), an amendment taken out of a ledger leaves its row contested, no side of a merge commit
    is passed over (`RefHistory.written`; `shown` follows `git log`, which passes over one), and
    `tests/unit/test_tip_removes_nothing.py` tries every single edit of those files, in both layouts. `branch`,
    `fork` or `base` may change while no version that says another one has merged (`rows_stand._moved`): a
    branch that never merged is given up and another takes its feature over (R7). What cannot be
    read there is never "none": the gate is a `RowUnknownError`, and rows whose merge cannot be told
    (`MergedFeature.rows_untold`) stay in the fold as contested, with the reason as a notice, while
    `own_merged_fragments` refuses. A shallow clone is refused by `refhistory.whole` for every history read.
    Records keep the names of before, so a reader that shows or matches one asks `first_name`. The old tree
    is input: parse it through `join.read_old`. The modules that build paths are `_LAYOUT_HOMES` of
    `test_tripwire_artifact_paths.py`.
  - **`fr/config`** (2026-11-19 spec, `event-driven-a-la-carte` S1) — where repo
    configuration lives. `space.py`'s `config_space` is the ONE resolver of the
    configuration space (`.fr/` in the product under `repo`, the orphan `fr-config` branch
    under quiet, `<target-dir>/.fr/` on the tracking repo's `<branch>-config` under
    stealth): a working directory, a ref for reads at a commit, and `located` (R13's
    old-path fallback, decided under quiet/stealth by the configuration branch's fetched
    tip); its artifact counterpart is `fr.artifacts.view` (spec
    `2026-12-03-metadata-off-product-branch` R1-R3), the one reader of an artifact that is
    not the caller's own working copy (another feature's, or one at a commit: git objects at
    the default ref, `origin/fr` or the stealth tracking ref, no worktree; `ViewUnreachable`
    when the ref cannot be read), held by `tests/unit/test_tripwire_artifact_paths.py`, whose
    `PENDING_READERS` only shrinks; `tests/unit/test_tripwire_config_space.py` fails any other `.fr` path
    construction. A READER of the checkout's own artifacts asks `fr.artifacts.paths.read_space` (spec
    `2026-12-03-metadata-off-product-branch` R24), never `space_for`: it makes no worktree, and on a
    detached CI checkout with no `fr` worktree it materialises `origin/fr` through the view into a
    temporary feature-less space (`is_snapshot`, `snapshot_source`); a writer keeps `space_for`.
    A question about MANY merged features is asked of git once (gh#2024): `fr.placement.refhistory`
    replays `git log -- <root>` and `merge-base --is-ancestor` over one read of the history, and
    `merged.frozen_commits`, `files_at_each`, `pushed_refs` and `view._ls_each` are the batched
    reads; `tests/unit/test_fold_git_calls.py` fails a fold whose git processes grow with the features.
    `fr spec show <slug>` (`fr.spec_locate`) prints a spec's path and forge link under any placement. `protection.py` answers whether the forge enforces a pull-request rule
    (one approving review that a later push cannot keep, no force-push, no deletion) on the
    configuration branch, read
    from `rules/branches/<b>`, cached per command; it cannot see bypass actors. `tip.py`
    exports the fetched, reviewed tip to a private directory for a guarded program to run;
    `degraded.py` is what an unprotected branch's workflows, strategies and `profiles.yaml`
    degrade to; a file that is not where a reader looks is never "no configuration" by itself:
    `ConfigSpace.checked_out` false (a fresh clone, CI) means read the fetched tip, and
    `require_whole_clone` refuses in a `repo` clone that may be a quiet one lacking `fr-config`;
    `change.py` opens the pull request for every change after creation
    (`fr-config-change/<kind>-<hash>`); `migrate.py` is the moved-kinds table and the
    cross-space move (configuration branch first, then the product). Before fr 9.2 the old
    settings copy is brought in step only by `fr settings sync` (preview, `--yes --expect <tip>`).
    **The transition ends in fr 9.2** (2026-11-28 spec `s1-followups`): `fr.config.transition`'s
    `refusing()` (fr at or above 9.2, or `FR_OLD_PATHS=refuse`) makes readers refuse an old
    path (naming `fr migrate artifacts --yes`), a per-kind `FR_SHIPPED_*_DIR` (naming
    `FR_SHIPPED_DEFAULTS_DIR`) and an old-only switch; fr stops writing the old settings copy
    and `fr settings sync` exits 2; the movers (`fr.config.movers`: `migrate artifacts`,
    `repair`, `repos sync`, `settings init --quiet`) still read the old forms. The shell
    library, `marker.ts` and `validate-plans.sh` decide the end from their own release
    (`FR_REFUSE_FROM`, `REFUSE_FROM`, `FR_OLD_PATHS_ENDED`), `tests/unit/test_transition_gate.py`
    keeping the three `9.2`s equal. A test of transition behaviour states its side
    (`s1_open`; `pytest --fr-ended` runs the suite past the gate; scenarios force it with
    `FR_OLD_PATHS=refuse`), and only `tests/unit/test_shipped_defaults_resolve.py` and the two
    scenarios `config-homes.sh` and `s1-followups.sh` may set a per-kind variable
    (`tests/unit/test_tripwire_shipped_env.py`; every other test uses `FR_SHIPPED_DEFAULTS_DIR`,
    see `tests/unit/shipped_env.py`). The dormant transition code is removed once a 9.2 final
    has shipped (owed entry `s1-remove-transition-code` in the spec journal).
    **The configuration app** (2026-12-09 spec `quiet-cutover` R21-R23): when a repo's default branch
    holds `.github/workflows/fr-config-change.yml` and the variable `FR_CONFIG_APP_ID` is set
    (`fr.config.app.app_available`), `change.open_change` pushes `fr-config-proposal/<kind>-<hash>`
    and dispatches the workflow with the branch and its commit (`Proposed`); the workflow
    (`scripts/workflows/fr-config-change.yml`, byte-equal to `.github/workflows/`, pinned by
    `tests/unit/test_config_app_workflow.py`) copies that commit's tree as the app and runs nothing
    from the proposal. The job names the environment `fr-config-app` (branch policy: the default
    branch only, no admin bypass), whose secret `FR_CONFIG_APP_KEY` is the app's key, so no other
    branch's workflow can read it; whoever can change the default branch's workflows, or a repo
    admin, still can. Without the app fr opens the PR itself. `scripts/setup-config-app.sh`
    makes the environment, stores the key from `--key`, and refuses the app's steps on a repo
    whose default branch requires a review without `--accept-single-approver` (its ruleset step
    still runs). Operator doc: `docs/merge-protection.md`.
    Operator-facing: `docs/explainers/fr-isolation.md`.
  - **`fr/docs`** (2026-11-11 spec, `docs-currency`) — pages must keep up with the code
    they cover. `.fr/docs.yaml` names the page globs (`pages:`, incl. `docs/explainers/*.md`,
    `docs/*.md`, `docs/reference/*.md`) and `must_cover:` (every skill needs a page);
    each page's front matter carries `covers:` globs (a page's own `reviewed: <ISO date>
    <note>` line is optional, and this repo's pages carry none, tripwire
    `test_tripwire_explainers_fresh.py`). A page that is still true is stamped in a file of
    the PR's own, `.docs-reviews/<branch-slug>.yaml` (a name the directory does not hold yet;
    keys `reviewed` and `pages`; product content under every placement, not installable),
    spec `2026-12-batch-reviewed-note-conflicts`. `stamps.py` (the strict file shape, which
    stamps a change adds, a mix of deleted and added files, a page's latest stamp),
    `load.py` (config, tracked files, base resolution, the stamp files at the merge base
    and HEAD in one `ls-tree` each, then one `cat-file` for all sizes and one for all texts;
    a file over 256 KiB is a `bad-stamp`, never read), `model.py` (`parse_page`),
    `globs.py`, `check.py` (a covered path changed and its page was neither edited nor
    newly stamped; `bad-stamp`, and with `one_change` a new stamp for no page and
    `mixed-stamps`), `gate.py`
    (`evaluate`, the one evaluation shared by `fr docs check|status`
    (`commands/docs_cmd.py`, read-only, so `docs` is in `READ_ONLY_COMMANDS`) and
    `deliver`'s derived `docs` witness) and `render.py`. Pages are Markdown sources only;
    `scripts/build-site.py` renders them to the site with the pinned blog-craft renderer
    (`.github/blog-craft.ref`; CI `site-build`, deploy `pages.yml`). Author doc:
    `docs/docs-currency.md`; the rule consumer repos get: `plugins/super-fr/rules/docs-currency.md`.
  - **`fr/lenses`** (2026-11-12 spec, `review-lenses`) — the angles a feature is reviewed from.
    `model.py` (closed-world `Lens`, `LensConfig`, `PathRule`; `LensError`), `resolve.py`
    (`shipped_lens_dir`, `effective_lenses`: shipped not disabled, replacements applied, plus the
    repo's own from `.fr/lenses.yaml`; `review_lenses`: what a feature is reviewed under, where a
    lens of the default branch keeps the default branch's text) and `check.py` (`check_config`). Shipped manifests are
    `plugins/super-fr/defaults/lenses/*.yaml` (NOT mirrored to OpenCode/Hermes, like verifications;
    the one defaults tree, see "Shipped defaults" below). A repo has no lens directory:
    `.fr/lenses.yaml` is its only lens override. `rules.py` (path rules in force:
    the default branch's `require:` together with the branch's, read like `.fr/ci.yaml`) and
    `accumulate.py` (`lens_set`, the ONE definition of a feature's lens set: `lens` entries in
    the run's spec and plan journals plus rule-required lenses for the files
    `fr.proportionality.feature_diff` names; fail-closed: a rule-required lens that is not
    effective, or a remote whose default branch or merge-base cannot be read, is a `LensError`), and
    `review.py` (the `review-lens` block parser, `lens_review_rule`, the lens finding-id grammar
    and the `lens_review` brief key). `reset.py` (`reset_config`, pure: drop one repo definition
    of a shipped lens, every other key kept in order, re-rendered as YAML). Five lenses ship:
    `security`, `tests`, `errors`, `simplicity`, `docs-accuracy` (spec
    `2026-12-docs-placement-accuracy` R10). The PR body's `## Review lenses` section is
    `fr/record/pr_body.py`'s `_review_lenses` (not a required section). CLI: `fr lenses
    list|show|check|status|reset` (`commands/lenses_cmd.py`). `lenses` stays in
    `READ_ONLY_COMMANDS`: it writes no artifact, and `reset` (R11) writes configuration only,
    `.fr/lenses.yaml` in the checkout under `repo`, or, under quiet and stealth, a
    configuration-change pull request built from the fetched configuration branch
    (`fr.config.migrate.writer_for`). Operator page: `docs/review-lenses.md`.
  - **`fr/stations`** (2026-12 spec, `batch-station-bindings`) — who staffs a repo's stations
    on a host. `model.py` (closed-world `StationsFile`, `HostFile`, `RunnerFacts`), `reach.py`
    (a profile's `reach:` form), `resolve.py` (the shipped five with `.fr/stations.yaml` over
    them, read through `fr.config.degraded.usable_text`; `~/.config/fr/hosts.yaml`) and
    `check.py` (pure). CLI: `fr hosts check` (`commands/hosts_cmd.py`, the fourth `fr_dispatch`
    soft point). Operator page: `docs/stations.md`.
  - **Cloud triage** (2026-10-07 spec, `cloud-triage`) — the wave driver and its
    workers in Claude Code cloud sessions. `fr.forgeapi` resolves the one host
    setting `forge.api: rest | graphql` (`FR_FORGE_API`, else `~/.config/fr/forge.yaml`,
    else `graphql`); under `rest`, `fr/real_ghrestclient.py` (`RealGhRestClient`) is
    the GitHub client, REST routes only, because the cloud proxy refuses GraphQL.
    `fr/triage/state_ref.py` keeps a scope's durable state on the orphan branch
    `refs/heads/fr-triage/<scope-id>` (the cloud git proxy writes only `refs/heads/*`;
    fetch before read, reading the legacy `refs/fr/triage/<scope-id>` when the branch is
    absent; compare-and-swap push after every change, a push the remote refuses only a
    warning after a command's own work); `privacy.py` is the guard (`leak_risk`) that refuses a private repo's
    issue in a scope whose state repo is public, and every push; `lease.py` the one
    driver per scope; `driver.py` the driver adapter (`host` | `cloud`: runner,
    refusals, `post_merge`), `fr triage drive pass|record` its cloud entry;
    `drift.py` the pure version-drift planner (re-homes, the driver's self-update).
    `fr.cloud` (`fr cloud doctor|setup-script`) checks a cloud session's prerequisites
    and appends one remedy block to the failures they explain, only when
    `CLAUDE_CODE_REMOTE=true`. `fr.agents` + `fr/artifacts/agents_kind.py` are the
    `agents` artifact kind: `.claude/agents/fr-{spec-reviewer,phase-executor}.md`
    rendered from the wheel copy (`scripts/sync-agents-data.py`, tripwire
    `test_tripwire_agents_data.py`, whose sha pin makes an agent edit move the kind's
    version) by `fr init agents`. Operator doc: `docs/cloud-setup.md`.
  - **`fr/ops`** (2026-10-22 spec, `fr-ops`) — a plan's manual operations as typed,
    checkable, runnable records. `model.py` (`Op`, strict; `LegacyOp`, the
    `# manual-operation` step-block reader), `load.py` (`ops.yaml` plus step blocks plus
    the `.fr/ops.yaml` runbook; `plan_has_ops`, which `fr.verification.exit` reads to add
    `ops-pre` and `ops-post` to a run's gates by the ops' phase), `engine.py` (`status`/`order` over an injected runner),
    `apply.py`, `attest.py`, `evidence.py` (`op` plan-journal entries, `recorded_close`),
    `trust.py` (R19: the operator's grant, OUTSIDE the repo), `probe.py`/`mask.py`
    (minimal-env, bounded probes; every reason sanitised), `profile.py` (`ops: true`
    profiles), `helpers.py` (`seal`/`secret`/`clip`/`scratch`), `holds.py` (what still
    holds an ops gate, by recorded evidence) and `gate.py`, the DevOps stage's
    sequencer: eight stages as data over host/workspace/forge/prompt ports, its state
    host-side (`HostGateState`); the ops workspace is PR-controlled, so an op closes
    there only by its live status, and what a PR head the host state knows carries closes
    nothing. Under `repo` an op record or a pre-merge row's walk counts only when
    `own_records.py` noted it, in the clone's git directory, as made by `fr ops` on the ops
    branch. Every `apply`/`attest`/`prove`/`trust`
    record is committed by the command that writes it (`record_commit.py`; never a journal that
    was already dirty; under quiet a post-merge record is pushed), and the gate commits what is
    left on the host before an op, before its rebase and on a stop (`keep_partial`). Under quiet and stealth its writes go
    through `placement_writes.py` (evidence and the close-out on the placement branch), and
    `product_pr.py` (spec `2026-12-03-metadata-off-product-branch` R8a) pushes the ops branch
    as a code PR at stage 8, before the close-out, only when the ops committed product files
    the default branch lacks. `publish.py` (spec `2026-12-batch-premerge-ops-coverage`
    R17-R20) is `fr ops publish --run <id>`: a delivered run's changed ops reach its open PR
    through `publish_obligations` and `sync_exit_labels`, with no new delivery. It checks
    everything before its first write and never adds a pass. The obligations marker goes first
    (a new digest voids the old pass at once), then the `ops-pre` hold, then a stale pass comes
    off; a failed write says how the PR reads now. A schema-1 run has no marker, so it reads as
    passed until its pass is off. What the pass left open is read by the gate's own reader
    (`fr.ops.gate.recorded_open`), under `repo` on the ops branch, on the PR's live head and only
    where this host's gate state records the unit at the head the pass marker names.
    CLI:
    `fr ops {status,apply,attest,prove,trust,seal,secret,clip,scratch,stub,publish,gate}`
    (`commands/ops_cmd.py`, `commands/ops_gate_cmd.py`); the whole group is gated by the
    artifact trigger. Every `python -m fr` fr starts runs with `-P` (no cwd on sys.path). Driver skill:
    `fr-devops-gate`; author doc: `docs/ops.md`.
- `fr-dispatch` — runner-agnostic protocol/tick framework. Runners register
  via the `fr.runners` entry-point group, not by editing this package.
  `work_item.py` (`WorkItem`, the `item_id`/`parent_id` identity grammar)
  and `item_graph.py` (`build_items` — the one item builder for all three
  decomposition units, `run`/`phase`/`spec`) are the dispatch-cutover core;
  `reachability.py` is the item-level gate wrapping `fr.workflow.reachability`.
- `fr-cncd` — the `cncd` runner adapter (entry point `fr.runners: cncd`),
  a thin HTTP client implementing that protocol; it takes `phase` items. It
  predates its own README/CLAUDE mentions — don't assume tables in `README.md` are exhaustive; check `packages/*/pyproject.toml`
  and `plugins/super-fr/skills/` against prose before trusting a list.
- `fr-herdr` — the `herdr` runner (entry point `fr.runners: herdr`),
  managed OpenCode lifecycle/restart adapter as well as Claude resume. Host-local
  descriptors/locks live in `fr_herdr.managed`, safe input in `fr_herdr.opencode`.
  Operator notes: `docs/herdr-control-sessions.md`, `packages/fr-herdr/README.md`.
  `fr_herdr._app` is the one `herdr-app` seam (only `ls` and `do tab.rename`); tests never
  reach the real window (`tests/conftest.py` points `_app.PROGRAM` nowhere). A live walk
  against real hc and Herdr (`tests/scenarios/herdr-visible-live.sh`) starts its own core and
  window and refuses the operator's.
  Optional `SessionReplacer` supports in-place Claude/OpenCode and model-only
  fresh replacement. Pending checkpoints exclude restart until explicit repair;
   installed synthetic scenarios are not evidence of the operator-owned live walk.
   Explicit absent-source `batch replace --recover` uses `fr_herdr.recovery` and
   global pane/tab/agent joins, pre-allocation server/item/source-keyed intent,
   a new herdr pane and observed session identity. Repair never allocates or sends
   input. Recovery HOLD overrides conflict/unfinished continuation on reconstruction
   and managed restart; the disposable actual-client walk is post-merge Tester.
  It was the first to take `unit="run"` work: `fr triage batch dispatch` builds it
  through `fr_dispatch.registry.load_runner`'s `from_env()` and it opens a
  herdr tab, starts the harness on the batch's model and submits the brief.
  It never imports `fr.triage`, and `fr` never imports it
  (`test_import_direction.py`); `fr_dispatch.testing` holds the reusable
  run-unit contract it passes.
- `fr-claude-cloud` — the `claude-cloud` runner (entry point `fr.runners:
  claude-cloud`): a mailbox, not a backend. Every session action becomes a request
  in the scope's state (`requests.yaml`, `sessions.yaml`) that the cloud driver's
  agent executes with its session tools and records back (`fr triage drive record`);
  re-homing is its restart. Like `fr-herdr`, it never imports `fr.triage`.
- `fr-harness-core` and `fr-omp-extension` — the TypeScript/Bun packages behind the
  OpenCode and omp ports (spec `2026-12-15-omp-harness`). `fr-harness-core` holds the
  harness-neutral decisions (shell, edit, push, pin, sentinel, status text) that both
  adapters call; `fr-omp-extension` is the omp extension, an `export default` factory
  registering `tool_call`, `user_bash`, `session_*`, `before_agent_start` and
  `before_subagent_spawn` handlers, built by `scripts/build-ts.sh omp` into the one committed
  bundle `plugins/super-fr/hooks/pre/fr-omp.js` that `install.sh` hands to omp as part of the
  plugin. Operator page: `docs/omp.md`. Like the next package, neither is in the uv workspace.
- `fr-opencode-plugin` — **the one non-Python package**: TypeScript/Bun, an
  OpenCode **2.x** plugin definition (`export default { id, setup }`; 1.x is not
  supported) porting the Claude Code hooks: the edit gate and the whole-line
  shell gate (`fr-isolation-guard`) on `execute.before`, the merged-PR push
  guard, the pipeline sentinel, session bind/unbind, the acceptance nag, the
  idle nudge, the `fr` binary pin, the child-session claim, and a TUI status
  line (`src/tui/`). Each ported hook carries a `// super-fr-parity:` marker
  `fr harness parity` reads. `install.sh` delivers it as ONE plugin directory
  (`scripts/deliver-opencode-plugin.sh`). Excluded from the uv workspace
  (`pyproject.toml`'s `[tool.uv.workspace].exclude`) and has its own
  `package.json`/version, so `uv run pytest` does not cover it — but it IS
  wired into CI, as the `opencode-plugin-test` job (`bun test`). Run that
  locally inside `packages/fr-opencode-plugin/` if you touch it.

`plugins/super-fr` and `plugins/super-fr-dispatch` are the Claude Code plugin
manifests (skills + rules + hooks) built from those packages.

## fr-goal's boundary

The spec is the contract: nothing after brainstorm reads the raw input, and a
requirement the spec does not state is a spec defect, fixed in the spec.
(spec `2026-09-29-spec-is-the-contract-design.md`)

## Dev commands

```bash
uv sync                                             # install workspace deps
uv run pytest -q --no-cov -n auto                   # parallel (pytest-xdist), scenario tier deselected: advisory, not deliver evidence
uv run pytest -m "" -q --no-cov -n auto             # the whole suite, scenarios included (the full local run)
uv run pytest --fr-scope -n 2 -q --no-cov           # fast advisory tier: what this branch's changes reach, plus the smoke set
uv run pytest tests/unit/test_foo.py::test_bar -q   # single test
uv run ruff check packages/ tests/                  # lint
uv run ruff format packages/ tests/                 # format (no --check: writes)
uv run mypy packages/fr/src packages/fr-dispatch/src packages/fr-cncd/src packages/fr-herdr/src packages/fr-claude-cloud/src
uv run --no-project python scripts/bump-version.py --check   # version lockstep
uv run pytest -m "" -n auto --no-cov --store-durations   # refresh .test_durations (every test, scenarios included)
```

The `test` job in CI is sharded 10 ways with pytest-split, and every shard of a run
splits by the one timing file its `plan` job chose (spec `2026-12-batch-ci-reliability`
R1-R5). A queue run's `split-check`, once its check passed, seals the shards'
measurements with `scripts/shard_timings.py seal` and uploads them as `suite-timings`.
One job, `store-timings`, stores a sealed file in main's cache (key
`suite-timings-v1-<run>-<attempt>`) when it is valid, from the run it must come from, and
newer than the stored one, which must be known: a restore that matched nothing stores only
once main's cache listing confirms none is there, since the cache action reports a fault
as a miss. `accept` says "accepted, to be stored"; the save swallows its own failure, so a
last step lists the key in main's caches and says "stored" or warns "not stored". On a
landing on `main` it stores the trusted queue run's file; on a full
push to `main`, that run's own. Its steps continue on error, and `ci-ok` passes a failed or
cancelled `store-timings` in those two lanes, naming it, so storing never turns a run red.
`plan` takes the newest valid stored file, else the committed
`.test_durations`, and its notice and job summary name the source, the measuring run, the
commit and the age. A shard uploads its `durations-shard-<n>` only when it succeeded: one
cut off by the time limit would upload its untouched copy of the plan. Refresh the
committed file with the command above after a test file grows or shrinks a lot — a stale
file only makes the shards less balanced, never wrong; the CI time-budget watcher is what
notices when the imbalance starts to cost real wall clock. On a host too loaded to run
the whole suite, merge a green queue run's shard files instead
(`scripts/split_check.py merge -o .test_durations <the shards' shard-durations.json
files>`).

**Tiers** (spec `2026-11-19-local-suite-cost` R5–R8). `pyproject.toml`'s `addopts`
carries `-m "not scenario"`: the `scenario` marker (every test of
`tests/integration/test_install_sh.py`, every test of
`tests/integration/test_scenarios.py` but its cheap
`test_every_scenario_script_has_a_test_here` tripwire, the slow drift test of
`tests/unit/test_ops_pre_unit_quiet.py`, the slow publish tests of
`tests/unit/test_ops_publish.py` and `tests/unit/test_ops_publish_quiet.py`, and the rarer
routes of `tests/unit/test_ops_moved_head.py`) is deselected from a plain
local run. `-m ""` runs the whole suite. CI's `collect` and `test` jobs replace
`addopts`, so they run every test;
`tests/unit/test_scenario_tier_commands.py` pins each command line. `--fr-scope
[<base>]` (`tests/fr_scope.py`, wired from `tests/conftest.py`) is the fast tier: the
test files changed since the merge-base with `<base>` (default: the remote default
ref), those whose imports reach a changed module directly or through `tests/`
helpers, everything under a changed `conftest.py`, those whose source names a changed
non-Python file's name (an agent, a skill, YAML, a script), and the `smoke` set
(`tests/unit/test_smoke_cli.py`, one CLI round trip per top-level command); never the
`scenario` tier. Every `own_artifacts` test (one that reads this checkout's own files;
`tests/unit/test_tripwire_own_artifacts.py` keeps the mark on every module that resolves the
root) is selected too when a changed path lies under `docs/`, `.fr/`, `.changes/` or `.docs-reviews/`, or is a
root-level `*.md` or `.test_durations`. It is not sound: a test that starts `fr` as a subprocess is invisible
to the import graph. Any session that is not the whole configured suite (`--fr-scope`,
a non-empty `-m` or `-k`, explicit paths or a run from a subdirectory, `--lf`, `--sw`,
`--ignore`, `--ignore-glob`, `--deselect`, `-x`/`--maxfail`, `-o testpaths=`,
`--collect-only`, so also the plain default run) prints `fr-scope: advisory because
<reasons>` and then `fr-scope: advisory — not deliver evidence`, each on a line of its
own, and fr refuses a `tests` log holding the second line at `deliver` and at a phase
unit. A brief whose `fast_tier` needs a `{base}` git cannot name is refused, never blank. **This repo declares
`tests: ci`** in `.fr/ci.yaml`, and names its fast tier there as `fast_tier` (its
placeholders are `{base}`, and `{cpus}` behind `fr hosts run --cpus`, which the brief keeps
for `fr hosts run` to fill in; fr ships no fast tier, so a repo without the key gets
`tests: {mode: ci}` alone). The `deliver` and phase executor briefs carry
`tests: {mode: ci, fast_tier: ...}`; an executor runs the fast tier last instead of
the full suite, and `deliver` uses `tests: ci` (a local `-m ""` log stays accepted).
`tests: ci` needs valid `gate_checks` in the same file. **Queue-verified delivery** (spec
`2026-12-batch-queue-delivery-evidence`): on a batch branch whose repo the forge holds to the
wave queue's proof (strict gate rulesets, a force-push block, empty bypass lists, a `queue:`
block that runs CI on combinations and lands by push; `fr.queue_enforcement`), `tests: ci`
proves the head against the base its CI tested, read from the `fr-tested-merge` notice that
`ci-ok` prints (`scripts/ci_lane.py record`), so a `main` that only moved forward refuses
nothing; everywhere else the current-base rule stands. Merge `main` into a PR only for a
named blocker (a conflict, an upstream fix it needs, an integration failure that needs a
change in it), never because it is behind; a proof the current-base rule refuses because
`main` moved is renewed with a full-suite log (`tests: ci` needs a newer pull-request run that
also reports the new base, which GitHub may not give after a push). `--fr-scope` also names,
on one line, the changed paths no test reaches beyond the smoke set, and on another the
test files `ast` could not parse. A file that is neither selected nor names a marker the
tier keeps is not collected at all, and a change to fr's own run artifacts (a plan's
`_meta.yaml`, a cursor) selects nothing by its file name.
**The fast tier is bounded** (gh#1940): a branch touching widely imported modules reaches
most of the suite, so `fast_tier` adds `--fr-scope-budget 120` (keep the nearest selected
files that fit 120 s of CI time, priced from `.test_durations`: changed test files always,
then importers named for the changed module, other direct importers, the rest) and
`--fr-scope-deadline 240` (nearest first; a test not started 240 s after the session began
is skipped). Each prints one line naming how much it left to CI, which runs everything,
and the budget's line names the cut files nearest the change. The light lane's `--fr-scope`
takes neither flag; it does share the collection filter, the run-artifact rule and the
summary lines, which now print under `-n` too. A stale `.test_durations` misprices the budget:
refresh it as above. Measured 2026-12-08 on the operator's host (12 cores, load 21–33, a
second fr-goal run's suite and a Time Machine backup running): the tier over 44 widely
imported changed modules took 4 min 18 s, 1,561 tests run and 22 left by the deadline. The
same work cost ~7x its CI seconds there, mostly kernel time. Every pytest deletes, at exit,
its temp root's old unlocked `pytest-<n>` dirs, so `tests/conftest.py` gives a session its
checkout's own root (`$TMPDIR/fr-suite-<hash>`, used only when private to the user; the
next session deletes the root of a checkout that no longer exists) and a pytest a test
starts one inside the session's: on the host's shared root one inner pytest spent ~30
minutes deleting other sessions' gigabytes.
**CI lanes** (spec `2026-11-24-ci-economy` R1, R5, R15–R17; five lanes since
`2026-11-29-run-state-ci-cost` R3, R23 and `2026-12-09-quiet-cutover` R26). `ci.yml`'s first job,
`classify`, picks one lane per run through `scripts/ci_lane.py`, and `ci-ok` (always run,
never skipped) asks `ci_lane.py verdict` whether the jobs did what the lane asks. The
**light** lane is a pull request that changes nothing installable, nothing under `tests/`
and nothing under `.github/`: its `scoped-tests` job runs `--fr-scope` against the base
instead of `plan`, `collect`, the shards, `split-check` and `coverage`. The **landed** lane
is a push to `main` whose sha already passed this workflow on an `fr-queue/**` push: only
`validate-artifacts` and `ci-ok` run again, and `ci-ok` names the run it trusts;
`store-timings` stores that run's sealed shard timings in main's cache.
The **deferred** lane is a same-repo draft PR without `.fr/ci.yaml`'s `request_label`
(`ci:run` here; `classify` reads the draft flag and labels live from the forge): only
`classify`, `defer` (the one PR-run job with a write scope, `actions: write`, which
force-cancels its own run and checks nothing out) and `ci-ok` start, and `ci-ok` ends
cancelled or unreported, never passed. fr lifts it with `fr.ci_request.request_ci` (adds
the label, which it reads at the default branch, or under quiet at `fr-config`'s fetched tip
and writes only while that branch is protected, and refuses when it is one of fr's own,
then re-runs the cancelled run of `ci.yml`'s `pull_request` event, since `ci.yml` does not
take `labeled`; `classify` reads the label from the checkout, so a branch whose label the
default branch does not declare is refused with the fix, never re-run) from `fr push` at
`deliver` (label only when the push moves the head), `fr pr create`, the debt sweep, the
CI witness, `fr pr settle` and `fr pr request-ci`. Label names compare case-insensitively. The **reused** lane is a PR run whose head sha and full
merge tree equal those of an earlier green `full`/`light` run of the same PR (its `ci-ok`
recorded a `notice` annotation `<lane> <code tree> <merge tree>`), with no newer red run
on those inputs: only `classify` and `ci-ok` run, and `ci-ok` names the run it reuses. The
bookkeeping lane and the `artifact-tests` job are gone (R26): a repo's artifacts are off
`main` under quiet, so a push that changes only records changes no path of the PR. A test
that reads this repo's own artifacts or `.fr/` configuration takes the `own_artifact_root`
or `own_config_root` fixture (`tests/own_roots.py`): the checkout under `repo`, `origin/fr`
and `origin/fr-config` under quiet, and a failure naming the fetch when the ref is absent;
`tests/unit/test_tripwire_own_artifacts.py` fails a marked module that skips on a missing
artifact path. `scripts/ci_lane.py` and `scripts/build-site.py` read `.fr/ci.yaml` and
`.fr/docs.yaml` with `git show origin/fr-config:.fr/<file>` when that branch's switch says
quiet (R25), as data, never the checkout's own copy. Everything
else is **full**. A newer push to a pull request cancels its older run.

**The CI time-budget watcher** (`.github/workflows/ci-budget.yml` +
`scripts/ci_budget.py`, spec `2026-09-26-ci-time-budget-design.md`) files (and
auto-closes) one GitHub Issue per watched workflow file whenever it takes
longer than its budget — 240s by default. `.github/ci-budget.yaml` holds the
default and any per-file `budget_seconds`/`exclude` override. **Adding a new
`.github/workflows/*.yml` file fails CI** (`tests/unit/test_ci_budget.py`'s
watch-list tripwire) until it is either named in `ci-budget.yml`'s
`on.workflow_run.workflows` (by its own `name:`, not its filename) or given
`exclude: true` in `.github/ci-budget.yaml`.

Measured 2026-11-19 from CI run 44544149927 (this repo's PR #1559 after the suite-cost
work, the py3.14 leg's seven shards, every test, when CI ran two legs, 3.11 and 3.14): 16,989
tests, 4,157 worker-seconds (the py3.11 leg: 4,180). CI now runs one leg, on 3.14 (#1589). Of the 16,989, the `scenario` tier is 144 tests and 870
worker-seconds; each shard job took 2 min 50 s to 4 min 37 s, and the whole CI run
5 min 18 s of wall clock. The previous file (2026-11-15, 15,182 tests, 18,855
worker-seconds) was measured on another machine, so the two totals do not compare. A
local whole-suite wall clock was not measured: on a host other sessions load it takes
hours, which is why CI is the suite evidence.
A test that passes serially but fails under `-n auto` is order-dependent or
wall-clock-tight, not an xdist bug: reset process-global state in an autouse
fixture in `tests/conftest.py` (see `_fresh_forge_policy_cache`) rather than
pinning tests to one worker.

Outside CI, `-n auto` asks for only the workers the host's load leaves free (never
fewer than 2; the header line says how many), because parallel sessions each
running a full suite once drove a 16-thread host to load ~800 (gh#1225).
`FR_PYTEST_WORKERS=<n>` sets the count `-n auto` asks for, in CI too; `tests/conftest.py`
holds the rule. Outside CI every run with `-n`, a number too, then reserves its CPUs from
the host's budget (`docs/host-capacity.md`) and starts only as many as it was granted, which can be 1;
xdist's `--tx` without `-n` reserves nothing. Behind `fr hosts run` the wrapper has already
put a number in place of `auto`, so `FR_PYTEST_WORKERS` changes nothing there: cap the run
with `fr hosts run --cpus <n> --`. A run may wait first (`FR_COMPUTE_WAIT` seconds, else
30 minutes) and exits 75 when the wait runs out. The `CI=true` that omp sets on your own host
is not CI here; a provider's marker is.

No local pre-commit hook — `.github/workflows/ci.yml` (`classify`, `defer`, `lint`, `typecheck`,
`plan`, `collect`, `test` (sharded x10), `split-check`, `coverage`, `scoped-tests`,
`validate-artifacts`, `opencode-plugin-test`, `version-sync`, `change-fragment`,
`docs-check`, `site-build`, `store-timings`, `ci-ok` jobs) is the single source of truth for the
gate; if this file and `ci.yml` ever disagree, trust `ci.yml` and fix this
file. Run `ruff format` then `pytest` yourself before pushing — CI is slow to
fail-loud.

**Tests run past S1's transition gate.** fr is past 9.2, so an unmarked test runs on the
ended side with or without `--fr-ended`. Every CI pytest that runs tests (the shards,
`scoped-tests`, `opencode-plugin-test`) and `.fr/ci.yaml`'s `fast_tier` still pass the flag
(`tests/conftest.py` `_s1_transition_side`); `test_ci_lanes_workflow.py` pins it.
A fixture writes the new paths (`.fr/workflows/`, `.fr/profiles.yaml` at
`schema_version: 3`, `fr-config:.fr/settings.yaml`, a stealth `<branch>-config`); only a
test of the transition itself writes an old one, marked `s1_open` (or
`s1_open_subprocess`). The flag is redundant now (gh#1796 removes it).

Inside an fr-isolation worktree, always `uv run fr ...`, never bare `fr` —
the PATH `fr` is whatever was last installed globally (the base clone's
install) and can be older than the worktree's own artifacts. The models are
`extra="forbid"`, so an older global `fr` refuses a cursor a newer one wrote
(`extra inputs are not permitted`) after any bump that changes an artifact's
shape — `uv run fr` from the worktree always matches the
code you are testing.

PATH order does not choose `fr` in a harness shell either (gh#746): the
shell tool's `zsh -c` re-reads `~/.zshenv`, which can rebuild PATH, while
hooks and the OpenCode plugin spawn `fr` with no shell. So the integrations
pin the `fr` they resolved as `FR_HARNESS_FR` (`fr-binary-pin.sh` /
`fr-opencode-plugin`'s `pin.ts`; identity = `fr --identity`, version AND
package dir), and `fr/binary_identity.py` refuses at CLI entry when a
PATH-reached `fr` disagrees. A venv `fr` — the `uv run fr` above — only warns,
so that warning in a worktree is expected. `FR_SKIP_IDENTITY=1` bypasses;
`tests/conftest.py` drops the pin so the suite does not inherit yours. A live
verification that needs a branch's `fr` names it explicitly (`uv run
--project <worktree> fr`), never "first on PATH".

## Skills/rules: canonical source vs. generated mirrors

Never hand-edit a generated file — the sync scripts overwrite it and a CI
tripwire will catch drift anyway:

- Canonical: `plugins/super-fr/skills/<name>/SKILL.md`,
  `plugins/super-fr/rules/*.md` (currently `docs-currency.md`,
  `fr-isolation-required.md`, `fr-plan-override.md`, `fr-worktree-override.md`,
  `no-claude-p-batch.md`), plus the FOUR
  repo-local-only rules with no plugin counterpart —
  `.claude/rules/acceptance-matrix.md`, `.claude/rules/artifact-versioning.md`,
  `.claude/rules/explainers-currency.md` and
  `.claude/rules/third-party-privacy.md` (still *sources*, edit them
  directly; the list lives in `sync-opencode.py`'s `REPO_LOCAL_ONLY_RULES`).
- Generated: `.opencode/skills/<name>/SKILL.md`, `.opencode/instructions/*.md`,
  **and** the per-tier subagent files
  `.opencode/agent/<name>{,-mechanical,-standard,-hard}.md` generated from
  `plugins/super-fr/agents/`. After editing a canonical skill/rule/agent, run
  `scripts/sync-opencode.py` (no flag writes; `--check` verifies) and commit the
  regenerated mirror. THREE guards, three surfaces —
  `test_tripwire_opencode_skills_sync.py`,
  `test_tripwire_opencode_instructions_sync.py` and
  `test_opencode_agent_mirror.py`: the skills tripwire does NOT cover the agent
  files, so an agent-only edit can leave a green skills guard and a red mirror.
- Generated: the skills and CLI tables in `README.md` and the command tree in
  `docs/reference/cli.md`, between `<!-- generated:NAME -->` markers —
  `scripts/sync-readme.py` (no flag writes, `--check` verifies; guard:
  `test_tripwire_readme_sync.py`, which also fails a README over 200 lines). Skill
  descriptions and `fr` help lines are the source; edit those, never the table.
- Generated: `packages/fr/src/fr/agents/*.md` (the `fr` wheel's copy) **and** this
  repo's `.claude/agents/fr-*.md` (its own `agents` artifact, spec
  `2026-10-07-cloud-triage-design` §H). After editing
  `plugins/super-fr/agents/fr-*.md`: run `scripts/sync-agents-data.py`, move the
  `agents` kind's `current_version` in `fr/artifacts/registry.py`, update
  `fr.agents.CANONICAL_SHA256` and `PINNED_AT_VERSION`, register the hop's
  `fr.artifacts.agents_kind.rerender_migration` into `MIGRATIONS`, run
  `uv run fr migrate artifacts --yes` (re-renders `.claude/agents/`), plus
  `scripts/sync-opencode.py` for the OpenCode agent mirror.
  `test_tripwire_agents_data.py` is the guard.
- Generated, and easy to forget: `.hermes/skills/fr/<name>/SKILL.md` **and**
  `.hermes/SOUL.d/super-fr-rules.md`. There are **TWO** mirror generators, not
  one — `scripts/sync-hermes.py` is the second sync, guarded by
  `test_tripwire_hermes_skills_sync.py`. Editing a canonical skill and running
  only `sync-opencode.py` leaves that tripwire red while both OpenCode guards
  stay green; run BOTH after any skill edit.
- `.claude/rules/fr-isolation-required.md` is the one exception: a
  **manually maintained**, deliberately condensed repo mirror of
  `plugins/super-fr/rules/fr-isolation-required.md`. No script covers it —
  update both by hand if the rule's mechanics change.
- `scripts/install.sh` must copy every canonical skill/rule to consumer
  machines; `test_install_copies_rules.py` / `test_install_copies_opencode_skills.py`
  fail if a shipped file isn't wired in.
- **Shipped defaults are a separate, NOT-mirrored category, with one home**
  (spec `2026-11-19-event-driven-a-la-carte` R15, R16). `plugins/super-fr/defaults/`
  holds `workflows/`, `verifications/`, `lenses/` and `stations/`; none has an OpenCode/Hermes
  copy (`fr run`, `fr verification` and `fr lenses` are CLI surfaces every harness
  drives identically). The wheel copy is `packages/fr/src/fr/defaults/<kind>/`,
  written by `scripts/sync-defaults-data.py` (no flag writes and deletes stale
  copies; `--check` exits 1 on drift) — never hand-edit it.
  `tests/unit/test_tripwire_shipped_defaults.py` is the one guard: the tree holds
  exactly the four kinds, the copy is byte-equal and importlib-reachable, every
  workflow passes `check_workflow`, the four strategies keep their `when`/`driver`,
  the five lenses exist. `fr._shipped` is the one resolver order for every kind:
  repo `.fr/<kind>/<name>.yaml` (workflows and verifications only; under quiet/stealth
  read through `fr.config.degraded`, which falls back to the shipped file),
  `$FR_SHIPPED_DEFAULTS_DIR/<kind>/`, the per-kind `$FR_SHIPPED_{WORKFLOWS,VERIFICATIONS,LENSES}_DIR`
  (before fr 9.2 only, with one notice per process; from 9.2 a set one is refused, naming
  `FR_SHIPPED_DEFAULTS_DIR`), the wheel, the marketplace
  clone's `plugins/super-fr/defaults/<kind>/`. The tree rides install.sh's
  wholesale marketplace rsync (no per-file `cp`, unlike skills/rules — see the
  comment above that rsync in `install.sh`); `test_install_copies_{workflows,verifications,lenses}.py`
  and `test_install_sh.py::TestInstallWorkflows` are its drift guards.

## This repo dogfoods fr-isolation on itself

super-fr is itself fr-enabled — `.devcontainer/dev` + `.devcontainer/admin`
profiles exist, and it is on the quiet placement: its plans are on the `fr` branch, under
`features/<YYYY-MM>/<name>/plans/`. Either one qualifies it. Both the Claude Code PreToolUse hook and
the OpenCode 2 plugin (`.opencode/plugins/fr-isolation-required.ts`, thin
re-export of `packages/fr-opencode-plugin`) block file-writing tools
outside a valid `.fr-isolation` workspace — editing this repo's own source is
not exempt. Escapes, in preference order: enter isolation (`fr isolation up`),
add an operator-managed path to `.fr/isolation-allow`, or set `FR_BASE_OK=1`
for one deliberate base-clone edit. Two docker-less modes now exist alongside
the default devcontainer mode: **host-worktree** (`FR_ISOLATION_TARGET=worktree`,
else `isolation: worktree` in the host's `hosts.yaml`, the one answer being
`fr.isolation.mode.creation_mode` — fr worktree in the host env, no profile) and **external** (a preparer-written
`mode: external` marker fr adopts, validated by container evidence).
`fr.isolation.requires` keeps the landings a branch's checkout must contain in the clone's git
config (`branch.<b>.fr-requires`); `up` in every mode and `fr run start` refuse a checkout that lacks
one, and a branch with no record behaves as before. Full
decision tree in `plugins/super-fr/rules/fr-isolation-required.md`. (On both
harnesses the shell is judged by the bash guard's decision while a pipeline is
live — the OpenCode port judges the `shell` tool's whole command line in
`execute.before`; outside a live pipeline a shell write is not gated.)

## Release / version bumping

**A PR never edits a version. Any PR that changes user-observable plugin
behavior adds a change fragment instead, and `main` assigns the number.** The
installer caches by version, so a change that ships without a release is
stranded on old clients until the number moves next; the fragment is how the
release learns about it. (Spec `2026-09-26-version-bump-churn`: every PR
used to bump the same lines, so every pair of open PRs conflicted.)

A fragment is required if the PR changes any of: `plugins/*/skills/**`,
`packages/*/src/**` (Python), `plugins/super-fr/rules/**`, or
`scripts/install.sh` / `scripts/validate-plans.sh` (skill validation itself is
`tests/unit/test_skill_validation.py`, not a script — don't look for
`validate-skills.sh`, it was deleted). None is needed for `docs/**`,
`tests/**`, `.github/**`, `.docs-reviews/**`, or `README.md`/`CLAUDE.md`/`AGENTS.md` alone. Mixed
PRs need one.

The fragment is one file, `.changes/<branch-slug>.yaml` (`feat/foo` →
`feat-foo.yaml`, so two PRs never share a path), with exactly two keys:

```yaml
bump: minor            # patch | minor | major
summary: one line, as it should read in the release notes
```

`scripts/changes.py` owns the schema; `.changes/README.md` restates it. Under quiet it also
finds a fragment on the `fr` branch in both layouts (spec `2026-12-12-fr-branch-layout` R25): the
old tree's `features/<id>/…` where a PR merged before the conversion left it, else the clean
layout's `features/<YYYY-MM>/<name>/change.yaml` of the feature whose `feature.yaml` names the
PR's `branch` and `fork`, read with the script's own small reader (pinned by
`tests/unit/test_changes_clean_layout.py`). The
PR must **add** a fragment — editing or deleting an existing one does not
count.

**Never run `scripts/bump-version.py` in a PR, and never hand-edit a
version-bearing surface** (the list is `scripts/version_surfaces.py`: member
`pyproject.toml`s, per-plugin `plugin.json`, root `marketplace.json`,
`packages/fr-opencode-plugin/package.json`, and the workspace members'
`uv.lock` entries). The `change-fragment` CI job
(`uv run --no-project python scripts/check-change-fragment.py <base-ref>`) fails a PR that changes one,
fails a PR on a fragment-required path with no added fragment, and prints the
fix either way. `bump-version.py --check` (the `version-sync` job) is
read-only and fine to run anywhere. A hand-written `fr_version` floor
(`>=X.Y.Z,<X.Y.Z` under `packages/*/src`) naming an unreleased version must
name the predicted one: the base version plus this PR's highest fragment bump.

**A release reads the fragment that was reviewed** (spec `2026-12-batch-release-fragment-pin`,
#1971). Under quiet each merged PR is placed on `fr` by the forge's push log, never by a commit
date: `fr.release_fragments.place` puts `frCommit` (the commit just before the merge, no later
than the release's `fr` commit nor the `fr-commit:` of the first release commit that holds the
PR; null when `fr` did not exist) and `frPrevious` (where `fr` stood at the previous merge from
the same head, in the order of the landing commits when both are known) on each record, through `PushLog.before`, and `frPreviousCut` when the log
does not reach the earlier merge (a push in the merge's second is after
it). A PR the forge closed unmerged is dated by its landing commit and marked `landingDated`: it
is read at the `fr-commit:` of the first release commit that holds it only when that commit's
`landed: #12 #13` trailer names it (`release_program.make_commit` writes the facts' `slot`), and
by that date otherwise. The driver places them in `fr.triage.release_facts` (one log,
`RELEASE_PAGE_CAP` = 500 pages); the check before the tag reads the log in
`release_forge.placed_prs` and runs `fr release fragments --from-json FILE` credential-free, so
both use the same code. `changes.load_released` reads at `frCommit` and counts a file only when
its content is not what its path held at `frPrevious`, then takes the old layout's, else the one the history
changed last (`pick`); a PR left with none is named. Facts with no `frCommit` (a
driver one release behind) are read at `fr_sha`, and a line in the answer's `notes` names the
upgrade, which such a driver cannot read; others name each PR left out (`ReleaseRun.say`: the driver
says each once), and the check's issue names both. The check
refuses a tip whose notes hold a summary of no fragment it read (`Expected.unknown_summaries`). An
approval holds the fragment's digest too (the path and content of every file the release could
read, in its pick order; judgements schema 20: `fragment` and `voided_by:
fragment` on a batch's and the queue's `approval`; `fr.triage.approved_fragment.FragmentReader`,
which asks `fr.placement.release_reader`, the pinned copy of `changes.py`'s reader and pick
order, and holds on a file only the release would take; carried as the patch-id reader's `fragments`, None under
`repo` and stealth): a change voids it, an unread one holds it, a first label records only the fragment that
stood when it was added, and a slot is not built when its PR's fragment at the release's `fr`
commit is not the approved one.

**A dependent starts from its prerequisites' landings** (spec
`2026-12-batch-prerequisite-ancestry`). `fr/triage/prerequisites.py` (in
`test_triage_driver_layering.py`'s named list) proves a batch's landings: `prove(batch, batches,
facts, Reads)` asks `dependency_gate` first (the one stage, waiver and `ops-post` rule, typed
obligations included: `StartProof.gate`), then reads each unwaived prerequisite's merged PR
(`merge_commit`, `base_ref`) and checks the fetched default branch holds it, then, on a local
runner, the start (`fr.isolation.requires.start_of`); anything unread is a `Hold`
(`fetch-failed`, `landing-unread`, `other-base`, `not-landed`, `shallow`, `stale-start`,
`start-unread`, `branch-taken`), worded once by `hold_text`, its forge and git text cleaned
(`redact`, `visible`) when the `Hold` is made. Git and file reads catch only `READ_ERRORS`;
the two forge reads (the merged PR's view in `_landing`, `obligations_of`) take any failure as
unread, at those calls alone, typed obligations as `batch.Unread` with the cleaned cause, which
the driver says once per batch and cause; a repository with no clone raises `NoCloneError`. A hold, and a
proposed chosen batch's prerequisite whose typed obligations went unread, goes into
`WaveDriver._hold_again` keyed `batch\0kind\0finding`: `PacingState.holds` counts each one's
planned passes apart from the queue's `retrying`, and the next pass reads its repo while the
count is below `pacing.QUEUE_TRIES`, which `AGAIN` names. `Reads` carries what each caller reads through, its printed scope
options and whether a person runs it (`COMMAND_AGAIN`) or the driver (`AGAIN`); `command_reads`
builds a command's. `pass_gate` is `drive_pass`'s question (held before the cap counts),
`pass_proofs` the driver's snapshot read (`WaveDriver._proofs` over `_proof_clone`, a merged PR's
answer kept for the process and shared with its pages through `DriverVerdicts.landings`),
`ensure_start` the dispatch's record (`requires.drop` of the entries of waived or removed
prerequisites, `forgotten` for a batch with no `after`, `requires.record`) then
branch (`gitseam.Checkout.make_branch`), `continuing` the check of `batch replace`, the idle
restart and the fresh recovery session (origin's default from the clone, `known_default`, or
the steps in words: `check(offline=True)`, no `ls-remote`), `adopt_proof` `batch adopt`'s,
`board_reads.board_proofs` the pages' (no fetch, no `set-head`: a clone with no `origin/HEAD`, or one it
cannot read, is not checked; one view per merged PR per render, a failure too; the page's own
`scope_args` from `BoardReads`, and the typed obligations it read in `BoardReads.lifecycle`, which
the page's snapshot judges by; `queue list` asks none). A gate that waits puts its Batches card in
Waiting with the reason and the dependency as its party (`kanban._card` asks `pass_gate` on the
page's snapshot, as `next_up` does, whether or not the page proved the batch, and for a card its
prerequisite's labels put in Waiting too).
`batch.dependency_state_at(batch, dep, stage, labels=, lifecycle=, moved=)` is the one stage-and-gate rule, waivers included (a waiver older
than `last_moved(dep)` does not count). Judgements schema 21 adds `Batch.waivers`
(`fr triage batch waive`, `commands/triage_waive_cmd.py`). The budgets were not raised: the pass's
checks moved to `prerequisites.py` and `_cloud_preflight` to `triage/cloud_brief.py`.

**A train makes the release** (spec `2026-12-09-gates-and-queue` R35a, R56).
Under `queue.release: train` (needs `land: push`, a `queue.release_program`
argument list and no `version:` block; `release_workflow` and `release_wait_hours` are dropped
on read) each slot of a train ends with the release commit for the PRs up to it, and the landing
moves `main` to the last green slot's release commit; the next slot builds on the slot's merge.
The program is `scripts/release_program.py` here (stdlib only; the checker uses its
version decision and release diff checks). The driver
runs it from a git-less copy of `main`'s tip against a throwaway repository of its own
(`gitseam.seed_sandbox`), with `mirror_env` as its whole environment (no forge token), and reads
the facts for it (tags, the PRs landed since the last final with their labels and what their
runs' published obligations still owe, the `fr` commit; `fr.triage.release_facts`). Which PRs
landed is one rule, held by it and by the checker's `release_forge.landed_prs`: per first-parent
commit after the tag, the PRs the forge says it merged into `main`, else the one its subject
names; no commit is dropped by its author, subject or date. The checker, which also reads the
forge's merged list, counts a PR merged off the first-parent line too (one whose commits came in
through another PR), and refuses the release when that PR holds the final or changes the number.
The driver takes back only the files the program left and makes the commit itself. This is no OS
sandbox: the program keeps the user, the filesystem and the network. A merge-ref proof never
counts for a slot with a release commit.
A red slot that carried a release is built again without it (R53, `QueueBuiltEvent.retest_of`):
red again hands the PR back, green ends the train with `release_fault` after landing the slots
before it; two faults in a row are a `release_blocked` event, after which trains carry no
release until `fr triage queue release --retry` (`release_retry`). Before the landing push the
release is made again (R53a, `queue_release_exec.release_changed`): another kind, number or
notes rebuilds the train (a slot with none is asked too: a release owed now, unless the train
leaves it out on purpose, or a fragment that is
not the approved one, does the same), inputs that could not be read keep it and wait (as the tree proof
does: `queue.check_wait_minutes`, then a halt with the reason), another tree is
`ReleaseTamperedError`, a halt that lands nothing (the record is on the state branch, which is not reviewed), and a queue that is not `train` with
`land: push` lands no recorded release commit. Each combination under it is proven the same way
(`fr.triage.queue_tree_proof`: its entries merged again, the trees compared); a halt for either
ends the train, so a retry builds it again. With no PR ready and no block the driver asks the
program whether a release is owed and forms a release-only train (`release_train`, R52;
`--version X` asks for that number; a refused ask is a `release_refused` event and a Need, PR trains
go on, and `--cancel` drops it; a landed release with no tag yet is not owed again,
`queue_release_exec.waits_for_tag`). **Under `train`, `release.yml` only checks and tags**
(R51): its secretless `mode` job reads `queue.release` from `origin/fr-config`, and its `check`
job, which holds the workflow token alone (no environment, no app key), runs
`scripts/release_check.py check` on pushes to main (tag the tip when it is a bot release commit
that changes only the version, names an `fr-commit` on `origin/fr`, a `last-final` that is the
newest final, a number `release_program.decide` makes from its recorded inputs (fragments, the
`waited:` and `asked:` trailers) and, for a final, no holding gate waits; else one issue, `<!-- fr-release-check
-->`; once tagged, the `fr_version` floors added since the previous final must name the released
final, the RC's final for an RC: a mismatch never blocks the tag and is reported once, exit 3 and one
issue per release, `<!-- fr-release-floor vX.Y.Z -->`; a later run finds that issue, open or closed,
exits 0 and writes nothing, or files a missing one) and `owed` daily (one issue while an installable change waited longer than
`queue.release_owed_hours`); a `version` dispatch is refused naming the queue verb. The
read-only `guard` job verifies the ref and protected, main-only `release` environment.
`version-sync` accepts a release commit only as an `fr-queue/**` branch's last commit.
`scripts/setup-release-app.sh` checks and sets the environment, `protect main`,
`protect release tags`, and no-bypass `require ci-ok`. The name is historical: no
release app, secret, main push, suite or `fr-hold` ref remains in the workflow.
`queue.release` omitted means `none` (still reported); `workflow` is readable only
to hold work in that repo, with `train` and `none` as remedies (quiet cleanup R35, D27).

An RC is spelled `X.Y.ZrcN` (PEP 440) in `pyproject.toml`/`uv.lock` and
`X.Y.Z-rc.N` everywhere else. `scripts/versions.py`'s `Version` is the one
parser every script reads both spellings through. `fr_version` floors admit an RC of the
final they name (`fr.version_floor.admits`).

Patch = default (skill copy, CLI fixes, refactors). Minor = user-visible
workflow additions (new subcommand/skill/mandatory behavior) — e.g. the
OpenCode-support release. Major = breaking CLI/plan-schema changes (e.g.
2.0.0's plan-folder rewrite) — rare but not unprecedented, don't assume it
can't happen. If in doubt, patch.

## Marketplace names are `<org>--<repo>`; the bare org name is retired

A Claude Code marketplace name is a **1:1 namespace over one source repo**:
its manifest at `~/.claude/plugins/marketplaces/<name>/.claude-plugin/marketplace.json`
is a single file listing every plugin of that marketplace, and `install.sh`
populates it with `rsync -a --delete <repo root>/` — replace, never merge.
Two repos claiming one name is therefore mutual eviction, not a conflict.

super-fr installs as **`derio-net--super-fr`**; blog-craft as
`derio-net--blog-craft`. The bare org name `derio-net` is **retired** — super-fr
and blog-craft both claimed it and evicted each other — and both installers
purge it on sight (registry keys, directory, cache, and every `*@derio-net`
id, all dangling once no repo owns the name). Retiring beat awarding it to a
winner: no repo owns an org-level namespace, so the same trap is closed for
`optionality-fr` and any future derio-net plugin, and `<org>--<repo>` makes
the 1:1 rule self-documenting. Root cause in
`features/2026-07/marketplace-config-clobber/debug/` on the `fr` branch.

Invariants for any installer touching `~/.claude/plugins`, pinned by
`tests/integration/test_install_marketplace_namespace.py`:

- **Name yourself `<org>--<repo>`**, matching your own manifest's `name`.
- **Write the keys you own unconditionally.** `if ! jq -e '."<key>"'` reads as
  idempotence but means first-writer-wins, so another repo's wrong
  `source.repo` survives every reinstall. Converge on your value instead.
- **Only delete keys you own** — or keys nobody owns, like the retired bare
  name. `--uninstall` removing a *live* shared key deregisters every plugin in
  it, not just yours.

Renaming a marketplace moves a path that consumer repos have **committed**:
`scripts/validate-plans.sh` delegates to `marketplaces/<name>/scripts/`. Write
the new path, but keep recognizing the old one, or `ensure_validator_wrapper`
classifies every deployed wrapper as foreign and refuses to upgrade it
(`tests/unit/test_plan_validator_wrapper_rename.py`).

## Bridge audit rule

Any brainstorm, spec, or plan touching dispatch / sync / cron / runner
session / workspace / GitHub Issue label-lifecycle surfaces **MUST start by
reading `fr_dispatch.*` and the remaining runner adapters** (`fr_herdr.*`,
`fr_cncd.*`, `fr_claude_cloud.*`: `packages/fr-dispatch/src/`,
`packages/fr-herdr/src/`, `packages/fr-cncd/src/`, `packages/fr-claude-cloud/src/`)
end-to-end first. Confabulating what the bridge does
without reading it is the root cause documented in #147. These packages are
the canonical read-target for any bridge-behavior investigation.
Since the 2026-08-14 workitem-dispatch cutover, the seam is **split, not
moved**: `fr_dispatch.tick`'s decision-making (unit/capability/reachability
rules) now calls into `fr.workflow.*` + `fr.capabilities` + `fr.tracker`
(`packages/fr/src/fr/`) rather than owning that logic itself — a bridge
investigation touching *why* an item was or wasn't dispatched needs both
packages, not `fr_dispatch` and an adapter alone; the wire protocol
(`Runner`/`WorkItem`/`tick`'s outer signature) is still entirely
`fr_dispatch`'s.

## Standing conventions enforced by tests, not just prose (#328)

Full rule text auto-loads for both tools (`.claude/rules/` for Claude Code,
`opencode.json`'s `instructions` for OpenCode) — this is a pointer to what
exists and how it's checked, not a restatement:

- **`no-claude-p-batch`** — never shell out to `claude -p` per-element in
  batch work (cold-starts a full session each call: ~22k tokens/~$0.37/~5s).
  Tripwire: `tests/unit/test_tripwire_claude_p.py` (fails on `claude -p` in
  `packages/*/src/**`).
- **`fr-isolation-required`** — see above.
- **only the operator approves** (spec `2026-12-batch-only-operator-approves` R9, R10) — a
  session never merges a PR, marks one ready, adds `approved-fr`, `preapproved-fr` or a gate's
  pass label, or removes a gate's hold. Two checks: `tests/unit/test_tripwire_approval_label_prose.py`
  fails on a skill, agent, rule, shipped YAML, rendered brief or string literal in `packages/*/src`
  or a hook that asks for one of these with `gh`/`glab`/`tea` or by hand (`NO_APPROVAL_LINE`
  closes every batch brief); and the approval guard refuses the `gh` forms in a session that works on a run (a live pipeline
  sentinel, a binding to a workspace that exists, or a workspace as its directory; on Hermes, a
  command inside an fr workspace):
  `plugins/super-fr/hooks/fr-approval-guard.sh` and its Hermes sibling over the awk matcher in
  `hooks/lib/fr-approval-command.sh`, and `fr-harness-core/src/approval.ts` for OpenCode and omp.
  `tests/fixtures/approval-commands.json` holds both matchers to the same answers. Any other
  session may run them, so an orchestrator merges when the operator asks.
- **acceptance matrix** (2026-07-04; fragments 2026-11-04 R16–R19) — business-level
  acceptance tests live in per-feature fragments, `docs/acceptance/features/<spec-slug>.yaml`
  (artifact kind `acceptance-fragment`; the old `matrix` kind is retired, its last hop
  `fr.artifacts.matrix_fragments` splitting `matrix.yaml` behind the frozen
  `fr.acceptance.legacy.MatrixV5`). The effective matrix is `fr.acceptance.fold`'s fold
  of them (`load_effective`), never stored; rows cite specs and plans logically
  (`spec:<slug>#R<n>`, `fr.acceptance.logical`). Any PR that changes a spec's Test Plan,
  adds tests for an existing row, or ships a surface a `not-implemented` row waits on
  updates the rows in the *same* PR. Gate: `fr acceptance check` via
  `.github/workflows/acceptance-report.yml`. Driver skill: `fr-acceptance`.
- **import direction** (`tests/unit/test_import_direction.py`) — the package-boundary guard
  reads imports from the syntax tree (`ast`), so a comma list, an alias or a nested import is
  seen; dynamic imports and entry-point loading are not judged. An unparseable file fails it.
- **module line budget** (2026-11-16, `tests/unit/test_tripwire_module_budget.py`) — five held
  modules, the largest when it was added (`run_cmd.py`, `triage_batch_cmd.py`, `isolation/local.py`, `plan_ops.py`,
  `triage/batch_drive.py`) may not grow past their budget, and a budget may not sit more than 400
  lines above its module. When it fails, move the new code into the module the architecture report
  (the audit `2026-11-16-architecture-review`, in `repo/audits/` on the `fr` branch) names, or change the budget in the
  same diff and say why in the PR.
- **third-party-privacy** (2026-09-19) — live-verification evidence is
  redacted at capture time: hostnames, orgs, repo names and usernames outside
  the `derio-net` org never reach a spec, journal, fixture, matrix note, PR body
  or commit message. Adapted from `derio-net/frank`'s rule of the same name.
  **Prose only — no tripwire yet**, and the rule says so; building one needs a
  curated allowlist of the fictional domains the fixtures legitimately use.
- **harness parity** (2026-09-18) — every shipped enforcement/interaction
  surface must own a `parity.yaml` row, and no skill, agent or rule may name a
  harness-specific tool or argument outside a scoped per-harness clause.
  Tripwires: `tests/unit/test_tripwire_harness_parity.py` (every shipped hook
  script is paired to a row) and `tests/unit/test_tripwire_skill_tool_neutrality.py`
  (`fr.harness.prose.scan_prose`, `TOOL_VOCABULARY` + `ARGUMENT_VOCABULARY`,
  over the canonical skills/agents/rules plus every generated mirror, skipping
  Markdown headings outside code fences). CLI: `fr harness parity --check`.

## PR workflow

- Feature branch → PR → review → merge, including housekeeping (archiving a
  plan, spec-index updates). The process forbids direct commits; the ruleset
  forbids only force-push and deletion; only the release bot commits to
  `main` (see "Release / version bumping").
- `fr apply --yes` refuses to dispatch a plan's phases to a runner unless the
  plan and spec are merged to `origin/HEAD` (the runner works from its own
  checkout of main). See
  the spec `2026-05-17-dispatch-reachability-gate`.
- `features/` and `repo/audits/` on the `fr` branch are a real archive, not
  a dead folder — grep them before assuming there's no prior art for a design
  question; specs in particular tend to record the *rationale* a diff alone
  won't show.

## Known gaps

No repo-maintainer known gaps are currently tracked here. Add new gaps when a
constraint is real but not yet enforceable, and remove them as soon as CI or
tooling closes the loop.
