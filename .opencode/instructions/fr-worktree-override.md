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
