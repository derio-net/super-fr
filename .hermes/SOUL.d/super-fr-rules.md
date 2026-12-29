<!-- super-fr:rules START -->

# Docs currency — a page keeps up with the code it covers

## Rule

In a repo with `.fr/docs.yaml`, each page listed there names in its front matter
the paths it describes (`covers:`). **A PR that changes a covered path edits the
page or stamps it:** edit it so it describes the change, or, when it is still
true, add a stamp file of the PR's own, `.docs-reviews/<branch-slug>.yaml`, with a
name `.docs-reviews/` does not hold yet (a suffix, `-2`, when that file exists):

```yaml
reviewed: <YYYY-MM-DD>
pages:
  <page path>: "<one line that names this change and why the page still holds>"
```

Keep the double quotes: without them YAML drops everything after ` #`. Only a
stamp the PR adds counts: an old one, renamed, copied or written into a
file that was already there, does not. Delete old stamp files in a PR of their
own: a PR that deletes one and adds one is refused (`mixed-stamps`). A revert
restores the stamp file it deleted and adds its own, or edits the page. A page
may still carry its own `reviewed: <date> <note>` line; changing it is a page
edit. A repo with no `.fr/docs.yaml` owes nothing. A YAML file where
only action pins moved (`uses: <action>@<full SHA>`, the same action before and
after) is no change here, so a routine pin bump owes no stamp; a new SHA for a
called workflow (`<repo>/<path>.yml`) is one.

## How to know

- `fr docs check --base origin/<default>` reports every page whose covered paths
  changed on this branch while the page was neither edited nor stamped, plus
  malformed stamp files, covers globs that match nothing and tracked files no
  page covers when the config asks for that. Exit 0 clean, 1 findings, 2 a usage
  or environment error. It reads only; it never writes.
- In a repo on the quiet or stealth placement it also reports a `placement`
  finding, on every run: a page that names a path of fr's `repo` layout in a
  paragraph, list item, table row, block quote or code block that neither it, the
  paragraph introducing it nor a heading above it qualifies with the placement it
  means; or a list, paragraph or fenced block that tells the reader to commit a
  `.fr/` file and neither it nor its heading says which configuration space holds
  it. Fix it by saying which placement the path belongs to there, or by naming
  where it lives under this placement (`fr settings paths` prints it). Under `repo`
  there is no such finding.
- `fr docs status` lists every page, what it covers and its latest stamp.

## Where it is enforced

fr-goal's `deliver` derives `docs` evidence and refuses while the check fails;
fr-debugging runs it before opening the PR; a repo's CI can run the same
command on every pull request (`fr docs check --base origin/<base>`), which is
the gate no flow can skip.

# fr-isolation Required — Edit/Write Enforcement (Org-Wide)

## Rule

In an **fr-enabled** repo, edits to tracked source/docs must happen **inside an
fr-isolation workspace**, never the base clone. Every supported harness gates
its edit tools at the tool layer, before the edit lands — you can't commit what
you can't write through them. Outside a live pipeline, shell writes are the gap
on every harness (below): make your edits with the edit tools.

**Harness — edit gate:** On Claude Code the PreToolUse hook
`fr-isolation-required.sh` (shipped by super-fr, registered via the plugin's
`hooks.json`) gates **Edit / Write / MultiEdit / NotebookEdit**; Bash is judged
by the sibling `fr-isolation-guard.sh` while a pipeline is live. On OpenCode
(2.x only — 1.x is not supported) the `fr-opencode-plugin` runs the same decision
from its `execute.before` hook on every file-writing tool call (`edit` / `write`
/ `patch` / `multiedit` and any tool carrying a path), and judges the `shell`
tool's WHOLE command line there too, with `fr-isolation-guard.sh`'s decision:
while a pipeline is live, a base-repo shell command is refused, as on Claude
Code. On Hermes `plugins/super-fr/hooks/hermes/fr-isolation-required.sh` runs as
a `pre_tool_call` hook on `write_file` / `patch`, merged into
`~/.hermes/config.yaml` by `fr hermes install` — **not** on `terminal` /
`execute_code`, whose writes only the sibling `fr-isolation-guard.sh` sees, and
it catches git/gh mutations alone: make your edits with `write_file` / `patch`.
On omp, fr-omp-extension runs the same edit decision from its `tool_call` handler on
`write`, every `edit` mode and `ast_edit` (also when nested in a `bash` call), and judges
`bash` and the operator's own shell command with the shell guard's decision; `eval`, which
names no path, is refused in a base clone while a pipeline is live. It fails closed on a
target it cannot read.

A repo is **fr-enabled** when it has a `.devcontainer/<profile>/` profile, a
`plans/` directory, or a plan archive (`implemented/plans/` or the legacy
`archived-plans/`; the archive survives when the last live plan is archived),
below either artifact root: `docs/fr/`, or `docs/superpowers/` in a repo not yet <!-- fr-paths-fallback -->
renamed by `fr migrate artifacts --yes`. The gate accepts both roots for good.

## Why

fr-isolation used to be prose ("fr-brainstorming / fr-goal enter isolation
first, so the base repo is never touched"). Prose gets bypassed under load: a
session enters isolation for the brainstorm, then *wanders* — follow-up edits in
another repo, later turns, host-side chores — all landing on the **base clone**
with no gate forcing re-entry. These hooks are the tool-layer backstop, mirroring
`agent-worktree-default.md` (subagent dispatch — but see the `fr-phase-executor`
carve-out below) and `fr-isolation-guard.sh` (shell commands). It is
session-independent: it fires on any edit to an fr-enabled repo, even when no
pipeline skill ran this session.

## How it decides (fail-closed)

1. Not an edit tool, or `FR_BASE_OK=1` set → allow.
2. Target file not in a git repo, or repo not fr-enabled → allow.
3. **Valid `.fr-isolation` marker at the repo toplevel → allow.** Valid =
   present, recorded `toplevel` == the file's actual toplevel, **and** the
   marker's `mode` passes its own check:
   - `worktree` (devcontainer **or** host-worktree mode — an fr linked
     worktree either way) → the toplevel must be a real **linked worktree**
     (`git rev-parse --git-common-dir` ≠ `--git-dir`). Defeats a stale marker
     copied into the primary working tree. **And** HEAD must not have drifted
     to a branch other than the marker's `branch`: a `git checkout -b` inside
     the workspace decouples it from fr's state, which is keyed on that branch
     (super-fr#553). The deny names both branches and the way back (`git switch
     <registered>`). A detached HEAD (mid-rebase) is not drift. Only the edit
     gate refuses — the Bash guards still treat the worktree as a workspace, so
     the switch back is never blocked — and gc / `down` refuse to reap it.
   - `external` (preparer-adopted container) → the toplevel match **plus
     container evidence** — any of `/.dockerenv`, `/run/.containerenv`, or
     `$KUBERNETES_SERVICE_HOST`. A marker forged on a bare host never
     validates; a marker copied to the Mac base clone fails the toplevel match
     (the container checkout path can't equal the base-clone path).
   - `granted` (a Claude Code Cloud worker's own checkout, adopted with a signed
     grant) → only the Claude Code edit, shell and approval guards accept it, and only while the grant
     holds, offline: a primary checkout; the signature (`ssh-keygen -Y verify`,
     namespace `fr-worker-grant`) by a signer whose line is identical in the list
     fr verified with github.com (`refs/fr/worker-signers`) and in the last fetched
     `origin/fr-config:.fr/worker-signers`; inside its life; this Cloud session,
     origin repo, checkout path and the marker's branch. No Cloud variable or
     container file stands in for it. Drift (another branch, or HEAD not descending
     from the grant's revision) refuses edits and keeps the shell open. The
     library turns the case off whenever it loads, and each hook that judges a marker
     chooses after loading it; OpenCode, omp and Hermes refuse it.
   - any other `mode` → fail closed.
4. **The placement's own write target → allow** (quiet and stealth keep fr's
   artifacts outside the workspace). Recognised by structure, never by name:
   - the repo's quiet `fr` worktree — a linked worktree at exactly
     `~/.cache/fr/worktrees/<main checkout>/fr`, HEAD on `refs/heads/fr`, the
     quiet switch reading `placement: quiet`;
   - its quiet `fr-config` worktree (the repo's configuration, `.fr/` on the
     orphan `fr-config` branch) — the sibling `.../fr-config`, HEAD on
     `refs/heads/fr-config`, the same switch, and a tree that holds only `.fr/`;
   - a stealth tracking clone — a clone named `stealth--*` beside a workspace
     whose marker is valid, records `placement: stealth`, and names this clone's
     origin and branch as its tracking ref;
   - that workspace's stealth configuration clone — `stealth--*-config`, on the
     tracking branch plus `-config`, its tree only `<target-dir>/.fr/`.
   An `fr` or `fr-config` worktree of another repo, one anywhere else, and a
   primary checkout are not targets. fr's own changes written there reach the
   configuration branch as a pull request that fr opens; only the forge's rule on
   that branch stops a direct push, so under quiet and stealth fr runs the
   branch's executable configuration only while the forge enforces a
   pull-request rule on it. Ask `fr settings paths --shell` for the directories
   (`FR_FEATURE_DIR`, `FR_SPEC_FILE`, `FR_PLANS_DIR`, …).
5. Path matches a glob in `.fr/isolation-allow` (before fr 9.2, `.fr-isolation-allow`
   while it is absent; below) → allow. Neither allowlist file nor the `.fr-isolation` marker is
   ever exempted by one, whatever name (case, link, non-ASCII spelling) reaches it.
6. Otherwise → **deny** with a message naming the three ways forward. Before fr 9.2,
   when the repo's two quiet switches (`origin/fr-config:.fr/settings.yaml` and the older
   `origin/fr:settings.yaml`) differ, it also says so and names `fr settings sync`
   (a preview of the move, first) and `fr settings sync --yes --expect <tip>`, which
   writes the old copy from the previewed tip only:
   neither the hooks nor any fr reader write it on their own.

**The transition ends in fr 9.2** (spec `2026-11-28-s1-followups`). From the 9.2 release
(every 9.2 pre-release too, or earlier with `FR_OLD_PATHS=refuse`) the gate stops reading
the old forms: step 5 reads only `.fr/isolation-allow`; step 4's quiet placement comes
only from `origin/fr-config:.fr/settings.yaml`; and step 6 adds no note about two
differing switches and names no `fr settings sync`. A repo whose quiet switch exists only
at the old location `origin/fr:settings.yaml` is still fr-enabled, so its base clone stays
gated, but it is never taken as quiet and none of its worktrees is a write target
(step 4): the gate fails closed. Each reader decides the end from its own release, read
beside it (`.claude-plugin/plugin.json` for the Claude Code hooks, a `VERSION` file that
`fr hermes install` writes for the Hermes hooks and that the OpenCode plugin ships with);
a version that cannot be read counts as ended. `fr migrate artifacts --yes` moves the old
forms at every version.

One dependency failure is fail-**open**, and it is the only one: when `git`
itself cannot be resolved (nothing on `PATH`, nothing in
`FR_GIT_CANDIDATES`), there is no toplevel to judge, so steps 2–5 never run and
the edit is allowed. The bash hook's edit decision answers the same way
(`_fr_toplevel_of` failing is an allow). The shell guards do not, and that
asymmetry is theirs too: a live pipeline whose repo cannot be named keeps
denying, because it cannot confirm the workspace marker. The OpenCode plugin
states the edit-side posture once at load, because an allow that nobody
announced reads as a verified decision (gh#1221).

`fr isolation up` writes the marker (and adds it to `info/exclude`); `down`
removes it. The marker is **never** committed — it is gitignored and a CI
tripwire fails if it is ever tracked.

## Scope — what fr-isolation does NOT protect

Read step 2 above literally: **not in a git repo, or not fr-enabled → allow.**
fr-isolation answers exactly one question — *"is this fr work happening in an
fr-enabled repo's base clone instead of its workspace?"* — and it is deliberately
silent on everything else. It is **not** a filesystem sandbox, a credential
boundary, or a secrets firewall. Concretely, all of these are allowed and are
meant to be:

- reading or writing `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.config`, or any other
  path outside a git repo — including when `$HOME` is itself a **dotfiles git
  repo**, since that repo is not fr-enabled;
- any command at all in a session with no active pipeline sentinel — the bash
  guard exits immediately when there is none;
- any work in a repo that never opted into fr;
- **anything riding on an already-permitted `fr …` command.** The bash guard's
  allowances are start-anchored but not end-anchored, so
  `fr isolation status && <anything>` is allowed as a unit. Closing that would
  mean rejecting `fr isolation exec -- 'a && b'`, a legitimate and common shape,
  so it stays open deliberately. (A leading `cd` is *not* a way to extend this:
  the `cd` is only folded into the match when it lands inside the pipeline's own
  repo or on another repo's toplevel — never on an arbitrary directory.)

The `fr-isolation-guard.sh` cross-repo rules (super-fr#421) narrow *where a live
pipeline may hop*; they are discipline, and must not be read as containment.

**If you want those paths actually protected, that is the harness permission
layer's job, not fr's** — `permissions.deny` in `~/.claude/settings.json` for
Claude Code (e.g. `Read(./.ssh/**)`, `Bash(cat ~/.ssh/*)`), or the equivalent in
your harness. fr ships no such rules and should not: it has no idea what is
sensitive on your machine.

**Session bindings are traceability, not enforcement.** `fr isolation attach`
and `up --session` record which harness session holds a workspace (in the
workspace state plus `~/.cache/fr/sessions/<session-id>.json`) so that `status`
and the status line can answer "where is this session's work?". The edit gate
above never consults a binding: it reads the `.fr-isolation` marker only, so an
unbound session inside a valid workspace edits freely and a bound session in the
base clone is still denied. A missing or stale binding changes nothing here.

**`fr isolation gc` reads it too.** A sweep keeps a workspace, merged or not, while a
session bound to it was active in the last 48 hours. An unbound session has no such
protection: one that was exited and resumed is bound again by its next
`fr isolation up`, `exec` or `attach`.

**The Bash guard depends on it as well.** Binding
also adds the workspace to the session's pipeline sentinel, and the guard's
self-heal reads that list: it retires the sentinel only once EVERY workspace the
session bound is gone (super-fr#472/#529). So for the guard a missing binding
does matter — a session that never bound (no session id, or an `fr` on PATH too
old to record it) keeps a *fresh* sentinel, which is armed and never healed, and
after its workspace is reaped it stays locked out of the base clone until
`fr isolation up --branch <b>` (the usual escape), `down --all`, or 48 hours of
inactivity. Failing closed there is deliberate; the alternative is a guard that
switches itself off.

## Four isolation modes

The marker's `mode` records who owns the environment; the edit-gate only cares
that the workspace is a genuine isolation, per the checks above.

- **devcontainer** (default, operator machines): fr linked worktree +
  devcontainer + secrets env-file. Marker `mode: worktree`.
- **host-worktree** (`FR_ISOLATION_TARGET=worktree`, or `worktree` as the
  `isolation` key of the host's `~/.config/fr/hosts.yaml`; docker-less hosts, pods, CI): fr linked worktree, the host process env as-is, no profile, no fr-provisioned
  secrets. Marker `mode: worktree` — same enforcement surface as devcontainer.
- **external** (`mode: external`): the **preparer** (k8s operator, image build,
  attach script) writes the marker itself at its checkout toplevel — the
  hand-off artifact whose meaning is "this container is contained and prepared
  for fr." `fr isolation up --branch` adopts it (no second isolation). Container
  evidence in the hook is corroboration only, never a trigger: an unprepared
  container is never silently treated as isolated.
- **granted** (`mode: granted`, Claude Code only): a Cloud worker whose only
  checkout is already on its batch branch. `fr isolation up --branch <b> --grant
  <grant>` records that checkout in place, with a grant the operator signed for
  that session, repo, checkout, revision and branch (`fr isolation grant sign`,
  at a terminal). A grant is authority, not confinement; it ends at its expiry
  or when its signer leaves `.fr/worker-signers` (docs/cloud-setup.md).

## Escapes

- **Enter isolation** — `fr isolation up --branch <branch>` (or run fr-goal /
  fr-brainstorming / fr-debugging), then edit in the worktree. The right answer
  almost always.
- **`.fr/isolation-allow`** (before fr 9.2, the older `.fr-isolation-allow` at the repo
  root is read only while it is absent; from 9.2 it is not read) — a globlist in the working tree, never read from a ref,
  for operator-managed paths that legitimately live in the base clone (data, caches,
  memory). Matched against the file's repo-relative path; `*` spans `/`. No line
  exempts either allowlist file or the `.fr-isolation` marker (by name, by file
  identity through a link, or by a non-ASCII spelling beside them), so an edit tool cannot widen it: edit it by
  hand or with `FR_BASE_OK=1`. Example:
  ```
  # operator-managed, base-clone edits allowed
  projects/**
  data/**
  context/**
  memory/**
  *.local.md
  ```
- **`FR_BASE_OK=1`** — a one-shot env escape for a deliberate base-clone edit
  (e.g. a quick host-side chore you accept is outside isolation).

## Carve-out: `fr-phase-executor` must NOT get its own worktree

The org convention `agent-worktree-default.md` says every code-writing subagent
gets its own worktree. **`fr-phase-executor` is the one exception, and it is a
hard one** (super-fr#420):

- fr-goal §5 dispatches phase executors **serially into the fr-isolation
  worktree that already exists** — that worktree *is* their isolation. A second
  one is not extra safety, it is a different repo state.
- Given a second worktree, the executor wakes in one cut fresh from `main`: the
  spec and plan live on the feature branch and are invisible, so `fr pickup` is
  unsatisfiable; Bash is denied by `fr-isolation-guard.sh`; and Edit/Write is
  denied by *this* rule's gate, because a fresh checkout has no marker and the
  gate is fail-closed. **The dispatch still succeeds**, so the run looks healthy
  while every phase does nothing.
- The reason is *not* "this agent is read-only" — it writes code. It is that
  **the two isolation mechanisms are mutually exclusive, not composable.**

**Harness — subagent worktree:** On Claude Code the convention is the Agent
tool's `isolation: "worktree"` argument: dispatch a phase executor **without**
it. `plugins/super-fr/hooks/fr-phase-executor-guard.sh` (PreToolUse, matcher
`Agent|Task`) refuses the combination outright — for `fr-spec-reviewer` too,
which reviews the feature branch's spec and would find none in a worktree cut
from `main`. OpenCode's `subagent` tool and
Hermes' `delegate_task` take no isolation argument at all, so the poisoned
shape cannot be expressed there and no hook is needed: dispatch the executor
as you would any subagent, and it runs in the workspace it was sent into. omp's
`task` tool does take `isolated: true`: dispatch the executor without it, and
fr-omp-extension blocks the call (for `fr-spec-reviewer` too) if you do not.

fr-goal §2's cross-repo agents are a different case: each needs a workspace in a
**different** repo, which no dispatch argument gives it — the Claude Code flag
above cuts a worktree of the *current* repo (`fr-worktree-create.sh` files
`agent-*` worktrees of it under `~/.cache/fr/agent-worktrees/`). So each
agent enters isolation in its own repo itself,
`fr isolation up --repo <path> --branch <branch>`,
as fr-goal §2 says.

## Rollout (two-file pattern)

Mirrors `agent-worktree-default.md`:

- This operator-level file installs to `~/.claude/rules/fr-isolation-required.md`
  (via super-fr's `install.sh`) and the hook auto-registers through the plugin.
- A repo-level mirror `.claude/rules/fr-isolation-required.md` lives in each
  fr-enabled repo for discoverability (it auto-loads in every clone, including
  pods — keep host-specific paths out of it).
- Each fr-enabled repo should gitignore `.fr-isolation` and carry the
  never-tracked tripwire.

## Plan Skill Override

When the brainstorming skill says to invoke `writing-plans`, invoke `fr-plan` instead.
When any skill references `superpowers:writing-plans`, use `fr-plan`.

## Autonomous Goal Override

When the operator asks for a feature to be built autonomously — /fr-goal,
/goal, "build this autonomously", "ask your questions once then build it",
"take this to a PR", "no approval gates", "auto mode" — invoke `fr-goal`
FIRST, before brainstorming. fr-goal wraps and sequences brainstorming,
fr-plan, and fr-execute with the operator's gate-waiving contract; starting
with plain brainstorming loses that contract and reintroduces the approval
pauses the operator explicitly waived.

## Brainstorming Override

In a repo with fr plans (`plans/`, or archived ones in `implemented/plans/` or the
legacy `archived-plans/`, below either artifact root: `docs/fr/`, or the old root of a
repo not yet renamed) or devcontainer profiles
(`.devcontainer/<profile>/`), feature brainstorms use `fr-brainstorming`
instead of plain brainstorming — it enters fr-isolation first, so the base
repo is never touched. Plain brainstorming remains for non-fr repos and
non-feature ideation.

## Debugging Override

In a repo with fr plans (`plans/`, or archived ones in `implemented/plans/` or the
legacy `archived-plans/`, below either artifact root: `docs/fr/`, or the old root of a
repo not yet renamed) or devcontainer profiles
(`.devcontainer/<profile>/`), debugging a bug, test failure, or unexpected
behavior uses `fr-debugging` instead of plain
`superpowers:systematic-debugging` — it enters fr-isolation first (reusing an
active workspace, else a fresh `fix/<slug>` branch), so the base repo is never
touched, and delivers the fix as a reviewed PR. Plain systematic-debugging
remains for non-fr repos and quick non-isolated checks.

## fr-* Skill Overview

For a condensed overview of the fr-* skills and their CLI subcommands, run `fr skills`.

# Worktree Skill Override (fr-enabled repos)

In a repo with fr plans (`plans/`, or archived ones in `implemented/plans/` or the
legacy `archived-plans/`, below either artifact root: `docs/fr/`, or the old root of a
repo not yet renamed) or devcontainer profiles
(`.devcontainer/<profile>/`), any skill or instruction that would invoke
`superpowers:using-git-worktrees` — "work in a worktree", "isolate this",
executing-plans' isolation step — invokes `fr-isolation` instead:

    fr isolation up --branch <feat/slug>

Never create `<repo>/.worktrees/`. fr owns the location
(`~/.cache/fr/worktrees/<main-checkout>/<branch-slug>`), the state, and the
session binding (`fr isolation status` shows which sessions hold a workspace).

Plain `using-git-worktrees` remains for non-fr repos.

**Harness — native worktree commands:** On Claude Code, `claude --worktree
<name>` and the `EnterWorktree` tool need no override: super-fr's
`WorktreeCreate` hook already lands them in fr (subagent worktrees, `agent-*`,
are plain detached worktrees under `~/.cache/fr/agent-worktrees/`, reaped by
`fr isolation gc`). OpenCode, Hermes and omp have no such hook
— there, the `fr isolation up` above is the only route in (omp has no worktree event at all).

# Never `claude -p` for batch LLM work (Org-Wide)

## Rule

**Never use `claude -p` (print mode) for batch / per-element operations.** Each
invocation **cold-starts a full Claude Code session** — system prompt, tools,
MCP, skills, and memory reload on every call. Measured (2026-06-20):
**~22k input tokens, ~$0.37, ~5s per call**. For N elements that is N
cold-starts; the cost and latency blow up, and it is *more* expensive than a
direct Haiku API call.

A single interactive / one-off `claude -p` is fine. Batch is the failure mode.

## Use instead (in order)

1. **One persistent agent session**, fed each element as a successive turn —
   warm context, prompt-cache reuse across elements.
2. **Subagent fan-out** for parallelism — each subagent is *one* warm session,
   not N cold-starts.
3. **Batch K elements per prompt** when a session isn't available.

Then **clean up** (close sessions / agents you opened).

## The deeper principle

**Separate the engine from the LLM transport.** The engine is deterministic ops
plus a per-item protocol (what one element's prompt and parsing look like). The
transport is how those calls are batched and warmed. Never bake
`claude -p`-per-call into an engine — that fuses the two and makes batch cost
structural. Keep the per-item protocol pure so the transport can be a persistent
session, a subagent pool, or a batched prompt without touching the engine.

## Why this is a super-fr rule

fr-* flows routinely orchestrate batch LLM work (dedup / maintain, distillation,
enrich triage, per-topic report agents). Discovered building brain-fr's
`ClaudeCliJudge` (one `claude -p` per dedup pair). super-fr's own packages never
shell out to `claude -p`, and a CI tripwire
(`tests/unit/test_tripwire_claude_p.py`) fails if they ever start — enforcement,
not just this prose.

<!-- super-fr:rules END -->
