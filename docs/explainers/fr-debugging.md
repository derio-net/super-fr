---
title: "fr-debugging: Root Cause First, Then a Fix You Can Review"
date: 2026-11-11
draft: false
tldr: |
  When something is broken, an agent's instinct is to try a fix. fr-debugging makes it
  find the cause first, inside an isolated workspace, and write down every hypothesis it
  rejected. It delivers the fix as a reviewed pull request that pins the bug with a
  failing test.
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-debugging/SKILL.md
  - packages/fr/src/fr/journal/**
  - packages/fr/src/fr/commands/journal_cmd.py
reviewed: 2026-12-22 a delivered fix reopens while its PR is open (#2174); 2026-12-21 the batch driver serves only quiet and stealth repos and reads the cursor from the placement branch (review p4-r4); 2026-12-21 the cursor, the debug journal, the push check, the ask paragraph and the old journal location say which placement they mean, quiet first; `.fr/docs.yaml` is in the configuration space (docs-placement-accuracy); 2026-12-20 the skill names --run for a planless fix's declared ops and the per-run post-merge pass whose shared label moves on the complete join (spec 2026-12-batch-workflow-solo §D); 2026-12-17 still true; checking child issues before closing a tracker does not change the debug journal; 2026-12-17 merged main into gates-and-queue, keeping the notes of both sides and checking the text against the merged code; 2026-12-16 still true; a journal entry's old gate name reads as ops-post, which this page does not touch (gates-and-queue R29b); 2026-12-15 still true after omp readers (journal/operator.py now words an unreadable omp session like OpenCode's; no change to debugging); 2026-12-13 fr-branch-layout phase 2, still true; the covered code now asks fr.artifacts.layout where an artifact is, with the same paths, messages and refusals; 2026-12-13 still true; the skill says that gc waits for a live session before it reaps a merged workspace, which this page does not describe (gc-fast-forwarded-branch); 2026-12-13 still true; under quiet fr finds the request label on fr-config, which no claim here names (quiet-ci-label); 2026-12-12 page still true; the check that names an unreadable journal only moved into its own function (gate-after-move-to-quiet); 2026-12-09 still true; an epic-scope journal is written to the shared epic root under quiet and stealth (epics-off-repo), the debug scope this page shows is unchanged; 2026-12-08 still true; the journal readers also read a merged feature''s ledger-root journal under quiet and stealth (metadata-off-product-branch review p8-r3), which this page does not describe; 2026-12-05 still true; the journal module gained journal_read_problem, used by the gate readers (batch gate-truth-2); 2026-12-03 still true after epics phase 1 (the journal gains an epic scope and journal 5; the debug scope this page shows is unchanged) (read again after merging main with run-leftovers-phase); 2026-12-02 deliver and fr journal file refuse the run''s own leftovers, and a d-r<k> no reviewer returned is refused (run-leftovers-phase); 2026-12-02 still true after the hygiene sweep (internal readers, guards and one supervisor log line; no behaviour this page states); 2026-12-02 post-merge-steps still true after the merged push-settings-gate; 2026-12-01 still true; the skill adds one sentence that a post-merge step belongs in ops.yaml and deliver refuses a hand-written after-merge PR-body section (post-merge-steps R4, R7); 2026-12-01 lens l-docs-accuracy-r1 and r2, asked before the first write whose setting asks; fr debt archive-pr skips and exits 0 with no terminal; 2026-12-01 review p3-r5, under ask the driver pushes no branch and opens no pull request (it still pushes its own lease and state ref); a configuration change asks under git.pr only; 2026-12-01 under ask the commands that write outside a session ask on the terminal and the triage driver holds the repo (push-settings-gate R10); 2026-12-01 still true; the journal module gained journal_read_rels, the read paths without a checkout, for the artifact pin (gate-blockers-shared R7, R8); 2026-11-30 closeout-across-release phase 2, fr archive --branch also archives a debug run''s cursor; still true; 2026-11-30 still true after forge-text-redaction (fr-debugging reads an issue through fr triage issue show); 2026-11-30 fr pr settle exits 2 after 45 minutes pending on one head (batch-ci-evidence-truth R11-R13); 2026-11-29 fr checks the reviewer''s returned d-r<k> list against the debug journal (batch-ci-evidence-truth R8, R9); 2026-11-29 still true; the skill now says a draft''s CI is deferred until deliver under a declared request label, and fr pr request-ci requests it (run-state-ci-cost R18), which this page does not describe; 2026-11-28 under stealth every code push asks, nothing is pushed before deliver, with its resume and transcript limits (alacarte R10); 2026-11-27 still true; shared-helper refactor (batch arch-shared-helpers), no behaviour change; 2026-11-25 a reused workspace starts a run only when its branch has none, fr run stays on the host, the review entry goes through the step record; 2026-11-25 the skill starts the shipped fr-debugging run (debug, review, deliver) and resolves each step with a record (batch-merge-readiness R10, R11); 2026-11-23 fr pr settle warns on a branch with two debug journals and applies the repo setting (lens review); 2026-11-23 the last step waits for the PR to settle, with three fix rounds at most (pr-readiness-wait R10); 2026-11-15 owed-archive-side-effects phase 1, owed issues are closed by reading the one issue; the page is still true'
---

<!-- site:illustration up-bay -->

## Why is "just try something" the expensive path?

A fix applied without understanding the cause is a guess that happens to pass. The next
guess lands on top of it. fr-debugging wraps the `superpowers:systematic-debugging`
method, whose rule is: no fixes without a root cause. It adds the two things that make
that rule survive a real session. The work happens **in isolation**, and the agent
**writes the reasoning down as it goes**.

You reach for it whenever debugging starts: a bug, a failing test, behaviour you did not
expect, "why is X happening". It also fires when [fr-goal](01-fr-goal.md) hits a bug in
the middle of building something.

The skill owns *where* the debugging happens, and the autonomy contract. It deliberately
does not restate *how*. It delegates the four phases (root cause, pattern, hypothesis,
implementation), the red flags and the supporting techniques unchanged, because that
skill evolves on its own.

## What else must happen for this fix?

Before returning `debug`, run `fr ops stub --run <id>`. The checklist reads
the debug journal named by the current record or the committed step. It
lists the confirmed cause and fixed findings, never converts their titles
into commands, and writes nothing. In the debug record, declare exactly one
of the following:

```yaml
followup:
  schema_version: 1
  none: Only the error message changed.
```

```yaml
followup:
  schema_version: 1
  environments: [prod]
  ops:
    - {id: prepare, phase: pre-merge, summary: Enable retries, check: proof}
  tester:
    - {id: reconnect, phase: pre-merge, action: Toggle connection, expect: Reconnected}
    - {id: rollout, phase: post-merge, env: prod, action: Inspect replicas, expect: Ready}
```

The reviewer checks the fix and declaration together. If either changes,
preview `fr run reshape <id> --reopen-debug`; reconcile an active holder
first. Apply with `--yes`, then declare and review again. A delivered fix
reopens the same way while its PR is open: a clean merge of the default
branch keeps its proof, but a hand-resolved conflict or any other commit
holds the PR until it is reviewed again. Don't put
operator steps in a PR heading: the full record lists them by phase; a
minimal PR keeps them private. For a human check before delivery, preview
`fr tester gate --run <id> --phase pre-merge` in the clean fix workspace
and have the operator repeat it at a terminal with `--yes`.

For review alone, use `fr-review` on the existing debug run when `review`
is next. The driver dispatches a new independent reviewer in the same
workspace and stops at the handoff. It never adopts a fix from a document
or continues to delivery without a request.

## A worked example

A test fails now and then, and you do not know why. Start in isolation, with a branch
named for the bug:

```bash
fr run start fr-debugging --branch fix/flaky-limiter-test
```

The run brings the workspace up for you. It also gives the debug a run cursor with three
steps: `debug`, `review` and `deliver`, so a batch driver can read the fix's run. The
driver serves only quiet and stealth repos, and it reads the cursor from the placement
branch by the pull request's branch. fr cuts a cold-start `fix/<slug>` from the freshly fetched
default branch. So the fix is clean of whatever your checkout holds. To pick a profile,
or to debug on your current branch on purpose, run
`fr isolation up --branch fix/<slug> [--profile <name>] [--base HEAD]` first and start the run
on it.

If you are already inside an active workspace (for example, for a bug found mid-feature),
**reuse it**. Then the failing test and the fix join that feature's branch and PR, and
the skill does not open a second, competing PR. `fr isolation status` confirms where you
are. Then the skill checks whether that branch already has a run cursor. If it has one, the
skill starts none and the existing run carries the work. If it has none, the skill
starts the `fr-debugging` run on that branch.

From here every command runs through `fr isolation exec -- ...`, except `fr run` and
`fr usage`. In devcontainer mode those run on the harness host, and `fr isolation exec`
refuses them and prints the host-side command. The agent reproduces the
failure, and records it the moment it has:

```bash
fr journal add --scope debug --slug flaky-limiter --kind repro \
    --title "limiter test fails 1 in 5" --body "pytest tests/test_limiter.py -k burst, ..."
fr journal add --scope debug --slug flaky-limiter --kind ruled-out \
    --title "Clock skew" --body "Frozen the clock; still fails, so not the clock."
fr journal add --scope debug --slug flaky-limiter --kind root-cause \
    --title "Bucket refill races the assertion" --body "..."
```

Then, test first, it writes a failing test that pins the cause and makes it pass. It
records that with `--kind finding --state fixed`. The skill opens the PR from there.

## Why must isolation come before anything?

The workspace exists before any command, reads included. In devcontainer mode, a cold
start with no devcontainer profile is a hard stop. There is no unisolated fallback, so the
skill offers the [fr-init](fr-init.md) interview.

To repair a broken container, use `fr isolation restart`, then `fr isolation rebuild`.
Both keep the worktree, the cursor and uncommitted work. Never use `down --force`: it
keeps the run record but destroys the workspace and the fix inside it. See
[fr-isolation](fr-isolation.md).

When you ask for `mode=stealth <tracking-repo>@<branch>` (or, from the tracking
repository, `mode=stealth target=<path>`), the skill adds `--stealth` (or `--target`) to
that `fr run start`. The debug journal and every other fr record then live in the tracking
repository. The target receives only the fix and one draft pull request with a plain
summary.

Under stealth no code reaches the target until you say so. Stealth sets `git.push` and
`git.pr` to `ask`, so the skill pushes nothing before `deliver`. Then `fr push` and
`fr pr create` each stop and ask you to approve, and a later push that fixes the PR asks
again. This has two costs. Until that first push the fix exists only on the host that
wrote it, so resuming on another host before `deliver` does not bring it along. And fr
can only check your approval where it can read the session's transcript. On a harness
where it cannot, a stealth session stops at `deliver` and tells you.

The same settings also stop commands that write outside a session. `fr placement move`
and `migrate-branch`, `fr triage batch adopt` and `closeout`, `fr debt archive-pr`,
`fr ops gate` and `fr tester gate` ask you on the terminal, once, before their first
write whose setting is `ask`. For `fr ops gate` and `fr tester gate` under `git.pr: ask`
alone, that write is, under `repo`, the housekeeping pull request, after their pushes;
under quiet and stealth there is no housekeeping pull request, and the only one is
`fr ops gate`'s code pull request, opened only when an operation changed product files. With no terminal
six of them refuse. `fr debt archive-pr` instead says why, writes nothing and exits 0, so
its scheduled job stays green. The unattended triage driver does not ask:
in such a repo it pushes no branch and opens no pull request (it still pushes its own lease
and state). It holds the merge queue, and
the close-outs and the state export wait.

## When does it stop and ask you?

Like fr-goal, it runs to a reviewed PR with no approval gates on the way. The exceptions
are the two checkpoints the method reserves for a human. At each one it stops, says what
it found and tried, and asks. A wrong guess shipped in a PR costs more than a paused run.

- **"I don't understand X."** The investigation cannot form one confident hypothesis:
  the bug does not reproduce, or the evidence is genuinely ambiguous.
- **Three fixes have failed.** That is not a failed hypothesis. It is a signal that the
  architecture is wrong. After the third, it presents the pattern (each fix exposes a new
  coupling) and asks before it tries a fourth.

Everything else runs unattended: reading errors, reproducing, instrumenting, pattern
analysis, testing one hypothesis at a time, writing the failing test, the fix, the
milestone review.

## What goes in the debug journal?

The agent records the investigation in a `debug`-scope journal: under the quiet
placement, `<slug>.md` in the feature's `debug/` directory on the `fr` branch
(`$FR_DEBUG_JOURNALS_DIR` from `fr settings paths --shell`); under `repo`,
`docs/fr/journals/debug/<slug>.md`. (Date the slug yourself if you want a date
in the name.) It appends to the journal **as it goes**, and does not write it up at the
end.

That continuous flush is the point. The trail of rejected hypotheses is the artifact
most at risk from compaction in the whole session. So the agent saves each verdict the
moment it reaches it. Each `fr journal add` is one validated step, one commit, one line
back.

| `--kind` | What it holds |
|---|---|
| `repro` | the failing behaviour and the exact repro steps |
| `hypothesis`, `ruled-out` | each hypothesis and its verdict as tested: the trail future debuggers would otherwise re-walk |
| `root-cause` | the single confirmed cause, in the form "X because Y" |
| `finding --state fixed` | the source change and the failing test that pins it |
| `review` | the review of the fix, naming the findings raised or that there were none |

A bug fix does not enter the spec-then-plan pipeline, but the journal is durable and
searchable. `fr journal render --scope debug --slug <slug>` prints it as Markdown.

## How does it deliver the fix?

1. **Verify first.** The new test passes, and nothing else broke.
2. **Docs check.** In a repo with `.fr/docs.yaml` (in its configuration space: on
   `fr-config` under quiet), run `fr docs check` before you open
   the PR. A page that covers a path the fix changed needs an edit. If the page is still
   true, update its `reviewed` stamp instead. See
   [the docs-currency guide](../docs-currency.md).
3. **One PR, through fr.** The skill pushes with `fr push` and opens the draft with
   `fr pr create`, never `git push` or the forge's CLI. Both commands apply the repo's
   git policy (`git.*` in `fr settings show`). Under `push: ask` or `pr: ask`, each one
   refuses once and prints a request id. The agent asks you, records your approval in the
   debug journal, and runs the command again. `fr push` also checks commit subjects
   against the repo's templates, and the skill writes the body from the rendered debug
   journal: root cause, fix, and the failing-test-first story.
4. **Record the review.** One reviewer reads the fix. Its `review` entry goes in the
   debug journal through the `review` step record, and only that way. Its findings are
   numbered `d-r1`, `d-r2` and so on. The run cursor
   enforces it: the `review` step is refused without a reviewer's entry, and while a
   finding is still open. The reviewer ends what it returns with a short list of its
   `d-r<k>` findings, each marked in or out of scope. fr reads that list back and refuses
   the step while a finding on it is missing from the debug journal or carries the other
   mark there, so a finding cannot be dropped on the way. A finding marked in scope is
   fixed. If the agent files it as out of scope anyway, or files one of its own notes
   there, it is a **leftover**, and `deliver` refuses it until it is fixed or you say it
   can stay. A fix has no phase loop, so no extra phase is added for it. The agent's own
   notes use ids that do not look like a reviewer's, and fr refuses a `d-r<k>` that the
   reviewer did not return.
5. **Push on the host**, and confirm that `git rev-list --count @{u}..HEAD` prints `0`.
   Every journal entry is a local commit that nothing pushes. Under `repo` those commits
   are on the branch, and left unpushed, the PR merges without its review record. Under
   quiet they are on the `fr` branch, and `fr push` pushes them together with the branch
   (or alone, when only the journal moved).
6. **Wait for the PR to settle.** Next is `fr pr settle --wait <s>`. It waits
   until the PR merges cleanly into its base and its CI has finished. If it exits 4, the
   agent fixes the PR. A conflict is fixed by merging `origin/<base>` into the branch,
   never by rebase or force-push. A red check is fixed by an ordinary commit. The agent
   pushes with `fr push` and runs the command again. After three fix rounds it stops and
   reports. The PR can stay pending on one commit: CI has not finished, or GitHub has
   not said whether it merges cleanly. After 45 minutes of that, counted from the first
   time the command reported it pending, the command exits 2, and the agent stops and
   reports the PR as blocked on what it names. To relax a concern for this fix, add a
   debug-journal decision named `settle-conflicts` or `settle-ci`, with the mode as its title and the reason as its body.
   Then push it with `fr push`, because a journal entry is a local commit.
   Keep one debug journal on the branch: with two, the command cannot tell which one holds
   the override, so it warns and the repo setting applies.
7. **Resolve `deliver`.** The last step of the run records the PR's address and the log of
   the full test suite. fr checks the docs and the PR's settle state itself, and renders
   the PR body from the debug journal. A debug run has no plan, so it owes no
   proportionality report.
8. **Hand off.** The skill ends by relaying the close-out command,
   `fr pickup --branch <branch>`, as the last line of its message. After the merge, a new
   session runs it from the base clone.

The PR stays a draft: review approval and the ready transition are yours.

## What can it not do?

- It is a discipline, not a debugger. It cannot make a bug that does not reproduce
  reproducible; it stops and asks.
- A fix found inside a feature's workspace rides that feature's PR, by design.
- Under `repo`, journals written before the move to `journals/debug/` stay where they
  are. There is no migration for them.

## Where do you go next?

- [fr-isolation](fr-isolation.md) explains the workspace the whole investigation runs in.
- [fr-goal](01-fr-goal.md) is where the same journal discipline covers a feature.
- [fr-triage](fr-triage.md) is how a pile of reported bugs becomes batches worth fixing.
