---
fr_schema: 3
---
# Push settings gate — every product-repo writer reads git.push and git.pr

Issues: derio-net/super-fr#1770, derio-net/super-fr#1769 (batch `push-settings-gate`).

## Background

`git.push` and `git.pr` (`packages/fr/src/fr/settings/model.py:259`, class `Git`) take
`auto` (the default) or `ask`. Placement stealth forces both to `ask`
(`settings/load.py:33`, `STEALTH_GIT`; spec `2026-11-28-alacarte-settings`, epic decision
D7): under stealth, code reaches the target only after the operator confirms. The help text
of `git.push` says "fr asks before every push".

Three writers read them today, all through `fr.git_policy.ask.require_approval`
(`git_policy/ask.py:179`), which records the approval as a decision in the run's own journal
and verifies it against the session transcript: `fr push` (`commands/push_cmd.py:238`),
`fr pr create` (`commands/pr_cmd.py:164`) and the configuration-change PR
(`config/change.py:240`, `_approve`; its PR is opened at `config/change.py:89`,
`_forge_open_pr`). Seven operator-typed writers push a branch or open a PR on the product
repo outside any run and read neither setting:

| Writer | Writes | Where |
|---|---|---|
| `fr placement move` | the copy-back branch, the removal branch | `placement/move.py:294` `_push_product`, reached only through `_push_branch` (`:285`), which also pushes quiet's `fr` (`:758`) and the switch (`:1219`) |
| `fr placement migrate-branch` | the workspace's product branch (never under stealth) | `placement/drift.py:348`, `:509` (`push_product_branch`) |
| `fr triage batch adopt --yes` | publishes the new branch, opens the PR | `triage/batch_adopt.py:376` (`publish_branch`), `:347` (`create_pr`) |
| `fr triage batch closeout --yes` | the close-out branch and its PR | `triage/batch_closeout.py:476` (`tree.push`), `:477` (`pr_create`) |
| `fr debt archive-pr --yes` | pushes the sweep branch, opens or refreshes its PR | `commands/debt_cmd.py:631` (`_push`), `:682` (`create_pr`) |
| `fr ops gate` | pushes the ops branch at the end of every stage from 3 on and after a refresh merge, opens the housekeeping PR | `ops/gate.py:620` (`Gate.publish`), `:701-721` (`finish`), `:1923` (`push_branch`), `:1945`/`:1991` (`archive_and_publish`, `pr_create`); `commands/ops_gate_cmd.py:123` (`OpsWorkspace.push`) |
| `fr tester gate` | the same shared ops-branch push and housekeeping PR | `commands/tester_cmd.py:38`, `tester/gate.py:473` (`push_branch`), `:482` (`archive_and_publish`) |

So a stealth repo, where `ask` is forced, can have `fr placement move` push branches to its
target without asking (#1770), and a repo that chose `ask` gets it from three writers only
(#1769). None of the seven runs inside a run, so `require_approval` cannot serve them: there
is no run journal to record the approval in.

The triage driver writes unattended: the queue's slot pushes and landing
(`triage/queue_exec.py:687`, `land_push`), the close-outs it starts, and the per-wave export
(`triage/wave_driver_export.py:285`, `:293`). `fr settings check` and `fr run start` refuse
`git.push: ask` with a driven triage scope (`settings/check.py:165`, rule
`push-ask-with-driven-triage`), but that rule reads only `post_merge`, `export`, `version`
and `post_merge_restart` (`settings/check.py:49`, `DRIVEN_TRIAGE_KEYS`): a scope whose
`.fr/triage.yaml` sets only `queue:` lands on a stealth target with no question and no
refusal, and the driver itself never reads the settings.

`fr.ops.apply.TtyPrompt` (`ops/apply.py:65`) already asks the operator on `/dev/tty`, which
an agent's piped input cannot answer, and `has_terminal` (`artifacts/trigger.py:316`,
`is_interactive`) says whether there is a terminal to ask on. The ops gate and the tester
gate already hold one (`commands/ops_gate_cmd.py:39`, `commands/tester_cmd.py:115`).

`tests/unit/test_tripwire_product_push.py` pins every function that runs `git push` under
`packages/*/src`, by module and function, in groups. It says nothing about the git policy,
and nothing pins the PR-creation call sites. Several pinned functions are shared by callers
that would ask differently: `push_product_branch` is reached from `fr push` (journal),
`fr placement move` and `fr placement migrate-branch`.

The operator's direction, given before the question round: stealth never pushes to its target
without interactive approval; quiet, which keeps fr's churn off the product's branches, stays
autonomous (its settings default to `auto`, and quiet's own `fr` and `fr-config` branches are
fr's bookkeeping, not product code).

## Requirements

| ID | Requirement |
|---|---|
| R1 | One remote-write gate decides every product-repo write an operator-typed command makes outside a run. Each write is a push of a named branch or the opening of a PR from a named head. A write whose setting (`git.push` for a push, `git.pr` for a PR) is `auto` proceeds without a question. The first write of an invocation whose setting is `ask` asks the operator once, on the terminal (`/dev/tty`), naming every write the invocation will or may make that asks; only `y` or `yes` proceeds, and that answer covers the rest of the same invocation. A declined question refuses with exit 2, writing nothing more. |
| R2 | With no terminal (an agent's shell, CI, a pipe), a write that asks is refused before it is made, exit 2, with a message naming the setting, the writes, and that the operator runs the same command at a terminal. An exit 0 skip replaces the refusal only where R6 says so. |
| R3 | `fr placement move` reads the effective settings once, when the move starts. A move whose source or destination placement is stealth treats both `git.push` and `git.pr` as `ask`. Each push of a product-side branch (the copy-back branch, the removal branch) passes the gate; a refused push leaves the move resumable, and re-running it at a terminal continues it. Pushes of quiet's `fr` and `fr-config` branches and commits to the stealth tracking repo are not gated. |
| R4 | `fr placement migrate-branch` passes its push of the product branch through the gate. |
| R5 | `fr triage batch adopt --yes` and `fr triage batch closeout --yes` pass their branch push and PR creation through the gate. Without `--yes`, adopt's preview says which of its writes would ask. |
| R6 | `fr debt archive-pr --yes` passes its push and, when no PR exists yet, its PR creation through the gate (refreshing an existing PR's body is no PR creation). With no terminal and any of those writes asking, it pushes nothing, opens nothing, prints why and the command to run at a terminal, and exits 0, so the scheduled CI job stays green. |
| R7 | `fr ops gate` and `fr tester gate` pass their ops-branch pushes and their housekeeping PR through the gate, asking through the prompt port each already holds: at most once per invocation, at its first push, naming the ops-branch push and the housekeeping PR. |
| R8 | The triage driver (`fr triage batch drive`, `fr triage drive pass`) and the queue in the foreground (`fr triage batch merge`) write nothing to a repo whose effective settings, read from the checkout they push from, say `ask` for `git.push` or `git.pr`: no slot push, no landing, no close-out, no export. They report that repo held with the reason, and the rest of the scope proceeds. `push-ask-with-driven-triage` counts `queue` as a driven key, so `fr settings check` and `fr run start` name the conflict too. |
| R9 | Every function under `packages/*/src` that runs `git push` (the sites the product-push tripwire finds) and every caller of a forge client's `create_pr` / `pr_create` outside the forge clients declares its git-policy posture in one registry in `fr.git_policy`: `run-ask` (the journal-and-transcript approval), `terminal-ask` (the remote-write gate), `unattended-refused` (R8), `exempt` with a non-empty reason, or `shared` with the list of its callers, each with its own posture. A tripwire fails a site or caller with no declaration, a declaration naming nothing it finds, an `exempt` with no reason, and a `shared` site whose caller list differs from the functions that call it. |
| R10 | The help text of `git.push` and `git.pr`, and the operator pages that describe them (`docs/explainers/01-fr-goal.md`, "Asking before a push or a pull request"; `docs/explainers/fr-debugging.md`, the stealth paragraph), say which commands ask and how: through the run's journal for `fr push`, `fr pr create` and configuration changes; on the terminal for the commands of R3–R7; and that the unattended driver refuses under `ask`. |

## Design shape

```
packages/fr/src/fr/git_policy/
  writer.py        + RemoteWrite(kind: push|pr, target)
                   + RemoteWriteGate(settings, prompt, *, on_no_terminal)   # one per invocation
                       .approve(writes, may=more)  auto -> proceed
                                                   ask + terminal -> ask once, then approved
                                                   ask + no terminal -> refuse | skip (debt)
                   + refuse_unattended_under_ask(root) -> reason | None     # R8
  sites.py         + WRITE_SITES: {(module, qualname): Posture}
                       run-ask | terminal-ask | unattended-refused | exempt(reason) | shared(callers)
  ask.py             (unchanged)
packages/fr/src/fr/placement/
  move.py          ~ move(): settings once, stealth at either end -> ask; _push_product: gate
  drift.py         ~ migrate-branch product push: gate
packages/fr/src/fr/triage/
  batch_adopt.py   ~ gate before publish + create_pr; preview names asks
  batch_closeout.py~ gate before tree.push + pr_create (operator-typed closeout)
  queue_exec.py, wave_driver_export.py, wave_driver_*  ~ refuse_unattended_under_ask -> repo held
packages/fr/src/fr/commands/debt_cmd.py   ~ gate push (+ create_pr); no terminal -> notice, exit 0
packages/fr/src/fr/ops/gate.py, tester/gate.py, commands/{ops_gate,tester}_cmd.py
                   ~ one gate per invocation through gate.prompt, at the first publish
packages/fr/src/fr/settings/
  model.py         ~ Git.push/.pr help text names the asking commands
  check.py         ~ DRIVEN_TRIAGE_KEYS + queue
tests/unit/test_tripwire_product_push.py  ~ push sites + PR callers == WRITE_SITES; shared callers
docs/explainers/01-fr-goal.md, fr-debugging.md   ~ which commands ask, and how
```

## Design

### A. The remote-write gate (R1, R2)

`fr.git_policy.writer` holds `RemoteWrite` (frozen: `kind` `push` or `pr`, and the branch or
head it names) and `RemoteWriteGate`, built once per command invocation from the effective
settings, a prompt port and `on_no_terminal` (`refuse` or `skip`). The prompt port is the
shape `fr.ops.apply.Prompt` already has (`has_terminal`, `confirm`); production passes
`TtyPrompt()`, tests a fake.

`approve(writes)` is called immediately before each write. Writes whose setting is `auto`
pass at once, so a repo on `auto` (every quiet repo unless the operator chose otherwise, and
super-fr itself) behaves exactly as today. The first call that holds an asking write asks
one question naming every asking write the caller declares for the invocation (the caller
passes what it knows will follow: adopt passes the publish and the PR, the ops gate the
ops-branch push and the housekeeping PR), for example `fr asks before it writes to the remote
(git.push: ask): push branch chore/fr-placement-move-to-quiet to origin`. `y`/`yes` marks the
gate approved for the rest of the invocation; any other answer raises the refusal. Without a
terminal it raises the refusal (R2), or under `skip` returns a skip the caller reports (R6).
The refusal is one exception type each command turns into its own exit-2 message.

### B. Placement (R3, R4)

`move()` loads the effective settings once (`fr.settings.load_settings`) before its first step
and builds the gate; when the source or the destination placement is stealth, both settings
are `ask`, whatever the file says. `_push_product`, the one function `_push_branch` sends
product branches to, calls `approve` before `push_product_branch`; its refusal becomes a
`MoveError` saying the move stopped before the push and that re-running `fr placement move
--to <to>` at a terminal continues it (every move step is idempotent and resumable).
`_push_fr_branch` and the stealth copy's `commit_and_push` to the tracking repo are not
gated. `fr placement migrate-branch` builds a gate the same way and calls it before each of
its product-branch pushes (`placement/drift.py:348`, `:509`); under stealth it pushes no
product branch, so it never asks there.

### C. Triage verbs (R5)

`adopt_batch` builds its step list before writing; with `--yes` it calls `approve` before the
publish and before `_create`, declaring both, so the operator is asked once. Without `--yes`
the preview adds one line per asking write (`asks first: git.push: ask`). The close-out verb
(`fr triage batch closeout --yes`) calls `approve` before `tree.push` and `pr_create` in
`batch_closeout.py`, through a gate its command passes in; the driver passes none and is
covered by §E instead.

### D. Debt sweep (R6)

`archive_pr_cmd` reads whether a PR already exists before pushing, then calls `approve` with
the push and, when no PR exists, the PR creation, under `skip`. A skip prints `fr debt:
git.push: ask (or git.pr: ask): the sweep pushes and opens nothing unattended; run fr debt
archive-pr --yes at a terminal`, pushes nothing, opens nothing and exits 0.

### E. Ops and tester gates (R7)

Both gates already run at the operator's terminal with a `TtyPrompt`. Each invocation builds
one gate from that prompt and hands it to the `Gate`; `Gate.publish`, `push_branch` and
`archive_and_publish` call `approve` before their push or `pr_create`, declaring the
ops-branch push and the housekeeping PR. The first publish of the invocation (stage 3, a
refresh merge, or the archive stage, whichever comes first) asks; every later push of the
same invocation is covered. A rerun asks again.

### F. The unattended driver under ask (R8)

`refuse_unattended_under_ask(root)` returns a reason when the effective settings at `root`
say `ask` for `git.push` or `git.pr`, else `None`. The driver calls it with the checkout of
each repo before that repo's slot pushes and landing (`queue_exec`), its close-outs and its
export. A reason makes the repo held: the queue shows it `queue-held` with the reason (the
state a repo with no `queue.ci` already gets), a close-out stays owed with the reason, and the
export is skipped with a warning; other repos of the scope proceed. `fr triage batch merge`
runs the same engine in the foreground and is held the same way: the queue lands
unattended by design, and under `ask` the operator lands by hand. `DRIVEN_TRIAGE_KEYS` gains
`queue`, so `fr settings check` and `fr run start` report a queue scope under `ask` as well.

### G. The posture registry and its tripwire (R9)

`fr.git_policy.sites.WRITE_SITES` maps `(module, qualified function)` to a `Posture`. Its
keys are exactly the push sites the tripwire's scanner finds and the functions that call
`create_pr(` / `pr_create(` outside the forge client modules. Postures:

- `shared(callers)` for a site reached by callers that ask differently: `push_product_branch`
  (callers `fr.commands.push_cmd.push_cmd` run-ask, the move's `_push_product` terminal-ask,
  migrate-branch's two pushers terminal-ask), and the ops gate's `Gate.publish`,
  `push_branch` and `archive_and_publish` (callers the ops and tester gates, terminal-ask).
  The tripwire computes, from the syntax tree, every function that references the shared
  site's name and requires that set to equal the declared callers.
- `run-ask`: `pr_cmd.create_cmd`, `config.change._forge_open_pr`.
- `terminal-ask`: adopt's publish and create, the close-out's push and PR, the debt sweep's
  push and PR, `OpsWorkspace.push`.
- `unattended-refused`: the queue's pushes, the export's push and PR.
- `exempt(reason)`: quiet's `fr`/`fr-config` pushers and `config.change.open_change`'s push of
  `fr-config-change/*` (fr's own bookkeeping branches); the tracking repo's CAS ref pushes
  (not the product repo).

The test's group sets are folded into the registry, so there is one list, in `fr.git_policy`.

### H. Words (R10)

`Git.push` and `Git.pr` help text: `ask` asks before every push (or PR) fr makes on the
product repo: `fr push`, `fr pr create` and configuration changes through the run's journal;
`fr placement move`/`migrate-branch`, `fr triage batch adopt`/`closeout`, `fr debt
archive-pr`, `fr ops gate` and `fr tester gate` on the terminal; the unattended triage driver
writes nothing to such a repo. `01-fr-goal.md`'s "Asking before a push or a pull request" and
`fr-debugging.md`'s stealth paragraph say the same.

## Verification

strategy: candidate
- push-gate-placement-move: candidate — the scenario installs the candidate, sets `git.push: ask` in a fixture repo with a bare origin, runs `fr placement move --to quiet` with no terminal, and sees it refuse before the removal branch is pushed (origin has no `chore/fr-placement-move-to-quiet`), while the same move under `auto` pushes it
- push-gate-terminal-writers: none — the terminal question needs a tty a scenario cannot provide; unit tests with a fake prompt cover migrate-branch, adopt, close-out, the debt sweep, the ops and tester gates and the help text in CI
- push-gate-driver-held: none — unit tests over the driver's ports cover a repo held under ask in CI
- push-gate-site-postures: none — the tripwire is the proof and runs in CI
gate: developer

## Out of scope

- `fr push`, `fr pr create` and configuration changes keep the journal-and-transcript approval
  unchanged.
- Forge writes that are neither a push nor a PR creation (batch adopt's remote branch delete,
  PR comments and closes) are outside `git.push`/`git.pr` today.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-30-push-settings-gate | `derio-net/super-fr` | `2026-11-30-push-settings-gate` | — |
