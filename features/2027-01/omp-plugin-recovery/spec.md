---
fr_schema: 4
---
# omp sessions keep working across a super-fr upgrade

On 2027-01-02 an upgrade from 11.21.1 to 11.22.0 ran while omp wave workers were open. omp keeps
each plugin version in its own directory and deletes the old one when it upgrades. A running
session remembers the directory it started with, so its next `fr-spec-reviewer` dispatch failed
with `Unknown agent "fr-spec-reviewer"`. Restoring the old files by hand got it going again.

This feature gives omp a plugin directory whose path does not change between releases, so running
sessions keep finding fr's agents, skills and rules. The installer never looks at running sessions.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | After `install.sh` upgrades super-fr under a running omp session that started on the fixed path, that session's next dispatch of an fr agent succeeds and uses the newly installed agent file, with no retry, reload or restart. |
| R2 | The installer gives omp a copy of the plugin whose version is always `current`, in both the catalog and `plugin.json`. The copy's `hooks/VERSION` file holds the real release, and fr's omp extension reads its release from there. |
| R3 | The installer moves an existing versioned omp install to the fixed path by itself. During that one move it prints how an already running session recovers: the operator runs `/reload keep`, which restores everything; or, with no operator there, the agent reads `skill://fr-goal` and repeats the failed dispatch. The message says that after the second way new subagents run without fr's rules until the session is reloaded. |
| R4 | The installer does not list, inspect or message running sessions, and does not keep old plugin versions for them. |
| R5 | `/reload` and `/reload keep` leave the session's workspace binding in place. Ending the session still removes it. |
| R6 | Every subagent gets fr's shipped rules even when the plugin directory is missing or being replaced at that moment. |
| R7 | When the installed release differs from the one the running extension was loaded from, the session keeps working with its loaded guards and the status line says so, asking for `/reload keep` when convenient. The notice appears by the session's next tool call or turn after the upgrade, and goes away once the extension is reloaded. |
| R8 | `install.sh --uninstall` removes the omp plugin, its marketplace and the copy made for omp. |
| R9 | `docs/omp.md` describes the fixed path, the notice, what `/reload keep` refreshes, and how a session recovers from `Unknown agent` for an fr agent. |

## Design shape

```text
scripts/install.sh                       # omp section
  ~ build ~/.cache/fr/omp/marketplace    # + copy of the plugin, version: current, hooks/VERSION: <release>
  ~ registered at the old source?        # + marketplace remove, add, then plugin upgrade
                                         # + print the recovery steps, on this move only
  ~ --uninstall                          # + remove the copy
packages/fr-omp-extension/src/
  ~ release.ts                           # hooks/VERSION first, then the current lookup
  ~ index.ts
      createExtension                    # + read the loaded release; cache the rules for all sessions
      session_shutdown                   # + reason "reload" keeps the binding
      tool_result, before_agent_start    # + notice when hooks/VERSION differs from the loaded release
packages/fr-omp-extension/test/          # + release, reload, rules and notice tests (CI)
tests/integration/test_install_omp.py    # + copy, move, message and uninstall tests (CI, stub omp)
tests/scenarios/
  + omp-upgrade-live.sh                  # real omp, scripted model, upgrade during the session
~ docs/omp.md
```

## Design

### What omp does today

Measured on omp 19.9.2 with the real CLI, a copy of this plugin and a scripted model, in a
throwaway `HOME`. Each case was one session with an external upgrade in the middle.

| After the upgrade | Versioned directory | Version `current` |
|---|---|---|
| next `fr-spec-reviewer` dispatch | `Unknown agent`, refused in preflight | runs, new agent file |
| dispatch after reading `skill://fr-goal` | runs, new agent file | runs, new agent file |
| fr rules in the new subagent | missing | present, new text |

omp documents that reinstalling the same version replaces the content of that version's directory.
The refresh caused by reading a skill is not documented; only R3's one-time message relies on it.
It brings back agents and skills, not the extension, so a session that recovers this way still
runs the old extension, whose rules directory is gone.

### Fixed path (R1, R2, R4)

`install.sh` builds the omp copy from the marketplace clone it already makes, then registers that
copy with omp instead of the clone. Claude Code's registration does not change. omp's directory
name comes from the version, so `current` gives one path for good. This is the approach
`install.sh` already takes for Claude Code (super-fr#938).

omp's own "upgrade all" compares catalog versions, and `current` always equals `current`, so only
`install.sh` upgrades the plugin. Someone who adds the GitHub marketplace to omp directly still
gets a versioned directory; that route is out of scope.

`plugin.json` has to say `current`, not only the catalog. omp's documentation says the catalog
version names the directory, but for a local source like ours 19.9.2 takes `plugin.json`'s.
Measured both ways: catalog `current` with `plugin.json` at `2.0.0` gave a `2.0.0` directory, and
the reverse gave `current`. The catalog says `current` too, so the two cannot disagree.

The real release therefore moves to `hooks/VERSION`. fr's shell library already falls back to that
file when `plugin.json` holds no release number, so one file serves both readers. `release.ts`
reads it first. Without that, `current` is unreadable as a release and the extension's transition
gate would rely on its "unreadable counts as ended" fallback.

### One-time move (R3)

omp refuses to add a marketplace whose name exists, so the installer removes the marketplace, adds
the new source and upgrades the plugin. Measured: removing the marketplace leaves the plugin
installed, and the upgrade then replaces the versioned directory with `current`. A session that
is open during this move hits the old failure once, which is what the printed message is for. The
message appears only on that install.

### Binding across a reload (R5)

omp sends `session_shutdown` for a reload too, with `reason: "reload"`. The extension currently
detaches on every shutdown of a main session. It will skip the detach for that reason only. This
was read from the 19.9.2 source, not yet observed, so the plan starts by capturing the real event.

### Rules (R6)

omp runs the extension's factory again for each subagent, and the rules are cached inside that
factory, so each subagent reads them from disk again. A missing directory counts as "no rules".

The cache moves up into `createExtension`, which runs once when the module loads, so every session
of the process shares it and the `rulesDir` test option still works. The rules are read there.
Only a complete, non-empty read is kept: a missing or empty directory, or a file that could not be
read, is tried again at the next session or turn, as an incomplete read is today. So a load that
lands while omp swaps the directory cannot leave the process without rules. Once kept, the rules
change only on a reload, like the guards.

### Notice (R7)

The extension remembers the release it was loaded from and compares it with `hooks/VERSION` on
disk in the main session's `tool_result` (any tool) and `before_agent_start`. Today's status
refreshes are not enough: they run at session start and after a command that binds a workspace, so
a worker upgraded mid-run might never reach one. The check is one small file read, and the status
line is rewritten only when the answer changes. A `hooks/VERSION` that cannot be read shows no
notice.

Agents and skills are already new at that point; only the guards and rules are from the older
release. Nothing is blocked. The accepted risk is that a guard fix in the new release does not
apply to that session until someone reloads it.

### Held work

No run state changes. `Unknown agent` comes from omp's preflight, before any child exists, so the
issued ticket is unused and repeating the same dispatch is not a duplicate.

### Not chosen

- **Scanning running sessions or keeping old versions for them:** too invasive, and the operator
  rejected it.
- **An automatic hint on the `Unknown agent` error:** after the one-time move the failure it
  handles should not come back, so the installer message is enough.
- **Holding dispatches until a reload:** every upgrade would stall every worker that is mid-run.
- **`omp plugin link`:** it loads through a route that does not translate Claude tool names in
  agent files.

### Risks

- A dispatch that lands while omp swaps the directory may still fail. The window was not measured.
  Repeating the dispatch is safe.
- Whether `/reload keep` loads the new extension code from the unchanged path is not measured. The
  plan measures it first, with the scenario step named under Verification. If it does not, a
  restart takes the place of `/reload keep` in the notice (R7), the installer's message (R3) and
  the page (R9), and "reloaded" in R7 then means restarted.

### Upstream

Proposed to omp separately, and not needed by this feature: before reporting an unknown agent,
`task` should read the installed plugins again, as skill lookup already does.

## Verification

strategy: candidate

The walk runs `tests/scenarios/omp-upgrade-live.sh` and needs `omp` on the host. CI does not install
it, so there the scenario is skipped, and a skip is not proof. One step upgrades the plugin, runs
`/reload keep` in a real terminal session and checks that the code now running is the new release's
and that the session is still bound.

CI guards the parts that need no omp:

| Part | Test in CI |
|---|---|
| release read from `hooks/VERSION` (R2) | `packages/fr-omp-extension/test/` |
| binding kept for `reason: "reload"`, dropped otherwise (R5) | `packages/fr-omp-extension/test/session.test.ts` |
| rules shared, kept when the directory disappears, retried when empty or incomplete (R6) | `packages/fr-omp-extension/test/session.test.ts` |
| notice shown from a tool result and from a turn, and gone when the releases match (R7) | `packages/fr-omp-extension/test/session.test.ts` |
| copy and both versions, the move and its one-time message, uninstall (R2, R3, R8) | `tests/integration/test_install_omp.py`, with its stub omp |

R9 is a page, which a scenario cannot prove. `fr docs check` and the `docs-accuracy` lens check it,
also where the `omp-fixed-path-move` row mentions the page.

## Test Plan

Nothing to walk: the candidate walk proves the behaviour with a real omp before the merge, and the docs check and the docs-accuracy lens cover the page.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2027-01-omp-plugin-recovery--omp-upgrade | `derio-net/super-fr` | `2027-01-omp-plugin-recovery--omp-upgrade` | — |
