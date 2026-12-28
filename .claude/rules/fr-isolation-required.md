# fr-isolation Required — repo mirror

In this fr-enabled repo (a `.devcontainer/<profile>/` profile, a
`plans/` directory, or a plan archive, `implemented/plans/` or the legacy
`archived-plans/`, below either artifact root, `docs/fr/` or the not-yet-renamed
`docs/superpowers/`, qualifies a repo), edits to tracked source/docs belong **inside an
fr-isolation workspace**, never the base clone. A super-fr edit gate enforces
this: it allows the edit only when a valid `.fr-isolation` marker sits at the
repo toplevel, checked by the marker's `mode`:

- `worktree` (devcontainer or host-worktree mode) → toplevel must be a real
  linked worktree, with HEAD still on the marker's `branch` (a detached HEAD
  is fine; another branch checked out is drift: edits are denied, the shell
  stays open for `git switch <registered>`, and gc will not reap it).
- under quiet or stealth, the placement's own write targets are allowed by
  structure: the repo's `fr` worktree (linked, at the path fr computes, on branch
  `fr`, the switch quiet), its `fr-config` worktree (the sibling on branch
  `fr-config`, a tree of only `.fr/`: the repo's configuration), a stealth tracking
  clone a valid stealth workspace's marker names, and that workspace's configuration
  clone (`stealth--*-config`, a tree of only `<target-dir>/.fr/`). fr's own changes
  there reach the configuration branch as a pull request that fr opens; only the
  forge's rule on that branch stops a direct push. `fr settings paths --shell`
  gives the directories.
- `external` (preparer-adopted container) → toplevel match **plus** container
  evidence (`/.dockerenv`, `/run/.containerenv`, or `$KUBERNETES_SERVICE_HOST`),
  so a marker forged on a bare host or copied to the base clone never validates.
- `granted` (a Claude Code Cloud worker's own checkout) → the Claude Code edit,
  shell and approval guards only, while the operator's signed grant holds for this session, repo, checkout
  and branch, from a signer listed in both the verified and the last fetched
  `.fr/worker-signers`; drift refuses edits and keeps the shell open. OpenCode,
  omp and Hermes refuse it; no Cloud variable or container file stands in for it.

**Harness — edit gate:** Claude Code runs it as the PreToolUse hook
`fr-isolation-required.sh` on Edit / Write / MultiEdit / NotebookEdit (Bash is
the sibling `fr-isolation-guard.sh`'s, while a pipeline is live). OpenCode (2.x
only) runs it in the `fr-opencode-plugin`'s `execute.before` hook on every
file-writing tool call, and judges the `shell` tool's whole command line there
with the bash guard's decision: a base-repo command during a live pipeline is
refused. Hermes
runs it as a `pre_tool_call` hook on `write_file` / `patch`, installed by
`fr hermes install` — not on `terminal` / `execute_code`, whose writes only the
sibling bash guard sees (git/gh mutations alone). omp's `fr-omp-extension` runs the
same decision from its `tool_call` handler on `write`, every `edit` mode and `ast_edit`
(also nested in `bash`), judges `bash` and the operator's own shell command with the bash
guard's decision, and refuses `eval` (which names no path) in a base clone while a pipeline
is live. Outside a live pipeline, shell writes are the gap on every harness: make edits
with the edit tools.

`fr isolation up` selects the mode (`FR_ISOLATION_TARGET=worktree`, or `worktree` as
the `isolation` key of `~/.config/fr/hosts.yaml`, for a docker-less host; a preparer-written `external` marker is adopted as-is;
`--grant <grant>` adopts a Cloud worker's checkout in place) and
writes the marker; devcontainer mode is the default.

**Scope.** fr-isolation answers one question — *is this fr work happening in an
fr-enabled repo's base clone instead of its workspace?* — and is silent on
everything else. Not in a git repo, or not fr-enabled → allowed. The same holds
when `git` itself cannot be resolved: there is no toplevel to judge, so the
edit gate allows — its one fail-open, stated once at load by the OpenCode plugin
(gh#1221); the shell guards still deny for a live pipeline they cannot place.
It is **not** a
filesystem sandbox or a credential boundary: `~/.ssh`, `~/.aws` and friends are
outside its scope (including when `$HOME` is a dotfiles git repo, which is not
fr-enabled), and a session with no active pipeline sentinel is ungated by the
bash guard entirely. Protecting those paths is the harness permission layer's
job (`permissions.deny` in `~/.claude/settings.json`), not fr's. Session
bindings (`fr isolation attach`, `up --session`) are traceability for the edit
gate — it reads the marker, never a binding. Two others do read it. `fr isolation gc`
keeps a workspace whose bound session was active in the last 48 hours. For the Bash guard,
binding adds the workspace to the session's pipeline sentinel, and the guard
heals (retires) a sentinel only once every workspace it lists is gone, so a
session that never bound stays armed after its workspace is reaped.

**The transition ends in fr 9.2.** From the 9.2 release (or earlier with
`FR_OLD_PATHS=refuse`) the gate no longer reads the old allowlist `.fr-isolation-allow`,
takes no placement from the old switch `origin/fr:settings.yaml`, and says nothing about two
differing switches or `fr settings sync`. A repo with only the old switch stays fr-enabled
(its base clone stays gated) but is never quiet, so its worktrees are no write targets.
`fr migrate artifacts --yes` moves the old forms at every version.

To work here:

- Enter isolation — `fr isolation up --branch <branch>` (or run fr-goal /
  fr-brainstorming / fr-debugging) and edit in the worktree.
- For base-clone paths that are operator-managed (data, caches, memory), list
  them in `.fr/isolation-allow` (before fr 9.2, `.fr-isolation-allow` at the root while
  it is absent; from 9.2 it is not read; `*` spans `/`). No line exempts either allowlist file or
  the `.fr-isolation` marker, under any name.
- For a deliberate one-off base edit, set `FR_BASE_OK=1`.

**Carve-out — `fr-phase-executor` must NOT get its own worktree.** The org
`agent-worktree-default` convention says every code-writing subagent gets its
own worktree; this one agent is the exception, because fr-goal §5 runs phase executors serially *inside the
fr-isolation worktree that already exists* — that worktree IS their isolation,
and the two mechanisms don't compose. Given one, the executor wakes in a
fresh worktree cut from `main` where the spec/plan are invisible and every
Bash/Edit call is denied, yet the dispatch succeeds, so the run looks healthy
while nothing happens (super-fr#420). fr-goal §2's cross-repo agents are a
different case: each needs a workspace in a *different* repo, which no dispatch
argument gives it (the Claude Code flag cuts a worktree of the current repo), so
each enters isolation there itself with
`fr isolation up --repo <path> --branch <branch>`.

**Harness — subagent worktree:** On Claude Code the second worktree is the Agent
tool's `isolation: "worktree"` argument: dispatch the executor without it, and
`fr-phase-executor-guard.sh` refuses it if you do not (it refuses the flag for
the read-only `fr-spec-reviewer` too: the spec it reviews is invisible from
`main`). OpenCode's `subagent` tool and
Hermes' `delegate_task` take no isolation argument, so there is nothing to
refuse: dispatch the executor as any subagent, into the existing workspace. omp's
`task` tool does take `isolated: true`: dispatch the executor without it, and
`fr-omp-extension` blocks the call (for `fr-spec-reviewer` too) if you do not.

`.fr-isolation` is gitignored and must never be committed (a CI tripwire
enforces this). Full rationale and the operator-level install live in the
shipped rule `~/.claude/rules/fr-isolation-required.md` (super-fr). This mirror
is intentionally host-neutral so it is safe to auto-load in every clone,
including devcontainer pods.
