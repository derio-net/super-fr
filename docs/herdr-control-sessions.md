---
title: "Herdr control sessions"
tldr: |
  Configure a batch's launch harness, run dispatch and drive inside herdr, and keep the control session in the stable primary checkout.
standalone_style: broadsheet
covers:
  - packages/fr-herdr/src/**
  - packages/fr/src/fr/triage/batch*.py
  - packages/fr/src/fr/triage/wave_driver*.py
  - packages/fr/src/fr/commands/triage_batch_cmd.py
reviewed: 2026-12-05 still true; the close-out and the driver now ask whether a gate holds a PR through one predicate that also counts a mistyped gate label (batch gate-truth-2); 2026-12-02 still true after queue-overlap-authority phases 1-2 (overlap sources, the queue order and trial hand-backs change no session control; a trial hand-back uses the same conflict brief); 2026-12-02 post-merge-steps still true after the merged push-settings-gate; 2026-12-02 still true after post-merge-steps (the wave driver imports landed state paths, described on fr-wave-driver; nothing here changes), and after the merged fix/queue-trust-required-checks and restart-fresh-sessions; 2026-12-01 still true; push-settings-gate phase 2 gates the operator-typed adopt, closeout, debt sweep and ops and tester gates, and adds a driver port, with no change to what this page says; 2026-12-02 still true after fix/queue-trust-required-checks (gh#1905; the queue landing changes no session control); 2026-12-01 restart-fresh-sessions phase 1 (a 10-minute fresh-session grace on the driver's restart and `fr-herdr restart-idle --grace`, lost names reported, a late close-out PR adopted or shown as a duplicate); 2026-12-01 still true after gate-blockers-shared, the driver gained a gate-held report, no session behaviour changed; 2026-11-30 queue-followups-2 phase 1 (a single-repo drive defaults its clone to the working directory's when its origin is the scope repo; no command or help line changed); 2026-11-30 still true after batch-driver-resilience (the driver's restart on new code and its lease release do not change session control or restart of herdr panes); 2026-11-30 still true after forge-text-redaction (the launch brief's rules are reworded; session control unchanged); 2026-11-30 herdr-restart-truth (restart skips a pane with running subagents, cancels Claude's background-work exit dialog with one Esc, never relaunches a session that moved to the background, and counts a resume ok only on a held match of the planned session id); 2026-11-30 still true; 2026-11-30 batch-driver-truth lens review (a restart whose agent list names no pane, or cannot be read, says "name not restored"; 2026-11-30 batch-driver-truth phase 3 (hand-backs go to the agent pane, a restart keeps the agent name, an owed eject hand-back is retried and shown as a Need); 2026-11-30 still true after batch-driver-truth phase 2 (the driver messages a done session like an idle one; 2026-11-30 still true after batch-driver-truth phase 1 (the driver's in-flight cap has one rule; 2026-11-29 still true after release-app-hardening-2 phase 1 (the queue's trust labels need write permission; 2026-11-29 still true after the #1520 driver move into fr/triage (the wave driver, dispatch and adopt moved behind DriverPorts, no behaviour change); 2026-11-28 still true after tester-gate-auto-pass (a gate pass changes no session control); 2026-11-28 still true after triage-privacy (batch dispatch re-reads admissions; 2026-11-27 board-session-state adds the board's background read, described above; 2026-11-27 still true, module split only; 2026-11-27 still true after export-drift (the driver's export refusal and Need are fr-wave-driver's to say; 2026-11-27 still true after queue-followups phase 2 (the approval lifecycle changes no session control); 2026-11-27 still true after queue-followups phase 1 (close-out timing and the conflict probe change no session control); 2026-11-27 still true after batch closeout-state (a left-scope batch is closed out and the driver plans nothing for it; 2026-11-27 still true; 2026-11-27 still true, isolation/local.py split into modules (#1517), no reader-visible change; 2026-11-26 still true after landing-method (merge method choice and the push landing hold change no session control); 2026-11-25 still true; 2026-11-25 still true after wave-plan-file-overlap (the driver's board shows plan overlaps; 2026-11-25 still true after batch merge-readiness phase 1 (the merge rule changes, no session control does); 2026-11-25 still true after ci-economy (the queue's conflict rules and cancelled-check reads change no session control); 2026-11-24 still true after batch closeout-truth (the driver also closes a collected close-out's session; 2026-11-23 still true; 2026-11-23 still true after pr-readiness-wait phase 1 (driver briefs gain one sentence; 2026-11-23 still true after triage-hardening phase 2 (obsolete batch stage, cancel accepts it; 2026-11-22 gate names, runner status and timestamp refactors preserve this interface; 2026-11-20 still true after batch train-truth, the driver gained a failure boundary, an optional supervisor (`drive --supervise`), drive.log and early red and conflict hand-backs of draft PRs; 2026-11-20 still true after wave-merge-queue phase 5 fixes (the merge queue replaces the train; 2026-11-19 batch docs-wording changes help text and docstrings only (bracketed help renders, first lines shortened for STE, `fr ops gate` hint names the full scaffold command); 2026-11-19 triage-pages-ux, the driver also re-renders the triage pages (R6, R7); 2026-11-17 still true after batch triage-intake (the launch brief now quotes issue text; 2026-11-15 guard-trust phase 3, the pane-lock probe now runs python -P; 2026-11-15 guard-trust phase 3, the pane-lock probe now runs python -P; the driver and snapshot changes make a held environment instance count as its gate held, which this page does not describe (tester-gate-walker R5); the owed hand-back Need names the session status); no command or session control changed); no command, option or session behaviour changes); covers now names the driver's wave_driver modules; no session behaviour changed); no session change); the driver and herdr pages say nothing contrary); shared-helper refactor (batch arch-shared-helpers), no behaviour change; `fr triage batch` reads model bindings and the profile declarations from the configuration space (S1 R9), and the triage state from the cache repository (R17); no session behaviour changed; nothing the page describes changed); herdr's session control is unchanged); the Python 3.14 floor reformats covered code (unparenthesised `except A, B:`, PEP 695 generics), syntax only (#1589); session control unchanged); session control unchanged); the herdr session control, dispatch, restart and replacement this page describes are unchanged; still true; the session control it describes is unchanged); the behaviour this page describes is unchanged; session control unchanged. 2026-11-18 still true; triage-pages-ux phase 1 rewords one docstring in triage_batch_cmd.py and changes no session control. 2026-11-17 still true after batch triage-intake (the launch brief now quotes issue text; the session control it describes is unchanged); the behaviour this page describes is unchanged; session control, hand-backs of an ejected entry go to the same session as before)
---

# Herdr control sessions

Configure a batch's `launch.harness` as `claude` or `opencode`; OpenCode's
`launch.model` is an explicit provider/model. Run dispatch/drive inside herdr.
The control session lives in the stable primary checkout, not the branch workspace
that close-out can remove. Branch work still uses fr isolation.

`post_merge_restart: idle` uses the same eligibility as `fr-herdr restart-idle
--yes`. Preview without `--yes` first. Claude resumes; managed OpenCode recovers
fresh from durable cursors, records and journals. Never restart the initial goal.

A new session can show as idle while it loads, so a restart leaves it alone for 10 minutes.
The driver does not restart a session that it started in this pass or in the last 10
minutes. Such a session is a dispatch, a close-out, a fresh conflict session or a
replacement.
`fr-herdr restart-idle` also skips a Claude pane whose `claude` process is younger than 10
minutes, and reports `fresh`. When it cannot read the age of the process, it skips the pane
and reports `age unreadable`. Use `--grace SECONDS` to change the time, or `--grace 0` to
restart young panes on purpose. The driver says once how many panes it skipped because their
age was unreadable.

Delivered drafts HOLD. A current handback needs a branch head that matches, and live
mergeability. Close-out pickup keeps the delivery/merge gates.

Drafts and command overlays can report idle, so status alone is not enough.
OpenCode title-based readiness can come before its usable textarea. Before one prompt,
initial dispatch, restart and replacement wait, for a bounded time, for a rendered focused
empty input region. That region must be under the expected foreground
process/name/model/base-cwd identity. An ambiguous stalled submission is still never
replayed or given an unverified Enter.

Caller/excluded panes and unknown layouts/processes are skipped. A pane with running
subagents is skipped too: `↓ to manage` on the status line, or any row in the agent
panel, shows them. The runner never clears drafts or answers dialogs. It sends
Esc in two cases only, and Esc cancels the screen without stopping any work. If `/exit` opens
Claude's "Background work is running" dialog, the runner sends one Esc, reports
`exit-background-work`, and does not restart that pane. Wait for the work to end, then run
the restart again. A session that moved to the background is never relaunched, and the
report says `moved-to-background`. If Claude offers "esc returns to it", the runner sends
one Esc. The Esc brings the session back to the pane: wait, then run the restart again.
Otherwise the report names `claude attach <id>`. When Claude showed no id, the report tells
you to open the session from `claude agents`. If an Esc does not reach the pane, the report
says so. Then press Esc in that pane yourself, never Enter. If `/exit` never takes effect,
the report says `exit-timeout (claude still in front)`. It gives no command to type, because
Claude still owns the pane. A restart counts as done
only when the pane reports the planned session id for five seconds with the input box
showing. If the pane reports another id, the report names both ids. Failed restarts leave
non-active descriptors and recovery instructions, and each failure names its own
recovery. Inspect the pane before you recover it manually. Never
blindly resend a brief with uncertain uptake. See
[`fr-herdr`](../packages/fr-herdr/README.md) for cache/observation limits.

## The board's background read

When the Batches page is drawn, the herdr runner reads the visible screen of an item's idle or
done Claude agent panes, one `pane read` each. The read tells an idle prompt with background
shells, monitors or subagents apart from a really idle one. It stops at the first pane of
the item that shows background work. A working tab and another agent kind are never read. A
pane that cannot be read, or that has no pane id, is skipped, and the background marks the
runner already found stay. A failure of the whole read adds one note to the page and no
background reading.

## Audited replacement

`fr triage batch replace <id> --model <model> --reason <why>` previews a model-only
change. Add `--harness claude|opencode` to change clients, always with an explicit
target model. Add `--yes` after inspection; scope/checkout options work as in dispatch.
Ordinary batch edit remains frozen after dispatch.

Only an unmerged dispatched/pr-open herdr batch with one idle/done agent that matches
can be replaced. A fresh forge branch-PR lookup is mandatory, not cached facts alone.
Replacement keeps original dispatch time, reservation, branch, workspace, PR,
tab, pane and fr-derived name. It launches fresh from the primary checkout and
reconstructs durable state, never the source transcript or initial goal.

Scope ownership comes before shared server/pane ownership. On contention, the command
stops without input. Both OS locks are independently verified. Use reliable local
`FR_TRIAGE_LOCK_DIR` and `FR_HERDR_CACHE_DIR` when shared storage cannot enforce locks.
Judgements writers stamp schema 16 (read 1–16); engine-owned replacement
attempt/success/failure events are audit only, not dispatch/cancel transitions.

A hand-back goes to the pane of the one agent in the batch's labelled tab
(`herdr agent prompt <pane>`), so an agent with no name still receives it. A tab with no
agent, or with more than one, is an error that names the item, and nothing is sent. A
restart gives the resumed agent its name back when herdr lists it under another name or none.
Sometimes the name cannot come back: herdr lists no agent in that pane, its list cannot be
read, or it does not accept the rename. The list can also show another name after the rename.
Then the restart still counts as done and says "name not restored" with the reason. The driver
counts these panes on its `restart:` line and writes `restart: name not restored <pane>:
<reason>` for each, because a runner finds a session by its name.

A close-out session can continue after the driver ended its close-out with no PR, and open
a PR later. The driver then reopens the close-out and starts no second one for its batches.
Its line names the PR and the command that records it, `fr triage batch closeout --branch
<branch> --yes`. If another close-out of the same batches is open or merged, the driver
does not reopen it. It shows a Need that names both close-outs, and you close one PR.

When the merge queue ejects a pull request for a conflict or a red combination, it records the
hand-back as owed first. A message that fails is sent again on each pass until the hand-back is recorded. After
30 minutes the board shows a "Hand-back owed" Need, which names the session's status when the
board could read it.

Partial failures return nonzero with a pending descriptor/attempt and inspection
instructions. They never close the tab, delete transcripts/worktrees or restore the
source automatically. Inspect the source, target or shell that is still there. Then preview
`replace <id> --repair --reason <inspection>` and act with `--yes`. Repair sends no
prompt and launches nothing.

To finalize success, fr needs persisted uptake confirmation AND a live target that matches.
An uncertain/pre-submission target must be inspected/recovered, not blindly re-sent.
You can return it manually to the original source or to a confirmed shell. That lets fr
reconcile a failed/aborted attempt. Repair promotes the descriptor after an already-saved
batch success, without a duplicate success event. Restart skips unresolved descriptors.

## Closed-source recovery (explicit, held)

When a dispatched/pr-open unmerged herdr batch's control pane is **positively absent**,
preview `fr triage batch replace <id> --recover --harness opencode --model
openai/gpt-6.1-sol --reason <why> --repo <owner/repo> --checkout <primary-clone>`.
Use the exact scope's `--org` instead of `--repo` for an org scope, and its `--dir`
when state is stored explicitly. Do not accidentally select a similarly named batch
in another scope. Add `--yes` only as a separate operator approval after inspection.
The preview writes/sends nothing; same-model recovery is allowed.

Recovery observes complete fresh global **pane**, **tab** and **agent** rosters.
Shell panes count: tab labels join to panes by `tab_id`, never guessed pane ids.
Recovery stops on any of these: an item/name that still exists, a reused original pane,
an incomplete/ambiguous observation, or a caller-self target. It also stops on a live driver,
lock contention, or a branch cursor that is absent, unreadable or ambiguous.

Dirty work is preserved, never reset or cleaned.
Ordinary replacement still needs a live idle/done source that matches; dispatch is
not recovery. Initially only an explicit OpenCode provider/model target is supported.

The fresh herdr-allocated pane starts from the stable primary checkout with `--auto`.
These stay unchanged: its canonical item/name, its current branch/workspace, the original
dispatch/time/reservation, and the members, dependencies, claims and PR gates. Only a successful
audited outcome changes effective pane ownership; a failed/pending target does not.
The observed new harness session id is attribution, not a claim on a unit that runs.

Every recovered session starts **HOLD: acknowledge/report-only**. It may inspect the
cursor, records, journal and pending gates read-only. It may not mutate, abandon or
redispatch units, or bind itself automatically. It may not answer questions/gates, or approve/ready/
merge PRs.

Release needs a **separate explicit operator instruction to that session**.
Managed reconstruction/restart begins in HOLD again, before conflict or unfinished/
delivered continuation. Recovery never restarts the org driver automatically.

Local durable recovery intent is keyed by server/socket, item and original source pane
in `FR_HERDR_CACHE_DIR` (`*.recovery.json`), **before allocation**. It keeps the attempt,
branch and target model. Then it keeps actual target ownership, even if the first pane
descriptor or batch attempt write fails. Checkpoints include allocation-pending, prepared,
launch-started, target-ready, submission-started/uncertain and uptake-confirmed.

Inspect the error's pane/checkpoint and both stores. Never delete a possibly-live target.
Preview/act `replace <id> --repair --reason <inspection> [--yes]` with the same scope/
checkout. Do not supply `--recover`, harness or model on repair. Repair finds
uncertain allocation through fresh item-labelled rosters and launches/sends nothing.

Success needs persisted uptake AND the observed session id that matches. Confirmed absent
allocation or a confirmed shell may be aborted. Any later allocation needs a **new
explicit recovery act**, never an automatic retry. Unknown truth stays pending.

Automated candidate scenarios are fake-backed and prove persistence/CLI contracts,
not native terminal behavior. `bash tests/scenarios/herdr-closed-recovery-live.sh`
prints the **post-merge Tester** disposable operator walk; `--record-verdict` is for
an interactive operator with a nonempty redacted observation log. The live row stays
walk-owed until that walk passes. Never use real paused org batches for this walk.
Render/drive unification (#1216) is unrelated and outside this feature.

Run `bash tests/scenarios/herdr-opencode-live.sh` for the scoped pre-merge disposable-session walk;
use `--record-verdict` only after every check was observed and logged. Client-live
evidence stays owed before Ready, independently of installed-candidate evidence
(Refs #1089). Automated instruction tests do not claim a live pass.

Current-conflict selection/reconstruction may be checked read-only against a PR that
already has a conflict. Match its real head, and inspect handback-before-HOLD and
obsolete-head suppression. Do not send or execute its conflict instructions.
Actual merged-PR pickup/verify-merge/archive and session cleanup belong to
`herdr-opencode-closeout-live`, immediately post-merge. This split does not claim
conflict resolution or close-out was observed before merge.
