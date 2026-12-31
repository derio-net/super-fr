---
name: fr-plan
description: >
  Write phase-structured plans with operator collaboration. Use when:
  "write a plan", "fr plan", "create a plan". Invoked by brainstorming handoff.
---

# fr-plan

Plan collaboratively; delegate mechanics to `fr plan`. **Announce at start:** "I'm using fr-plan to create the implementation plan."

## Format (v2 plan-as-folder)

**Where the files go (quiet and stealth).** Under the default `repo` placement fr's artifacts live in the checkout, at the `docs/fr/…` paths named here. Under quiet or stealth they do not: run `fr settings paths --shell` in the workspace and use its answers — `FR_FEATURE`, `FR_FEATURE_DIR`, `FR_SPEC_FILE`, `FR_PLANS_DIR`, `FR_ARTIFACT_ROOT` and the rest — for every path a skill names below `docs/fr/`. They point into the repo's `fr` worktree (quiet) or the tracking clone (stealth), the two places outside the workspace where the edit gate lets you write. A file you write by hand there (the spec: write it to `$FR_SPEC_FILE` when that is set) is committed in that checkout, never in the product worktree, where `fr push` refuses it. An empty per-feature answer (`FR_FEATURE`, `FR_FEATURE_DIR`, `FR_SPEC_FILE`, the plan, run and debug directories) means the branch has no feature yet: start the run (`fr run start`, which creates it), ask again, and never write into a directory you made by hand. fr's own commands (`fr plan create`, `fr journal add`, `fr run …`) already follow the placement. A plan is a directory under `docs/fr/plans/<slug>/` (`$FR_PLANS_DIR/<name>/` under quiet or stealth; `fr plan create` puts it there) containing:

- `_meta.yaml` — schema_version, plan slug, spec ref, target_repo, fr_version,
  created date, optional rework metadata (`parent_plan`, `prior_rework`,
  `origin_items`).
  - **`spec` ref notation:** a same-repo spec is the bare filename (`<file>.md`;
    `fr plan create --spec` shortens a full path, as `fr repair` does); a spec
    in **another repo** MUST use the cross-repo form `<owner>/<repo>:<path-in-that-repo>` (e.g.
    `derio-net/frank:docs/fr/specs/<file>.md`). Without the
    `owner/repo:` prefix, `fr apply`'s reachability gate reads it as a missing
    same-repo file and refuses to dispatch. `fr plan self-review` warns when a
    same-repo-form spec doesn't resolve locally (#248).
- `_prose.md` — the human-readable narrative. Tooling never parses this; it's
  for humans (and the implementing agent).
- `NN.yaml` (one per phase, two-digit zero-padded: `01.yaml` … `99.yaml`) —
  phase header, tasks, steps, per-step state. Per-phase files prevent merge
  conflicts when parallel branches tick different phases. Phases number **from
  1**; `00.yaml` fails parse — `fr plan create` rejects it pre-flight.

Every step id follows `P<n>.T<n>.S<n>` (phase, task, step). The renderer / observer / diff / apply chain depends on this shape.

## Procedure

**Epic child.** For `epic: <slug>#S<n>`, read the landed chart and decisions, check target eligibility per `fr-wayfinding` and run `fr epic check <slug> --ready S<n>` in isolation before questions or planning (stealth with parent: add `--offline`; require local proof). Stop on failure.
Plan only the linked spec and the decisions it cites. Never rewrite a frozen spec.

1. Read context (recent commits, existing plans, spec file).
2. Confirm scope. Decompose if too large.
3. Propose 2-3 approaches with tradeoffs. Recommend one.
4. Present plan structure section by section, get approval.
5. Scaffold the plan folder (under quiet or stealth, `--spec "$FR_SPEC_FILE"`; on a ticket, add `--ticket <ticket> --revision <revision>` from the planning brief):
   ```bash
   fr plan create --slug <YYYY-MM-DD-slug> --target-repo <owner/repo> \
       --spec docs/fr/specs/<spec-file>.md \
       --phases-file "$TMPDIR/<slug>-phases.yaml" \
       --prose-file "$TMPDIR/<slug>-prose.md"
   ```
   Both inputs are scratch: write them to `$TMPDIR`, **never inside the repository** — drafts in the plan folder get committed and hold up `fr archive`, and every file under `docs/fr/runs/<run>.records/` is read as a step record, so a phase list there makes every `fr` command refuse.
   `fr plan create` ALSO appends a row to the spec's `## Implementation Plans`
   table — there is no separate spec-index step.
6. Iterate on the prose / per-phase yaml via the Edit tool.
7. Run self-review: `fr plan self-review <plan-dir>`.
8. Hand off for execution:
   - `fr apply <plan-dir>` — render → observe → diff → preview (default
     dry-run). Add `--yes` to actually create / update GitHub Issues.
   - The implementing agent uses `fr pickup <plan-dir> --phase N` to receive
     the phase scope as markdown.

## Rules

- TDD (`superpowers:test-driven-development`): red → green → refactor — or a refactor reason, a
  **step-record field** (`refactor: {P<n>.T<m>: "<why>"}`; a `no-refactor-because:` journal entry counts too).
- **Refactor step shape:** trailing `P<n>.T<n>.S3` after red→green for small cleanups, a separate
  `REFACTOR + quality gate` **task** for larger ones. Omit only with a reason; the phase's `fr run
  resolve` enforces it (single-step tasks, manual phases exempt), not self-review — at plan time it's a guess.
- **Size phases to the asks:** one agentic phase per independently reviewable ask — usually one per group of the spec's requirements, never one per acceptance row. Every phase costs a fixed round trip (an executor, a reviewer, the orchestrator's resolve turns) that does not shrink with its size (#745; `fr run cost` shows it per step), so a one-agentic-phase plan is first-class and usually right. Every phase after the first records a `phase-split-<plan>-p<N>` spec-journal decision (`fr journal add --scope spec --slug <spec-journal-slug> --kind decision --id phase-split-<plan>-p<N> --title "<reason>: …"`, the slug being the spec file's stem without `-design`, as `fr journal` uses it, or `$FR_FEATURE` under quiet or stealth; `<plan>` is the plan's id, see **The plan's id** below; a later decision for the same phase supersedes it as `phase-split-<plan>-p<N>-<k>`, highest `k` wins): `ask:` when it serves an ask of its own, otherwise `tier:` (needs another tier), `risk-first:` (a risky piece lands before the rest) or `review-size:` (the diff is too large for one review). With a Requirements table in the spec, `fr plan self-review` errors on an agentic phase whose rows cite no requirement of its own and on a later phase with no recorded reason. With two or more agentic phases, the skeleton is the first ask's phase, marked `skeleton: true`, with the smoke (CI green on a trivial test, fixtures captured never constructed) as its first task — never a phase of its own; self-review errors without the marker (override: `skeleton-override-*`). **The plan's id** is what `<plan>` stands for in `phase-split-<plan>-p<N>`, `tier-<plan>-p<N>` and `skeleton-override-<plan>`. Copy it from the `plan id:` line of `fr plan create` (or `plan:` in the plan's `_meta.yaml`); never build it from the `--slug` you typed, the folder's name, the spec's slug or a path. Quiet or stealth: `--slug 2026-12-26-pages` in the feature `2026-12-book` makes the folder `pages` and prints `plan id: 2026-12-book--pages`, so phase 2 records `--slug 2026-12-book --id phase-split-2026-12-book--pages-p2`. Under `repo` the id is the slug: `phase-split-2026-12-26-pages-p2`. A wrong id leaves the phase without its reason, and `fr plan self-review` prints the line to record.
- **Pure agentic phases:** an agentic phase must be fully agent-completable end-to-end. Collect ALL manual work (secrets, UI operations, deploy actions, cluster-dependent config) into a dedicated `[manual]` phase — never author a manual step into an agentic phase planning to defer it. `fr plan self-review` enforces this with error severity (#252). An operator *verification* step (a screenshot, a live check, a post-merge run) is a Test Plan line or a `verify: live` acceptance row, not a `[manual]` phase; keep `[manual]` phases for a prerequisite agentic work depends on or a real dispatch/deploy. Self-review warns on a single-step trailing manual phase.
- **Ops-post-gated spec:** split its Test Plan (never under `artifacts.gates: off` or `test_plan: off` in `fr settings show --json`: no gate is computed, or there is no Test Plan to split). A step that runs commands becomes an op: `fr ops stub` proposes an op plus an `(op: <id>)` pointer per step, then write each a real `check:` (a `TODO` one fails self-review); physical or judgement steps stay prose. A step that proves a gated acceptance row names it after the op pointer, `(rows: <id>, …)`, so recording the step walks the row (self-review warns about a gated row no step of its gate names). No ops on purpose: `none: <reason>` in `ops.yaml`. An unanswered gap makes `fr ops gate` stage 1 refuse.
- **Asked how to do a manual step?** Answer with its op and the `fr ops` command that runs or records it (`fr ops apply`, `prove` or `attest`; `docs/ops.md`). When the op is wrong, correct the op in `ops.yaml` (a row a person walks before the merge is named in its `rows:`), commit and push it; once the run is delivered, `fr ops publish --run <id>` puts it on the PR. Never hand over loose commands.
- **Steps name outcomes, not mechanisms:** "gather file:line-cited evidence following
  `<protocol>`", never "dispatch `<agent>`". A step naming the actor or the tool rots *silently*
  the moment either changes — the phase executor is a leaf, not an orchestrator, so it does the
  nearest thing it can and ticks. Self-review errors on a dispatch verb in an agentic step (#428); real dispatch belongs in the TRAILING `[manual]` phase, never a mid-plan one (#496).
- **Acceptance linkage:** a phase that advances a matrix row carries `acceptance: [row-ids]` in its
  header. `fr plan self-review` errors when the spec has a Test Plan but zero linked rows (matrix
  present) and on unknown ids. Planning may ADD rows (`fr acceptance add`, origin = spec) when
  decomposition exposes a missed business acceptance — flagged as an addition, defended at PR time,
  never ironed over. A phase that changes a row an earlier feature merged says so: that row
  changes only by amendment (`fr acceptance amend`, see `fr-acceptance`). The phase that builds the UI links the row carrying `visual` too, so fr-execute's browser check knows what to capture. Read `fr settings show --json` first: under `artifacts.acceptance: off` there are no rows, so no `acceptance:` lists and no `fr acceptance add` (it refuses).
- **Tier:** every agentic phase declares `tier: mechanical | standard | hard` (`fr.types.PHASE_TIERS`;
  manual phases don't — never dispatched). fr-goal resolves it via `fr models resolve`; omit it and
  dispatch is untiered, inheriting the session model — self-review warns when missing.
  **`standard` is the default**; choose by the phase's hardest step, not its size — `mechanical`: rote, fully specified edits (renames, a message, a table row, a mirror sync); `standard`: ordinary feature or fix work against a clear spec, however many files; `hard`: a design judgement the spec leaves open, or a change to a gate, migration or concurrency path every caller relies on. `hard` sends the whole phase to the costliest model, so it needs a reason — `fr journal add --scope spec --slug <spec-journal-slug> --kind decision --id tier-<plan>-p<N> --title "<why>"` (a `tier:` phase-split decision for that phase counts); self-review errors without one.
  The phase also declares `files:` (repo-relative globs it will touch; `*` spans `/`) and `estimate_lines:` (added + deleted) — `fr plan proportionality` reports touches outside them and size above 2× at deliver; self-review warns on no `files`.
- No placeholders: every step has actual code, commands, expected output.
- Bite-sized steps: 2-5 minutes each, sized within the phase — a one-phase plan still keeps one or
  more steps per spec design section, never one step for a whole section.
- Use BEGIN/END markers for full-file embeds, not nested fences.
- **Cross-repo completeness:** If the spec lists multiple plans across repos, write ALL of them
  before offering the execution handoff. For each target repo: scaffold the plan in that repo's
  `docs/fr/plans/` directory. `fr plan create` updates the spec table automatically.
- **Lenses:** When the work gives you a reason to want the whole feature examined under a concern (shipped: `security`, `tests`, `errors`, `simplicity`, `docs-accuracy`; `fr lenses list` shows the repo's set), add one in your step record: `journal: [{kind: lens, lens: <id>, title: "<why, one line>"}]`. A lens is never removed, and the lens review before `deliver` examines the whole diff under each one.

## Dependency declarations

Each per-phase yaml declares its blockers via `phase.depends_on: [N, ...]`
(integers): `[]` for a root phase, `[1, 2]` for fan-in. Deps are
backward-only — phase N may only reference phases < N — and cycles are caught
by `fr plan self-review`.

## Rework plans

After a parent plan ships, defer surfaced-but-unrealised items into a separate
rework plan — do not reopen the parent.

- `fr plan rework <parent-plan-dir>` scaffolds a sibling
  `<parent-slug>-rework-N/` folder, adds `parent_plan` (and `prior_rework` if
  N>1) to its `_meta.yaml`, and appends a row to the spec table.
- `fr plan rework-add <rework-dir> --item ... --source ... --track ...`
  appends an entry to `_meta.origin_items`. `--track` is free-form (canonical
  tokens `development`, `operations`, `decision`; compounds like
  `decision → development` accepted).
- `fr plan rework-list [--include-archived]` surfaces open reworks.

## Integration

Standalone: with no run, preview `fr run adopt <spec> --stop-after plan --preview`, then replace `--preview` with the printed `--expect <digest>`. Reuse the sole applicable run at plan: `fr run advance <id> --stop-after plan` (`--continue` only to leave a pause). Refuse ambiguity or missing prerequisites. For a checked plan, after the planning pause use `fr run advance <id> --continue --stop-after plan-review` only when that check is next. On light, first stop at `spec-plan-review` and obtain its independent review. Relay the handoff; do not start implementation. For a check alone use `fr-review`. Upstream: fr-plan-override. Downstream: `fr apply` for GitHub-side work; `executing-plans` for the agent loop.
