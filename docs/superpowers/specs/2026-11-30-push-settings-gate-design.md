---
fr_schema: 3
---
# Push settings gate — every product-repo writer reads git.push and git.pr

Issues: derio-net/super-fr#1770, derio-net/super-fr#1769 (batch `push-settings-gate`).

## Background

`git.push` and `git.pr` (`packages/fr/src/fr/settings/model.py:259`, class `Git`) take
`auto` (the default) or `ask`. Placement stealth forces both to `ask` (spec
`2026-11-28-alacarte-settings`, epic decision D7): under stealth, code reaches the target
only after the operator confirms. The help text of `git.push` says "fr asks before every
push".

Only two writers read them today. `fr push` (`commands/push_cmd.py:237`) and `fr pr create`
(`commands/pr_cmd.py:163`) call `fr.git_policy.ask.require_approval`, which records the
approval as a decision in the run's own journal and verifies it against the session
transcript. Both run inside a run. Five other writers push a branch or open a PR on the
product repo and read neither setting:

| Writer | Writes | Where |
|---|---|---|
| `fr placement move` | the copy-back branch, the removal branch | `placement/move.py:294` (`_push_product`), called at `:885` and `:1335` |
| `fr triage batch adopt --yes` | publishes the new branch, opens the PR | `triage/batch_adopt.py:376` (`publish_branch`), `:347` (`create_pr`) |
| `fr debt archive-pr --yes` | pushes the sweep branch, opens or refreshes its PR | `commands/debt_cmd.py:631` (`_push`), `:682` (`create_pr`) |
| `fr ops gate` | pushes the ops branch, opens its PR | `commands/ops_gate_cmd.py:123` (`OpsWorkspace.push`), `ops/gate.py:1991` (`pr_create`) |

So a stealth repo, where `ask` is forced, can have `fr placement move` push branches to
its target without asking (#1770), and a repo that chose `ask` gets it from two commands
only (#1769). None of the five runs inside a run, so `require_approval` cannot serve them:
there is no run journal to record the approval in.

`fr.ops.apply.TtyPrompt` (`ops/apply.py:65`) already asks the operator on `/dev/tty`,
which an agent's piped input cannot answer, and `has_terminal` (the artifact gate's
`is_interactive`) says whether there is a terminal to ask on. The ops gate already uses it
(`commands/ops_gate_cmd.py:39`).

`tests/unit/test_tripwire_product_push.py` pins every `git push` site under `packages/*/src`
by module and function, in groups (the product pusher, quiet's branches, the tracking repo's
refs, fr-owned bot branches, the queue). It says nothing about the git policy, and nothing
pins the PR-creation call sites.

The operator's direction, given before the question round: stealth never pushes to its
target without interactive approval; quiet, which keeps fr's churn off the product's
branches, stays autonomous (its settings default to `auto`, and quiet's own `fr` and
`fr-config` branches are fr's bookkeeping, not product code).

## Requirements

| ID | Requirement |
|---|---|
| R1 | One function, the remote-write gate, decides every product-repo write made outside a run. It takes the writes a command is about to make (each a push of a named branch, or the opening of a PR from a named head) and the effective settings. A write whose setting (`git.push` for a push, `git.pr` for a PR) is `auto` proceeds without a question. When any write's setting is `ask`, the gate asks the operator once, on the terminal (`/dev/tty`), naming every write that asks; only `y` or `yes` proceeds. A declined question refuses with exit 2 and nothing written. |
| R2 | With no terminal (`has_terminal` false: an agent's shell, CI, a pipe), a write that asks is refused before anything is written, exit 2, with a message naming the setting, the writes, and that the operator runs the same command at a terminal. An exit 0 skip replaces the refusal only where R5 says so. |
| R3 | `fr placement move` reads the effective settings once, when the move starts. A move whose source or destination placement is stealth treats both `git.push` and `git.pr` as `ask`. Each push of a product-side branch (the copy-back branch, the removal branch) passes the gate first; a refused push leaves the move resumable, and re-running the move at a terminal continues it. Pushes of quiet's `fr` and `fr-config` branches and commits to the stealth tracking repo are not gated. |
| R4 | `fr triage batch adopt --yes` passes its branch publish (a push) and its PR creation through the gate once, before the first write of its step list, naming only the writes that step list will make. Without `--yes` its preview says which of those writes would ask. |
| R5 | `fr debt archive-pr --yes` passes its push and, when no PR exists yet, its PR creation through the gate (refreshing an existing PR's body is no PR creation). With no terminal and any of those writes asking, it pushes nothing, opens nothing, prints why and the command to run at a terminal, and exits 0, so the scheduled CI job stays green. |
| R6 | `fr ops gate` passes its push of the ops branch and its PR creation through the gate, asking through the gate's own prompt port (the `TtyPrompt` it already holds). |
| R7 | Every site under `packages/*/src` that pushes to a git remote (the sites the product-push tripwire finds) or calls a forge client's `create_pr` / `pr_create` (outside the forge clients themselves) declares its git-policy posture in one registry in `fr.git_policy`: `run-ask` (approval through the run's journal and transcript: `fr push`, `fr pr create`), `terminal-ask` (through the remote-write gate), or `exempt` with a non-empty reason. A tripwire fails a site with no declaration, a declaration naming no site, and an exempt site with no reason. |
| R8 | The help text of `git.push` and `git.pr`, and the operator docs that describe them, say which commands ask and how: through the run's journal for `fr push` and `fr pr create`, on the terminal for the commands of R3–R6, and that unattended writers (the triage driver, the queue) are exempt. |

## Design shape

```
packages/fr/src/fr/git_policy/
  writer.py        + RemoteWrite(kind: push|pr, target), Prompt port,
                     approve_remote_writes(writes, settings, prompt, *, on_no_terminal)
                       auto everywhere      -> proceed, no question
                       any ask, terminal    -> one question naming the asking writes
                       any ask, no terminal -> refuse (exit 2) | skip (debt, exit 0)
  sites.py         + WRITE_SITES: {(module, qualname): Posture}
                       run-ask | terminal-ask | exempt(reason)
  ask.py             (unchanged: fr push / fr pr create keep the journal approval)
packages/fr/src/fr/placement/move.py
  move()           ~ read settings once at start; stealth at either end -> ask
  _push_product()  ~ gate before push_product_branch (copy-back, removal)
packages/fr/src/fr/triage/batch_adopt.py
  adopt_batch()    ~ gate once before step 7 (publish + create_pr); preview names asks
packages/fr/src/fr/commands/debt_cmd.py
  archive_pr_cmd() ~ gate push (+ create_pr if no PR); no terminal -> notice, exit 0
packages/fr/src/fr/ops/gate.py, commands/ops_gate_cmd.py
  push / pr_create ~ gate through gate.prompt
packages/fr/src/fr/settings/model.py
  Git.push/.pr     ~ help text names the asking commands
tests/unit/test_tripwire_product_push.py
                   ~ every push site and PR-creation site has a WRITE_SITES posture
```

## Design

### A. The remote-write gate (R1, R2)

`fr.git_policy.writer` holds `RemoteWrite` (a frozen record: `kind` `push` or `pr`, and the
branch or head it names), and `approve_remote_writes(writes, settings, prompt, *,
on_no_terminal)`. The prompt port is the shape `fr.ops.apply.Prompt` already has
(`has_terminal`, `confirm`); production callers pass `TtyPrompt()`, tests pass a fake.

The function picks the writes whose setting is `ask`. None: it returns at once, asking
nothing, so a repo on `auto` (every quiet repo unless the operator chose otherwise) behaves
exactly as today. Otherwise, with a terminal it asks one question naming each asking write,
for example `fr asks before it writes to the remote (git.push: ask): push branch
chore/fr-placement-move-to-quiet to origin`, and a declined question raises the refusal.
Without a terminal it raises the refusal (R2), or, when the caller passes
`on_no_terminal="skip"`, returns a skip that the caller reports (R5). The refusal is one
exception type that each command turns into its own exit-2 message; nothing is written
before the gate returns.

One question per command, not one per write: a command that pushes a branch and opens its
PR asks once, naming both.

### B. Placement move (R3)

`move()` loads the effective settings once (`fr.settings.load`) before its first step and
keeps the `git.push` and `git.pr` values on its context. When the source or the destination
placement is stealth, both are `ask`, whatever the settings say: stealth's target receives
nothing unapproved, in either direction. `_push_product` calls the gate with one push before
`push_product_branch`; its refusal becomes a `MoveError` saying the move stopped before the
push and that re-running `fr placement move --to <to>` at a terminal continues it (every
move step is already idempotent and resumable). `_push_fr_branch` (quiet's `fr` and
`fr-config`) and the stealth copy's `commit_and_push` to the tracking repo are not product
writes and are not gated.

### C. Triage batch adopt (R4)

`adopt_batch` builds its step list (§A.7 of spec `2026-09-25-triage-batches`) before writing.
With `--yes`, it collects the writes that list holds (`publish <new>` is a push of `<new>`,
`_create` a PR from `<new>`) and calls the gate once before the first step; a refusal goes
through `ports.fail`. Without `--yes`, the preview adds one line per asking write
(`asks first: git.push: ask`). `fr triage batch adopt` is operator-typed; the unattended
driver does not call it.

### D. Debt sweep (R5)

`archive_pr_cmd` reads whether a PR already exists before pushing, then calls the gate with
the push and, when no PR exists, the PR creation, `on_no_terminal="skip"`. A skip prints
`fr debt: git.push: ask (or git.pr: ask): the sweep pushes and opens nothing unattended; run
fr debt archive-pr --yes at a terminal`, pushes nothing, opens nothing and exits 0. With a
terminal the operator answers the gate's question as everywhere else.

### E. Ops gate (R6)

The ops gate's stage that pushes the ops branch and the stage that opens its PR call the
gate with `gate.prompt` before the write. The ops gate already runs at the operator's
terminal and refuses a non-interactive context, so this adds one question, and only when the
setting is `ask`.

### F. The posture registry and its tripwire (R7)

`fr.git_policy.sites.WRITE_SITES` maps `(module, qualified function)` to a `Posture`:

- `run-ask`: `fr.commands.push_cmd` and `fr.commands.pr_cmd`'s creation, approved through
  `require_approval`; `fr.git_policy.product.push_product_branch` (the one product pusher,
  called by `fr push` and by the gated move).
- `terminal-ask`: the four writers of R3–R6 and their push/PR sites.
- `exempt(reason)`: quiet's `fr`/`fr-config` pushers and the configuration-change PR
  (`fr.config.change.open_change`: fr's own bookkeeping branches); the tracking repo's CAS
  ref pushes; the triage driver's close-out, export and queue pushes and their PRs
  (unattended by design: `fr settings check` and `fr run start` refuse `git.push: ask` with a
  driven triage scope, rule `push-ask-with-driven-triage`).

`test_tripwire_product_push.py` keeps its scan of `git push` sites and adds a scan of
`create_pr(` / `pr_create(` calls outside the forge client modules. Both sets must equal the
registry's keys, and every `exempt` posture needs a reason. The existing group sets in the
test become the registry's exemption reasons, so there is one list, in `fr.git_policy`.

### G. Words (R8)

`Git.push` and `Git.pr` help text: `ask` asks before every push (or PR) fr makes: `fr push`
and `fr pr create` through the run's journal, `fr placement move`, `fr triage batch adopt`,
`fr debt archive-pr` and `fr ops gate` on the terminal; unattended drivers are refused under
`ask` or exempt. The settings reference page (`docs/` pages that cover `settings/model.py`)
says the same.

## Verification

strategy: candidate
- push-gate-placement-move: candidate — the scenario installs the candidate, sets `git.push: ask` in a fixture repo with a bare origin, runs `fr placement move --to quiet` with no terminal, and sees it refuse before the removal branch is pushed (origin has no `chore/fr-placement-move-to-quiet`), while the same move under `auto` pushes it
- push-gate-terminal-writers: none — the terminal question needs a tty a scenario cannot provide; unit tests with a fake prompt cover adopt, the debt sweep and the ops gate in CI
- push-gate-site-postures: none — the tripwire is the proof and runs in CI
gate: developer

## Out of scope

- The triage driver does not itself refuse to start under `git.push: ask`; only `fr settings
  check` and `fr run start` name the conflict. Its push sites are declared exempt with that
  reason (R7); making the driver refuse is its own change.
- `fr push` and `fr pr create` keep the journal-and-transcript approval unchanged.

## Implementation Plans

(written by fr-plan)
