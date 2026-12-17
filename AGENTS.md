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
  default), isolation lifecycle. Entrypoint `fr = "fr.cli:app"`.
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
    state, deliberately not a log. The `journal` kind is at version 6: `owed` (2),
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
    them in the same write.
  - **`fr/epic`** (spec `2026-11-29-epics-architect`) — the `epic` artifact kind
    (`docs/fr/epics/<slug>.md`, stamp `fr_schema` in the front matter, born
    at 1): `model.py` (`parse_epic`, `Epic`, the three tables, `needs_cycle`), its
    structure validator `fr.artifacts.structure.validate_epic` (R3), `check.py`
    (`check_epic`: the decisions and their journal entries, R6/R7, and the cross-file
    rules, R9, one function per rule group; `check_spec_links`, the repo-wide spec keys,
    read once per command; `Problem`), `ready.py` (`IssueStates`, the
    one port through which an issue's state enters, `OfflineIssues`, `delivered`,
    `undelivered`, `ready`: R10, R19 share them), `status.py` (R11, stores nothing),
    `close.py` (`close_plan`/`apply_close`: R19's offline half), `speclink.py` (the
    spec's `epic: <slug>#S<n>` key, R9) and `create.py`. `commands/epic_cmd.py` is the
    group (`create`, `check`, `status`, `close`; `render` and `publish` come with the forge
    plan) and adapts the forge client to `IssueStates`; every verb refuses outside the
    `repo` placement first (R1), and `close --yes` reads `default_branch_answer`, where
    "cannot tell" refuses. `epic` is a logical reference kind
    (`fr.acceptance.logical`, `epic:<slug>#D<n>|#S<n>`, the anchor checked, R8). Pure:
    `fr.epic` imports no `typer`, no `rich.console`, no `fr.commands`
    (`tests/unit/test_epic_layering.py`). Not in `READ_ONLY_COMMANDS`: the artifact
    trigger gates it. Author doc: `docs/epics.md`.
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
    `commands/triage_cmd.py`) and a thin **skill**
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
    agent's, shape in spec §3.D), the pages (`fr triage backlog` writes Backlog
    and Issues, `batches` the Batches page; one name each, read from
    `components.PAGES`, spec 2026-11-18-triage-pages-ux). It is never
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
    `check` always exits 0; its core sets are unranked (issues and PRs), settled,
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
     engine-appended `events` (fr reads schemas 1–17 and writes 17, see
    the waves paragraph below) and `facts.json` schema 8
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
    `drive pass` and `batch merge` run, composed of seven section mixins, `wave_driver_{reach,
    snapshot,reads,execute,recovery,queue,archive}.py` (plus `wave_driver_items.py`, the
    close-out item builders), each subclassing the `DriverState` protocol so mypy checks it
    alone. `wave_driver_ports.py` defines `DriverPorts`, one frozen record of every command-layer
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
    boundary tripwire reads `wave_driver.py` and every `wave_driver_*.py` module, and the forge
    ban and git-seam tripwires glob `batch*.py`, so the moved code stays under them. The
    command module keeps thin delegates (`dispatch_batch`, `adopt_batch`, `_tracking_gate`
    and the rest its other callers and tests reach by name) that pass `command_ports()`;
    replace and recovery stay there, behind their own `find_spec` guard.
    **The board's decision views** (2026-10-02 spec `wave-driver`, I): `views.py` is pure (`needs_you`, `next_up`,
    `preselected_wave` over a driver `Snapshot` built from facts alone, so the board and `drive_pass` read the same
    inputs), `snapshot.py` stores/diffs the per-render snapshots (`render.py` reads no clock; the command passes it),
    `components.py` holds the colour tokens, the phone gutter and the one `tabs()` component. `Judgement.kind` and
    `Judgements.features` load on any schema; `check` has an `unplaced` set.
    **Timestamps:** `timestamps.py`'s `parse_aware` is the one reader of a forge or fact timestamp
    that must be timezone-aware (`None` for missing, unparseable or naive); a second function with
    its body fails `tests/unit/test_triage_timestamps.py`.
    **Origins and the architecture page** (same spec, E and F): `fr triage origins {collect,check,render}`
    (`origins.py`; classification is the `fr-origins` skill's) and `fr triage architecture render`
    (`architecture.py`): the snapshot timeline, measured sections (line counts via the `gitseam`
    `ls-tree`/`show` at each `subsystems.yaml` ref), then authored `architecture/` fragments in manifest order.
    **Waves and the driver** (2026-10-02 spec, `wave-driver`): judgements
    schema 3 adds `wave`/`after` per batch and the `post_merge`/`closeout`
    events; schema 7 adds audited `replacement` attempt/success/failure events
    that never change dispatch age or lifecycle; 8 adds `claim_taken`, which makes a
    taken member's claim owed (gh#1120); 9 the merge-train events; 10 the collected close-out
    (`closeouts:`, `closeout_handback`, `closeout_hold`, exit-gates R15/R27); 11 added
     `archive_conflict` (merge-truth R12); 12 recovery ownership/session audit metadata;
     13 the wave merge queue's `queues:` list, the batch `deferred`/`requeued` events and
     the `patch_id` of an approval and an update (wave-merge-queue R12, R24); current
     writers stamp 17 (read 1–17): 17 (2026-12-09-gates-and-queue R29) keeps one queue entry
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
    re-collects facts each pass (`triage_cmd.collect_into`), executes the queue
    through `fr.triage.queue_exec`, dispatches through `batch_dispatch.dispatch_batch`,
    fast-forwards and runs the repo's `post_merge` argument list through
    `gitseam.Checkout`, and starts each close-out as a `unit="run"` item with
    `payload.kind: closeout`. A `drive.lock` (pid, start time) refuses a second driver.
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
    feature's journal, then the `after-merge/` one. The gate walker that passes the last held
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
    settled. No close-out, archive, export or housekeeping PR is an entry; `closeout_revive.py`
    is gone. Each PR the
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
    `wave_queue.waiting` (R36a, fed by `fr.triage.gated_merged`), which `cap_occupants` spares;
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
    `apply.py` (`apply_plan`: every forge write through the one `GhClient`, labels ensured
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
    engine. The `record` kind is at version 12: 12 added the `lens` journal item
    (`{kind: lens, lens: <id>, title: <why>}`; `apply.py` checks the lens is
    effective, assigns the id and stamps `step`/`phase`), migration
    `fr.artifacts.record_lens`, stamp only.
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
    degrade to; `change.py` opens the pull request for every change after creation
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
    each page's front matter carries `covers:` globs and `reviewed: <ISO date> <note>`.
    `load.py` (config, tracked files, base resolution), `model.py` (`parse_page`),
    `globs.py`, `check.py` (a covered path changed and its page did not), `gate.py`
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
    and the `lens_review` brief key). The PR body's `## Review lenses` section is
    `fr/record/pr_body.py`'s `_review_lenses` (not a required section). CLI: `fr lenses
    list|show|check|status` (`commands/lenses_cmd.py`), read-only, so `lenses` is in
    `READ_ONLY_COMMANDS`. Operator page: `docs/review-lenses.md`.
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
    there only by its live status and a journal closure or Test Plan outcome only when
    added on the ops branch after the recorded head. Every `apply`/`attest`/`prove`/`trust`
    record is committed by the command that writes it (`record_commit.py`; never a journal that
    was already dirty; under quiet a post-merge record is pushed), and the gate commits what is
    left on the host before an op, before its rebase and on a stop (`keep_partial`). Under quiet and stealth its writes go
    through `placement_writes.py` (evidence and the close-out on the placement branch), and
    `product_pr.py` (spec `2026-12-03-metadata-off-product-branch` R8a) pushes the ops branch
    as a code PR at stage 8, before the close-out, only when the ops committed product files
    the default branch lacks. CLI:
    `fr ops {status,apply,attest,trust,seal,secret,clip,scratch,gate}`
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

The `test` job in CI is sharded 7 ways with pytest-split (the release's shards stay at 6), balanced by the
committed `.test_durations` file. Refresh it with the command above after a
test file grows or shrinks a lot — a stale file only makes the shards less
balanced, never wrong; the CI time-budget watcher is what notices when the
imbalance starts to cost real wall clock. On a host too loaded to run the whole
suite, merge the stored durations of a green CI run's shards instead (each uploads
`durations-shard-<n>`; `scripts/split_check.py merge -o .test_durations
<the shards' shard-durations.json files>`, as `split-check` does on `main`).

**Tiers** (spec `2026-11-19-local-suite-cost` R5–R8). `pyproject.toml`'s `addopts`
carries `-m "not scenario"`: the `scenario` marker (every test of
`tests/integration/test_install_sh.py`, and every test of
`tests/integration/test_scenarios.py` but its cheap
`test_every_scenario_script_has_a_test_here` tripwire) is deselected from a plain
local run. `-m ""` runs the whole suite. CI's `collect` and `test` jobs and the
release's collect and shards replace `addopts`, and the release's one-process staged
suite passes `-m ""`, so all of them run every test;
`tests/unit/test_scenario_tier_commands.py` pins each command line. `--fr-scope
[<base>]` (`tests/fr_scope.py`, wired from `tests/conftest.py`) is the fast tier: the
test files changed since the merge-base with `<base>` (default: the remote default
ref), those whose imports reach a changed module directly or through `tests/`
helpers, everything under a changed `conftest.py`, those whose source names a changed
non-Python file's name (an agent, a skill, YAML, a script), and the `smoke` set
(`tests/unit/test_smoke_cli.py`, one CLI round trip per top-level command); never the
`scenario` tier. Every `own_artifacts` test (one that reads this checkout's own files;
`tests/unit/test_tripwire_own_artifacts.py` keeps the mark on every module that resolves the
root) is selected too when a changed path lies under `docs/`, `.fr/` or `.changes/`, or is a
root-level `*.md` or `.test_durations`. It is not sound: a test that starts `fr` as a subprocess is invisible
to the import graph. Any session that is not the whole configured suite (`--fr-scope`,
a non-empty `-m` or `-k`, explicit paths or a run from a subdirectory, `--lf`, `--sw`,
`--ignore`, `--ignore-glob`, `--deselect`, `-x`/`--maxfail`, `-o testpaths=`,
`--collect-only`, so also the plain default run) prints `fr-scope: advisory because
<reasons>` and then `fr-scope: advisory — not deliver evidence`, each on a line of its
own, and fr refuses a `tests` log holding the second line at `deliver` and at a phase
unit. A brief whose `fast_tier` needs a `{base}` git cannot name is refused, never blank. **This repo declares
`tests: ci`** in `.fr/ci.yaml`, and names its fast tier there as `fast_tier` (`{base}`
is the only placeholder; fr ships no fast tier, so a repo without the key gets
`tests: {mode: ci}` alone). The `deliver` and phase executor briefs carry
`tests: {mode: ci, fast_tier: ...}`; an executor runs the fast tier last instead of
the full suite, and `deliver` uses `tests: ci` (a local `-m ""` log stays accepted).
`tests: ci` needs valid `gate_checks` in the same file. `--fr-scope` also names, on
one line, the changed paths no test reaches beyond the smoke set, and on another the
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
`validate-artifacts` and `ci-ok` run again, and `ci-ok` names the run it trusts.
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

Outside CI, `-n auto` starts only the workers the host's load leaves free (never
fewer than 2; the header line says how many), because parallel sessions each
running a full suite once drove a 16-thread host to load ~800 (gh#1225).
`FR_PYTEST_WORKERS=<n>` sets the count exactly, in CI too; `tests/conftest.py`
holds the rule.

No local pre-commit hook — `.github/workflows/ci.yml` (`classify`, `defer`, `lint`, `typecheck`,
`plan`, `collect`, `test` (sharded x7), `split-check`, `coverage`, `scoped-tests`,
`validate-artifacts`, `opencode-plugin-test`, `version-sync`, `change-fragment`,
`docs-check`, `site-build`, `ci-ok` jobs) is the single source of truth for the
gate; if this file and `ci.yml` ever disagree, trust `ci.yml` and fix this
file. Run `ruff format` then `pytest` yourself before pushing — CI is slow to
fail-loud.

**CI tests the side of S1's gate the release ships.** Every release from `main` is fr 9.2
or later, past S1's transition gate, while fr in a PR checkout is still 9.1. So every CI
pytest that runs tests (the shards, `scoped-tests`, `artifact-tests`,
`opencode-plugin-test`) and `.fr/ci.yaml`'s `fast_tier` pass `--fr-ended`
(`tests/conftest.py` `_s1_transition_side`); `test_ci_lanes_workflow.py` pins it. Before
that, PRs ran green at 9.1 and the release went red at 9.2.0-rc.1 for a day and a half,
while a nightly `S1 ended` run that nobody read had been red for days; it is gone. A
plain local `uv run pytest` still runs the open side: add `--fr-ended` to see what CI
sees. A fixture writes the new paths (`.fr/workflows/`, `.fr/profiles.yaml` at
`schema_version: 3`, `fr-config:.fr/settings.yaml`, a stealth `<branch>-config`); only a
test of the transition itself writes an old one, marked `s1_open` (or
`s1_open_subprocess`). The flag is redundant once fr is 9.2 (gh#1796 removes it).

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
  holds `workflows/`, `verifications/` and `lenses/`; none has an OpenCode/Hermes
  copy (`fr run`, `fr verification` and `fr lenses` are CLI surfaces every harness
  drives identically). The wheel copy is `packages/fr/src/fr/defaults/<kind>/`,
  written by `scripts/sync-defaults-data.py` (no flag writes and deletes stale
  copies; `--check` exits 1 on drift) — never hand-edit it.
  `tests/unit/test_tripwire_shipped_defaults.py` is the one guard: the tree holds
  exactly the three kinds, the copy is byte-equal and importlib-reachable, every
  workflow passes `check_workflow`, the four strategies keep their `when`/`driver`,
  the four lenses exist. `fr._shipped` is the one resolver order for every kind:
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
profiles exist, and `docs/fr/plans/` holds its live plans.
Any one qualifies it (so does a plan archive, `docs/fr/implemented/plans/` or the legacy
`archived-plans/`). Both the Claude Code PreToolUse hook and
the OpenCode 2 plugin (`.opencode/plugins/fr-isolation-required.ts`, thin
re-export of `packages/fr-opencode-plugin`) block file-writing tools
outside a valid `.fr-isolation` workspace — editing this repo's own source is
not exempt. Escapes, in preference order: enter isolation (`fr isolation up`),
add an operator-managed path to `.fr/isolation-allow`, or set `FR_BASE_OK=1`
for one deliberate base-clone edit. Two docker-less modes now exist alongside
the default devcontainer mode: **host-worktree** (`FR_ISOLATION_TARGET=worktree`
— fr worktree in the host env, no profile) and **external** (a preparer-written
`mode: external` marker fr adopts, validated by container evidence). Full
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
`tests/**`, `.github/**`, or `README.md`/`CLAUDE.md`/`AGENTS.md` alone. Mixed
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

**Release identity.** `release.yml` pushes as the `super-fr-release` GitHub
App, which serves this repo alone (installed here only, contents and issues write,
metadata read; `derio-fr-automation` is frank's app and is never used here), when the repo variable `FR_AUTOMATION_APP_ID` is set (a token minted from
the `release` environment secret `FR_AUTOMATION_APP_KEY` by a sha-pinned `actions/create-github-app-token`
step, scoped to this repo with contents and issues write only, never persisted by
checkout and stripped from the staged test run), and falls back to `GITHUB_TOKEN` when it is unset. The two differ in one
way: a `GITHUB_TOKEN` push runs no CI on the release commit, an app push does,
and `release.yml` then runs once more as a no-op. A `guard` job runs first (holds no
secret, names no environment; `scripts/release_guard.py`, spec `2026-11-29-release-app-hardening-2`)
and refuses a ref other than `main` and a `release` environment that is missing, not
limited to `main` alone or bypassable by admins, in both token modes: the environment is required in both,
and `prepare` needs the guard. Only `prepare` and `publish` name
the `release` environment, whose branch policy allows `main` alone (spec
`2026-11-21-release-app-hardening`; `test_release_workflow.py` pins it). One script,
`scripts/setup-release-app.sh`, makes the app check, the environment, the key, the
variable and three rulesets: `protect main` and `protect release tags` hold no bypass
actor, and the app is the only bypass actor of `require ci-ok`, which the script
creates only after a release was pushed by the app. Order, security model and
consumer adoption: `docs/merge-protection.md`.

On every push to `main`, `.github/workflows/release.yml` runs
`scripts/release.py` as a **job graph** (spec `2026-11-01-ci-speed` §3.D):
`prepare` → `collect` + six `test` shards → `split-check` → `publish`.
`prepare` takes the highest pending bump, runs `bump-version.py`, migrates and commits no
artifact (spec `2026-12-09-quiet-cutover` R27: `verify_staged` refuses a path below an
artifact tree, and a plan's `fr_version` ceiling is widened by the next fr that reads it, in
memory), `git rm`s the consumed
fragments and commits `release: vX.Y.Z` locally, handing it on as a plan and a
git bundle. `collect` and each shard check out exactly that commit (refusing any
other, with `origin/main` pinned to its base) and **run the whole suite between
them with `fr` installed at the new number**; `split-check` proves the shards ran
every collected test. Only then does `publish` push it to `main` (the only
commits that land there without a PR), tag it and publish a GitHub Release whose
notes are the fragment summaries. In the `GITHUB_TOKEN` fallback no CI runs on
the release commit, so that pre-push suite is the only test the new number gets
(an app push does run CI): a red shard pushes, tags and publishes nothing (gh#854
— 5.0.0 shipped refusing its own plans before it existed). It is why the Release
workflow has its own budget in `.github/ci-budget.yaml`.

`publish` pushes only onto the base `prepare` staged on. If `main` moved
meanwhile, or the push loses the race, the run is **superseded**: it pushes
nothing and exits 0, with no retry loop, because the push that moved `main`
starts the run that releases. A rerun whose release commit already landed skips
the push and only tags. To release a specific number, run the workflow by hand
(`workflow_dispatch`) with an explicit `version`; a superseded `--version` run
exits non-zero and prints the `gh workflow run release.yml -f version=<X>` that
re-dispatches it, since no later run carries the override. `main`'s ruleset
forbids only force-push and deletion today; **once
a required-PR or required-checks rule is added (the script's require step), the app must
be the bypass actor on it and `FR_AUTOMATION_APP_ID` must stay set (unsetting the
variable after `require` falls back to `GITHUB_TOKEN`, which cannot bypass)**, or
every release fails (release.py reports that refusal
by name, never as a lost race).

**Release gating** (spec `2026-10-14-exit-gates` R20, R21, R25, R26). Before it
cuts anything, `release.py` reads every PR merged since the last final tag, with
its labels, through `gh` (the workflow token, `FR_RELEASE_STATUS_TOKEN`), and asks
`fr release status --from-json <facts> --json`, run with **no forge credential**
in its environment, which of those PRs merged since the last **final** tag
(`vX.Y.Z` exactly; an RC tag never counts) still carry `gate:tester` or
`gate:ops-post` (or the old `gate:devops`) without the `-passed` label, or merged while
`gate:ops-pre` was still held. While any do, a run cuts a release
candidate instead: `release: vX.Y.Z-rc.N`, tagged and published as a GitHub
pre-release, **consuming no fragment**, or nothing at all when nothing
**installable** changed since the newest RC tag (the last final when no RC is above
it; with neither tag, it cuts the RC). The run then prints `nothing installable
changed since <tag>: no release`. `scripts/installable.py` is the one definition:
every path except `docs/`, `tests/`, `.github/`, `.changes/`, root-level `*.md` and
`.test_durations`, both sides of a move counted, so a merge landing only a fragment
cuts no RC either, even a major bump. A failing `git diff` refuses the run, never
reads as no change. Once nothing waits, the final `X.Y.Z` consumes
the fragments, with or without an installable change since the RC (spec
`2026-11-08-sweep-fixes` R16-R18 amends exit-gates R20 here). `release.yml` also runs
daily, because a gate passes with no push to main.
The read is cross-checked against the code: every PR `git log --first-parent <last final>..HEAD`
names (`(#N)` or `Merge pull request #N`, the release bot's own commits skipped)
must be in it. First parent only: a commit inside a merge-committed branch is no
landing, and its `(#N)` is usually an issue ref (gh#1333). A rebase merge puts
the branch's own subjects on that line, so an issue ref there still reads as a
missed PR: land PRs by merge commit or squash. A PR the first-parent log names that the forge reports closed unmerged (a push landing GitHub did not mark merged, gh#1705) counts as landed, dated by its commit: `release.py` reads it with `gh pr view` (spec `2026-11-26-landing-method` R7). A failed read, a read at its 1000 cap, a PR the read misses, or a
failed `fr` decision makes the gate state **unknown**, which cuts an RC, never a
final and never a refusal over the gate state (nothing when nothing installable changed,
the same no-op as above; a failing `git diff` there still refuses). So a
token that cannot read labels means **RCs only** until it is fixed; `--version`
stays the explicit override for a final. A computed version at or below HEAD's
releases nothing (a removed fragment never moves the version backwards), and an
untagged RC at HEAD (a failed tag push) is tagged on the next run.
`FR_RELEASE_STATUS_TOKEN` is the workflow's `github.token`, so it also carries
the `prepare` job's contents and issues write; it reaches only the `gh` read,
never `fr` or repo code, and `publish` holds only `GH_TOKEN`. Exactly these calls
authenticate: the `gh` read, the `gh release` and `gh issue` writes, the two pushes
(the release commit and the tag) and the leased push of a `cleared` merge-queue hold (see
below; the hold's fetch stays credential-free). The bump, `uv lock --check`, the migration, `fr`'s decision and every
other git command run credential-free; the suite jobs get a read-only
`GITHUB_TOKEN`, used only by checkout and never persisted, and no forge token in
the suite's env.
**The merge queue's hold** (spec `2026-11-19-wave-merge-queue` R17-R19, R27). Since spec
`2026-12-09-gates-and-queue` R28 the queue is continuous (no waves, no open or drained phase)
and fr writes no hold: the planner, the executor, `fr release status` and `fr placement convert`
read none, and the rest of this paragraph describes what an older driver wrote and
`scripts/release.py` still reads until its own plan (a missing ref reads as not held). A repo whose
wave queue was landing kept one ref, `refs/heads/fr-hold/queue`, a commit whose message is
`fr-hold: <open|drained|cleared> scope <id> wave <N|-> opened <ISO> refreshed <ISO>`. The driver
pushed it: `open` at queue open and refreshed once an hour, `drained` after the last
landing, `cleared` itself under `queue.release: none`. Every write after the first is a merge
commit (first parent: the base, or the drained `main`; second: the hold it replaces), so each push
is a fast-forward; readers read the first parent only. A write the remote refuses is a
`queue_halt` whose detail starts `hold write refused` (`wave_queue.hold_halt`): the queue lands
nothing and shows a Need until a hold write succeeds. While it is `open` and was refreshed
within 24 hours, `release.py` cuts nothing (RC or final; `--version` too) and `fr release
status` reports the repo held (`fr.release_status.hold_verdict`, from the `hold` key of its
facts). The run that finishes, `prepare` when it cuts nothing or `publish` after its push,
clears a `drained` hold its base contains with a leased push of a `cleared` commit (the third
authenticated push); only a run that finished (`EXIT_OK`) clears, and a superseded, held or
failed (`EXIT_FLOOR`) one does not. `publish` reads the hold again before its push. `release.yml`
also runs on pushes to `fr-hold/**`, but there only its `hold-relay` job runs, for a `drained`
hold's commit message and never for a deletion: it dispatches `release.yml` on `main` with
`actions: write` alone. `prepare` never runs on the hold ref, so the hold branch's own workflow
file never reaches the main-only `release` environment, and every drain starts a release.

**A train makes the release** (spec `2026-12-09-gates-and-queue` R35a, R56).
Under `queue.release: train` (needs `land: push`, a `queue.release_program`
argument list and no `version:` block; `release_workflow` and `release_wait_hours` are dropped
on read) each slot of a train ends with the release commit for the PRs up to it, and the landing
moves `main` to the last green slot's release commit; the next slot builds on the slot's merge.
The program is `scripts/release_program.py` here (stdlib only; `release.py` imports its shared
pieces from it: the bot identity, the artifact trees, `verify_staged`, the notes). The driver
runs it from a git-less copy of `main`'s tip against a throwaway repository of its own
(`gitseam.seed_sandbox`), with `mirror_env` as its whole environment (no forge token), and reads
the facts for it (tags, the PRs the first-parent log names since the last final with their
labels, the `fr` commit; `fr.triage.release_facts`, a commit never dropped by its author or
subject). It takes back only the files the program left and makes the commit itself. This is no
OS sandbox: the program keeps the user, the filesystem and the network. A merge-ref proof never
counts for a slot with a release commit.
A red slot that carried a release is built again without it (R53, `QueueBuiltEvent.retest_of`):
red again hands the PR back, green ends the train with `release_fault` after landing the slots
before it; two faults in a row are a `release_blocked` event, after which trains carry no
release until `fr triage queue release --retry` (`release_retry`). Before the landing push the
release is made again (R53a, `queue_release_exec.release_changed`): another kind, number or
notes rebuilds the train, another tree is `ReleaseTamperedError`, a halt that lands nothing (the
record is on the state branch, which is not reviewed), and a queue that is not `train` with
`land: push` lands no recorded release commit. With no PR ready and no block the driver asks the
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
-->`) and `owed` daily (one issue while an installable change waited longer than
`queue.release_owed_hours`); a `version` dispatch is refused naming the queue verb; `prepare`
and the suite do not run. `version-sync` accepts a release commit only as an `fr-queue/**`
branch's last commit. `scripts/setup-release-app.sh` reads `queue.release` from `fr-config` and under
`train` keeps `require ci-ok` with no bypass actor (R35e; `--train`/`--no-train` only confirm it): a train's tip already carries `ci-ok`, which admits any identity with write access.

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
`docs/fr/implemented/journals/debug/2026-07-23-marketplace-config-clobber.md`.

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
- `docs/fr/implemented/{specs,plans,audits}/` is a real archive, not
  a dead folder — grep it before assuming there's no prior art for a design
  question; specs in particular tend to record the *rationale* a diff alone
  won't show.

## Known gaps

No repo-maintainer known gaps are currently tracked here. Add new gaps when a
constraint is real but not yet enforceable, and remove them as soon as CI or
tooling closes the loop.
