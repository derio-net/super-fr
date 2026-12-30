---
name: fr-isolation
description: >
  Run work in an isolated workspace: git worktree + devcontainer, driven through
  the `fr isolation` CLI (exec-bridge). Use when feature work must not touch the
  base repo, when fr-brainstorming or fr-goal needs a workspace, when the operator
  says "isolate this" / "run it in the container", or to clean up after a merged
  PR. devcontainer mode needs a profile; host/external modes are docker-less.
---

# fr-isolation

A workspace contract, not just a worktree: a git worktree OUTSIDE the repo (`~/.cache/fr/worktrees/<main-checkout>/<branch>`),
commands in the profile's devcontainer, base repo untouched while the run is live. Plain shell, any agent or human.

**Announce at start:** "I'm using fr-isolation to run this work isolated."

## Hard requirements

- Inside a git repo. **devcontainer mode** (default) needs ≥1 profile (`.devcontainer/<profile>/devcontainer.json`); missing →
  exit 2 pointing at fr-init. NEVER proceed unisolated; offer the fr-init interview (pause, resume).
- **host-worktree** (`FR_ISOLATION_TARGET=worktree`, else `worktree` as the `isolation` key of the host's `~/.config/fr/hosts.yaml`, which refuses a named `--profile`; docker-less; the default in a Claude Code cloud session): host env as-is, NO profile/secrets; restart/stats refuse, stop/rebuild no-op.
- **external** mode (valid preparer-written `.fr-isolation` marker, `mode:external`): fr adopts the container's checkout — `up --branch`
  ensures the branch in place; restart/stop/rebuild/stats refuse, gc reports (the container's owner runs them).
- Any other `FR_ISOLATION_TARGET` value fails closed (`devcontainer|worktree`). **It selects the mode at `up` only:** every later command
  follows the workspace's recorded mode, so agents, hooks and fresh shells need no env (a host file reaches a dispatched session, a variable does not); only `up`, `gc`'s sweep and a reaped `verify-merge` read it.

## Lifecycle

```bash
fr isolation up --branch <b> [--profile <name>] [--session <id>] [--print-path]  # worktree + container; --print-path: last stdout line = path
fr isolation exec --branch <b> -- CMD ...                                         # every build/test/run; resumes a stopped container
fr isolation status [--branch ...] [--session <id>] [--format json] [--stats] [--push-check]  # state + bound sessions
fr isolation attach|detach --session <id> [--repo <path>] [--branch ...]         # bind/unbind a harness session
fr isolation restart [--branch ...] [--force]                                     # bounce a wedged container, worktree kept
fr isolation stop [--branch ...]                                                  # free a container's resources; everything else kept
fr isolation rebuild [--branch ...] [--no-cache]                                  # recreate the container from the (changed) profile
fr isolation down --branch <b> | --worktree <path> | --all [--dry-run] [--yes] [--force] [--no-preserve]  # teardown; --all lists blast radius first
fr isolation gc [--repo <path>] [--dry-run] [--format json]                       # reconcile fr-owned workspaces, ALL three modes
```

- `up` (devcontainer mode) resolves the profile (flag → repo default from `.fr/profiles.yaml` in the configuration space → sole profile), creates the
  worktree under the MAIN checkout's name (even from inside another worktree), ensures the host secrets env-file, starts the container
  with the base repo's `.git` mounted at the same absolute path. Re-running `up` on a live workspace keeps its record and sessions. **Stealth (`mode=stealth`, spec `2026-11-04-repo-feature-settings` R24):** `up --stealth <tracking-repo>@<branch>` (from the target) or `up --target <path>` (from a clone of the tracking repo) records `placement: stealth` and the tracking ref in the state and the marker; fr's artifacts then live in a clone of the tracking repo at `~/.cache/fr/worktrees/<repo>/stealth--<slug>`, below `<host>--<owner>--<repo>/features/<id>/`. An unreachable tracking repo, a missing branch, or a tracking repo more visible than the target is refused before anything is written. `--resume <run-id>` resumes a stealth run on another host, reconciled with the target's pushed code. A stealth run pushes with `fr push` and opens its one draft PR with `fr pr create` only; it never writes the target's forge.

| Situation (the container is disposable, the worktree is the work) | Verb | Worktree, uncommitted files, run record | In-container installs |
|---|---|---|---|
| wedged container | `restart` | kept | kept |
| pause the work, free RAM/CPU | `stop`; the next `exec` resumes it (stderr notice) | kept | kept |
| profile changed (feature, image, env) | `rebuild` (`--no-cache` for a clean image) | kept | lost (container recreated) |
| different profile, or the work is done | `down` (+ `up --profile <p>`); mid-work that needs `--force`, so only the operator can ask for it | worktree removed; uncommitted files lost except fr's records under `docs/fr/` (preserved) | lost |

- **Branch base (#322, #438):** a local `<B>` is reused (behind/diverged from `origin/<B>` → `WARNING`, never rebased); else an existing
  `origin/<B>` is fetched and checked out; else a NEW branch is cut from freshly-fetched `origin/<default>`, never the base repo's HEAD. `--base
  <ref>` = verbatim, no fetch (`--base HEAD` forks the checkout); `--no-fetch` = LOCAL refs. No remote → local HEAD + `WARNING`; origin unreachable
  → the last-fetched `origin/<B>` or a cold start, each with a `WARNING`; `origin/<B>` present but unfetchable with no local ref, or `--base` beside
  an existing `origin/<B>` → refused (exit 2).
- **Recorded landings (#2351):** a branch may carry the commits its checkout must contain (`branch.<B>.fr-requires = <full sha> <label>` in the
  clone's git config; `git branch -D` drops it; unreadable → refused, never "no record"). `up --requires <full sha>` (repeatable) adds to it,
  then checks; the addition stays. While a record exists, `up` (every mode) and `fr run start` refuse (exit 2) a new, reused or resumed
  checkout lacking one, and a new branch from local HEAD because origin failed; a refusal makes/switches no branch or worktree and changes no
  file in a checkout. **Follow the printed numbered steps**: fetch origin's default branch by name (`--unshallow` when shallow), then merge it
  in the workspace, in a worktree at the named path then removed, or in the external checkout (on the branch, `switch -c` when new); a new
  branch waits until origin holds every landing; on a conflict resolve and commit there; nothing deleted, origin never written. Then run the
  same command again (`up`: with the printed `--requires` added, and without a `--base` that lacks them). A wrong landing comes out alone
  with the printed `git config --local --unset-all` line. No record → as before.

## Exec-bridge discipline

- EVERY build/test/lint/run command goes through `fr isolation exec -- ...`; edit in the host-visible worktree.
- Devcontainers see only the profile env-file (`~/.config/fr/secrets/<repo>/<profile>.env`), NO SSH identity (#377).
  ALL git-host I/O (push/fetch, PR/MR creation, `gh`/`glab`/`tea` reads in `status`/`down`/`gc`) runs on the HOST outside `exec`; `status --push-check` previews.
- `fr-merged-pr-push-guard.sh` denies pushes to a `MERGED`/`CLOSED` PR's branch (#320). Cherry-pick onto `main` or a fresh PR.
- `fr-approval-guard.sh` refuses a session on a run `gh pr merge`, `gh pr ready` and adding `approved-fr`, `preapproved-fr` or a pass label (removing a gate's hold too): those are the operator's.
- Never run base commands. When cwd resets to base each call, use `cd <worktree> && …` for host git/gh.
  The guard allows a leading `cd` under `~/.cache/fr/worktrees` / temp (#279); `/add-dir` (#281) persists a bare `cd`.
- `up` writes the gitignored `.fr-isolation` marker the `fr-isolation-required` PreToolUse hook checks; `down` removes it (#328).
  Base edits are blocked (`FR_BASE_OK=1` / `.fr/isolation-allow` escape in the governed checkout under every placement; the old root `.fr-isolation-allow` is read while it is absent).
- **Selective commits on omp:** during a pipeline `eval` is refused at base. A shell `cd`, binding or `commit.draft(repo=…)` cannot move it.
  Finish open operator gates in that session or stop and report them. Keep the existing workspace (`fr isolation status --branch <branch>`), files, journal and run.
  Have the operator start a **new** host session with `omp --cwd <worktree>` (absolute path), not `--resume`, which can restore base.
  Verify directory, marker and branch. Review prior edits including untracked files; explicitly select only intended changes in `commit.draft()`.
  Do not replay verified decisions or claim an unrecorded answer from another session.

## Session bindings (traceability)

Which harness session holds which workspace: traceability, plus `gc`'s live-session hold (below); the edit gate never reads a binding. `attach` records
`{session_id, harness, attached_at}` in the workspace state (source of truth) plus a derived index `~/.cache/fr/sessions/<id>.json`
(`FR_SESSIONS_DIR`; keys `session_id, harness, repo_root, branch, worktree, profile, attached_at`), one binding per session.
`up --session` binds in the same call; `down` detaches everyone AFTER a successful teardown (a refused `down` keeps bindings);
`gc` prunes stale indexes. Claude transports (plugin hooks, always exit 0): `fr-session-bind.sh` (PostToolUse Bash; parses
`fr isolation up|exec …`, leading `cd` folded), `fr-session-unbind.sh` (SessionEnd), `fr-worktree-create.sh` (`claude --worktree` /
`EnterWorktree` → `up --session --print-path`, branch `wt/<name>`; `agent-*` go detached and locked to `~/.cache/fr/agent-worktrees/<repo>/`,
reaped by `gc` once finished and clean), `fr-worktree-remove.sh` (`down --worktree`; a refusal keeps the workspace). Hermes has no bind transport yet.

**Status line** (spec 2026-09-14): `scripts/fr-statusline-segment.sh` answers "which branch, and is this session in fr-isolation?" —
shell+jq+git, never fr. Input: status-line JSON on stdin, or `--cwd <dir>` (no stdin). A live binding wins; else the cwd's branch, `fr`
when the cwd's toplevel is an fr workspace. `--format plain` (state `fr`/`none`, `branch: <b>`/ `no branch`, `worktree: <path>`/`no
fr-isolation`), `ansi` (the two rows, green when fr, purple when not), `oneline` (`fr:<branch>`/`<branch>`, 40-char slot). The v1 `iso:`
hint and worktree gauge are gone. **Claude Code:** set `statusLine.command` to `bash
~/.claude/plugins/cache/derio-net--super-fr/super-fr/current/scripts/fr-statusline-claude.sh`, symlink it (`ln -s <that path>
~/.claude/statusline.sh`; the script finds the segment next to its real file), or in your own script: `rows=$(printf '%s' "$data" | bash
<scripts>/fr-statusline-segment.sh --format ansi)`, line 2 = row 1 + ` | ~/cwd`, line 3 = row 2. **Hermes:** pending
NousResearch/hermes-agent#109596 — `display.status_bar.fields: [..., custom]`, `custom_command: "bash <super-fr
checkout>/plugins/super-fr/scripts/fr-statusline-segment.sh --format oneline --cwd ."` (`fr hermes install` copies hooks only, not
scripts). **OpenCode:** no status-line hook (anomalyco/opencode#37464); run `--format oneline --cwd <dir>` from a tmux/herdr status bar.

## Cleanup contract — worktree + container PERSIST after PR creation (back-loaded manual phases push there)

- **gc auto-reconciles merged work, in every mode.** Fires detached on every `up`/`down` (host-wide, no daemon, ≤1 stale): tears down MERGED-PR and content-merged
  workspaces, retires state records whose worktree is gone, removes empty repo folders + stale session indexes, and (devcontainer only) reaps orphaned containers / `vsc-*` images.
  Never touched: open-PR, dirty or no-PR work, a branch that only moved along main, a workspace reopened after its branch landed (until new work in it lands), a quiet/stealth feature root no finished run covers, and (even merged) a workspace whose bound session was active in the last 48 h (`down` removes it). The background sweep names each workspace in `~/.cache/fr/isolation-gc.log` before removing it. **external** only reports.
- **Ownership boundary.** gc acts only where fr ownership is provable (state record, cache, label); a foreign `git worktree add` is invisible.
- **Post-merge cleanup is `fr pickup --branch <b>`'s brief** (verify-merge, archive, commit/push, PR; built from git alone), ending in **`down`, the immediate lever — never run alone in its place**: it verifies container + worktree gone before dropping state (never leaked);
  refuses an open PR, a dirty worktree (#435), content not on `origin/<default>` (#467).
- **`--force` is operator-requested-and-informed only.** It bypasses all three. An agent must never reach for it on its own initiative — only after
  the operator asks — and first names what would be destroyed: `git worktree remove --force` drops the worktree and fr's record; the branch
  and its commits stay; uncommitted changes do not, except fr's records under `docs/fr/` (run cursor, journals), preserved unless
  `--no-preserve`. Restore is additive, only when the next `up --branch` re-creates the worktree: a file changed since teardown is a reported
  conflict (copy kept); recorded deletions are reported, never re-applied; an unrelated re-created branch gets nothing (set aside). A
  refusal names the active run it would end. **Prose with no tripwire.**

## Recovery (#341) and failure handling

- **Wedged or broken container:** `restart [--force]` (installs kept), then `rebuild` (worktree kept) — never `down --force` + `up`.
- **Orphaned pipeline sentinel** (base commands denied, no workspace to `cd` into): the guard heals **per sentinel** — once EVERY workspace
  the session bound is gone it retires that one and fails open (#472); unbound (fresh/legacy) stays armed (#529). `down --all` is repo-wide: `--dry-run` first; another session's workspace needs `--yes`.
- `devcontainer up` failures surface verbatim (missing Docker, a broken profile, an absent secrets file): report and stop, never degrade to a weaker mode.
