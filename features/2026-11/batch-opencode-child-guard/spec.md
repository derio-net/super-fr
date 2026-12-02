---
fr_schema: 3
---
# OpenCode plugin: child sessions are gated by their ancestors' pipeline sentinel

Issues: derio-net/super-fr#1591.

## Background

On Claude Code a subagent's tool calls carry the parent session's `session_id` in the hook
input, so the bash guards (`plugins/super-fr/hooks/fr-isolation-guard.sh:45-49`,
`fr-merged-pr-push-guard.sh:22-26`) read the parent's sentinel and gate the subagent like the
session that dispatched it. On OpenCode 2 a dispatched subagent is a separate CHILD session
with its own id and a `parentID` (the session store's `session_v2.parent_id`; fr itself walks
that link to the root for `OPENCODE_SESSION_ID`, see `parity.yaml`'s `run-session-identity`).

The OpenCode plugin keys everything by the event's own session id:

- the shell gate returns early when `sentinelPath(sessionID)` is not a file
  (`packages/fr-opencode-plugin/src/guard.ts:184-190`);
- the merged-PR push guard does the same (`src/push.ts:60-66`);
- the sentinel writer arms only the session that completed the pipeline skill
  (`src/sentinel.ts:209-228`).

So a child session never has a sentinel of its own, and neither guard ever fires for it, in
any directory: a subagent dispatched by an armed fr-goal session can run any command in the
base clone, and push from a branch whose PR already merged. Found as `s-r6` in the
2026-11-19 consumer-followups spec review, out of scope there.

The plugin already looks sessions up: `src/session.ts`'s `createSessionDirectoryResolver`
calls `ctx.session.get({sessionID})` with a 2 s bound and a process-wide cache
(`sharedSessionDirectories()`), and `src/claim.ts:73-86` reads `parentID` off the same
lookup. That `parentID` reaches the plugin on OpenCode 2.x has not been observed live from
the hook path (`parity.yaml`, `dispatch-holder-identity`: "neither the blocking behaviour nor
the claim has been re-observed live" on 2.x); the local OpenCode 2.4.2 store holds child
sessions with `parent_id` set.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | When a `shell` call's own session has no pipeline sentinel, the OpenCode shell gate judges it with the sentinel of the nearest ancestor session (parent, grandparent, …) that has one, with the same decision, message, liveness refresh and heal it applies to that ancestor's own calls. |
| R2 | The merged-PR push guard follows the same rule: a child's `git push` is judged while an ancestor's sentinel exists. |
| R3 | A session's own sentinel, when present, is used before any ancestor's, and a session with neither its own nor an ancestor's sentinel is not gated, as today. |
| R4 | The ancestor walk reads `parentID` through `ctx.session.get`, each lookup bounded at 2 s, at most 16 hops, stopping on a cycle. Parent links are cached process-wide (shared across plugin reloads); a failed or timed-out lookup is not cached. |
| R5 | A failed, timed-out or malformed lookup ends the walk with the ancestors found so far; when none of those holds a sentinel the call is allowed (fail open), as every other ambiguity in the guards is. Nothing in the walk throws out of the hook. |
| R6 | The walk adds no `ctx.session.get` call of its own for the event's session: the directory lookup the hook already makes records that answer's `parentID` in the parents cache, and the walk starts from it. A session that holds its own sentinel walks nothing, and no session walks while the sentinel directory holds no `*.json` file. Each further ancestor costs at most one bounded lookup until it is cached, so the worst case per shell call stays one 2 s timeout for the event's session (as today) plus one per uncached ancestor. |
| R7 | When a CHILD session completes a pipeline skill in a base clone, the sentinel is written under its ROOT session's id (the last ancestor of a completed walk), matching Claude Code, where the subagent shares the root's session id. When the walk does not reach a root (a failed lookup), the sentinel is written under the session's own id, as today. The file's shape, lock, carry and worktree rules are unchanged. |
| R7a | Because only a top-level session is ever bound (`bind.ts` skips children), a root-keyed sentinel is the one the root's `fr isolation up`/`attach` stamps, `fr isolation down` clears through the root's binding, and the heal retires. A fallback sentinel keyed by the child is never stamped: it gates only that child (as today) and is removed by the 48 h gc or `down --all`. |
| R7b | A child that completes a pipeline skill in ANOTHER repo's base clone re-points the root's sentinel to that repo, dropping the root's stamped workspaces and disarming the root in its own repo, exactly as one Claude Code session invoking the skill there would. A child in the same repo re-arms and refreshes the root's sentinel, carrying its live workspaces. |
| R8 | `parity.yaml`'s OpenCode notes for `fr-isolation-guard`, `fr-merged-pr-push-guard` and `fr-pipeline-sentinel` say that child sessions are gated through their ancestors and that this was not observed live on 2.x at merge. |

## Design shape

```
packages/fr-opencode-plugin/
  src/session.ts     + createSessionAncestry({session, timeoutMs, cache}) -> (id) => Promise<{ancestors: string[], complete: boolean}>
                     + sharedSessionParents()   process-wide id -> parentID ("" = root) cache
  src/sentinel.ts    + armedSession(id, ancestors) -> id | undefined   own sentinel first, then nearest ancestor
                     ~ writePipelineSentinel(event, cwd, key?)          key = root id when the walk completed
  src/index.ts       ~ execute.before (shell): gateID = own id if armed, else armedSession(ancestors)
                       decideShell(command, cwd, gateID) ; decidePush(command, cwd, gateID)
                     ~ execute.after (skill completed): key = complete ? root : own id
  src/session.ts     ~ createSessionDirectoryResolver also records parentID into sharedSessionParents()
  src/guard.ts         unchanged decision; called with the gating session's id
  src/push.ts          unchanged decision; called with the gating session's id
  test/ancestry.test.ts   + walk, cache, timeout, cycle, hop cap
  test/session-gates.test.ts ~ child refused in base clone via parent's sentinel; push refused; root writer
packages/fr/src/fr/harness/parity.yaml   ~ three OpenCode scope notes (R8)
docs/reference/install.md                ~ what the OpenCode plugin gates: child sessions too (it covers src/**)
```

```
child shell call ──► own sentinel? ──yes──► guard(own id)
                        │no
                        ▼
                 walk parentID (cached, 2 s/lookup, ≤16 hops)
                        │
          nearest ancestor with sentinel? ──yes──► guard(ancestor id)
                        │no / lookup failed
                        ▼
                      allow
```

## Design

**Ancestry (`session.ts`).** `createSessionAncestry` returns, for a session id, its ancestors in
order (parent first) and whether the walk reached a root. `createSessionDirectoryResolver`, which
the hook already calls for every shell call, writes each answered lookup's `parentID` (or `""` for
a root) into the same parents cache, so the first hop is normally a cache hit (R6). Each hop asks the cache first; on a
miss it calls `ctx.session.get({sessionID})` raced against a 2 s timer (the pattern
`createSessionDirectoryResolver` already uses, including swallowing a late rejection). An answer
whose `id` is not the asked id, or that is not an object, is a failed lookup. A `parentID` that is
a non-empty string is the next hop; anything else marks a root (cached as `""`). The walk stops at
16 hops or on an id it has already seen, reporting `complete: false`. Only answered lookups are
cached, in a `globalThis` map keyed by `Symbol.for("super-fr.fr-opencode-plugin.session.parents")`,
shared like `sharedSessionDirectories()`. The function never rejects.

**Choosing the gating session (`sentinel.ts`, `index.ts`).** `armedSession(id, ancestors)` returns
`id` when `sentinelPath(id)` is a file, else the first ancestor whose sentinel is a file, else
`undefined`. In `execute.before` for `shell`, the hook first stats the own sentinel; only when it
is absent, and the sentinel directory holds at least one `*.json` file, does it walk (R6). It then calls the existing `decideShell` and `decidePush` with the
chosen id, or with the own id when none was chosen (they then find no sentinel and allow, R3).
`guard.ts` and `push.ts` keep their decision code; the captured verdict table
(`tests/fixtures/hooks/guard-verdicts.yaml`) still holds, since it is keyed by sentinel content,
not by which session owns it.

**The writer (`sentinel.ts`).** `writePipelineSentinel` gains an optional `key` argument: the id
the file is named by. The hook passes the root id when the walk completed and the session is a
child, else the event's own id. Everything else (the worktree skip, gc, lock, carry, tmp+rename)
runs on the keyed path. A child that arms its root also arms the root's own shell calls, and every
sibling child's, through R1.

Root keying is also what keeps the sentinel's lifecycle working, because fr finds a sentinel by
session id: `stamp_sentinel_workspace` (`packages/fr/src/fr/isolation/types.py:400-448`) stamps the
sentinel named by the bound session, and `clear_workspace_sentinels` (`types.py:485-536`, the
stem-in-ids match at `:528`) clears those named by the workspace's bound sessions
(`commands/isolation_cmd.py:768-777`). Only top-level sessions are bound (`bind.ts:101-109`), so a
root-keyed sentinel is stamped by the root's `up`/`attach`, cleared by its `down`, and retired by
the heal (`guard.ts:122-153`) once its workspaces are gone (R7a). The fallback sentinel keyed by a
child is never stamped, so it stays fresh: it gates that child alone, as today, and only the 48 h
gc or `down --all` removes it.

The carry rule itself is unchanged, but it now acts across sessions (R7b): the writer carries live
workspaces only when the new `repo_root` equals the file's (`sentinel.ts:236-245`). A child that
runs a pipeline skill in another repo's base clone (sessions follow `location.directory`) therefore
replaces the root's sentinel with one for that repo, dropping its stamped workspaces and disarming
the root in its first repo. This is what Claude Code does when its one session invokes the skill in
a second repo, and the operator chose that parity (`q2-writer-root`).

**Failure posture.** Every failure in the walk (no `get`, a rejection, a timeout, a bad answer)
yields the ancestors found so far with `complete: false`; the guards then allow unless one of
those holds a sentinel (R5). This matches the guards' existing fail-open posture and the
operator's decision.

## Out of scope

- Claude Code and Hermes: Claude Code already shares the session id with subagents; Hermes has no
  child-session concept in these hooks.
- The edit gate (`gate()` in `index.ts`): it judges by the target file's workspace marker, never by
  a sentinel, so children are already gated there.
- Binding: `bind.ts` keeps skipping child sessions (the bash hook's `agent_id` rule).

## Verification

strategy: none
gate: tester

The bun suite (`opencode-plugin-test` CI job) proves the walk, the choice of gating session, the
writer's key and the fail-open paths against a fake session API; the Python side
(`tests/unit/test_sentinel_lifecycle.py`) keeps the sentinel's shape. Whether OpenCode 2.x hands
`parentID` to the plugin for a child calling the hook can only be shown in a live session, so both
rows are walked post-merge and the tester gate holds the close-out until they are.

- opencode-child-guard-ci: none — the bun suite in CI (`opencode-plugin-test`) and `tests/unit/test_sentinel_lifecycle.py` verify it; no install-time behaviour
- opencode-child-shell-guard: live — only a real OpenCode 2.x child session shows `ctx.session.get` returning `parentID` on the hook path
- opencode-child-sentinel-root: live — the same: the writer's root key depends on the live parent link

## Test Plan

- pre-merge — CI: the bun suite drives the hook with a fake session API: a child's base-clone shell call is refused through its parent's and its grandparent's sentinel, and allowed from a worktree; its `git push` from a merged-PR branch is refused (R1, R2) (row `opencode-child-guard-ci`).
- pre-merge — CI: own sentinel before an ancestor's; no sentinel anywhere allows; the walk's 16-hop cap, cycle stop, parents cache shared across reloads, failures not cached; a timed-out, rejected, late-rejected or foreign-id lookup allows without throwing (R3-R5) (row `opencode-child-guard-ci`).
- pre-merge — CI: an armed session walks nothing, an empty sentinel directory walks nothing, and the walk's first hop reuses the directory lookup's answer, so the event's session is fetched once (R6) (row `opencode-child-guard-ci`).
- pre-merge — CI: a child's completed pipeline skill writes the sentinel under the root id; an incomplete walk writes under its own id; a child in another repo replaces the root's sentinel, one in the same repo carries its workspaces; `tests/unit/test_sentinel_lifecycle.py` keeps the shape (R7, R7a, R7b) (row `opencode-child-guard-ci`).

- post-merge — operator-driven: in a real OpenCode 2.x session in an fr-enabled base clone, invoke `fr-brainstorming` (arming the session), then have it dispatch a subagent that runs `git status` in the base clone: the subagent's call is refused with the fr-isolation message, and the same command led by `cd <worktree> &&` is allowed; then, on a branch whose PR is merged, the subagent's `git push` from the workspace is refused by the push guard (row `opencode-child-shell-guard`).
- post-merge — operator-driven: in a fresh top-level session, dispatch a subagent that invokes `fr-brainstorming` in the base clone: `~/.cache/fr/sentinels/` gains a file named by the TOP-LEVEL session id, and the top-level session's own base-clone `git status` is then refused (row `opencode-child-sentinel-root`).

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-01-opencode-child-guard | `derio-net/super-fr` | `2026-12-01-opencode-child-guard` | — |
