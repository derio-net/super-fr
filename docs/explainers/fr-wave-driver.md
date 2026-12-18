---
title: "The wave driver: Running a Backlog Without Babysitting It"
date: 2026-11-12
draft: false
tldr: |
  Triage turns a backlog into batches, each one run and one pull request. The wave driver
  is the loop that takes those batches through to merged: it dispatches them in waves up to
  a cap, merges what you approved, and closes out what landed. It keeps no state of its own,
  so you can stop it and start it again.
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-triage/SKILL.md
  - packages/fr/src/fr/triage/batch_drive.py
  - packages/fr/src/fr/triage/batch_drive_types.py
  - packages/fr/src/fr/triage/handback_rules.py
  - packages/fr/src/fr/triage/handback_plan.py
  - packages/fr/src/fr/triage/ci_rerun.py
  - packages/fr/src/fr/commands/triage_batch_cmd.py
  - packages/fr/src/fr/commands/triage_queue_cmd.py
  - packages/fr/src/fr/triage/wave_driver*.py
  - packages/fr/src/fr/triage/batch_dispatch.py
  - packages/fr/src/fr/triage/batch_preflight.py
  - docs/cloud-setup.md
reviewed: 2026-12-17 a post-merge pass label counts on the waiting list only when vouched, and the board reads the driver's window for its own clone's repo (t8 leftovers B1, A2); 2026-12-17 the plan's pre-merge op holds a batch's pull request with or without the label (t8-a1); 2026-12-17 only pull requests merged since the last final release park a wave (t8-b1); 2026-12-17 merged main into gates-and-queue, keeping the notes of both sides and checking the text against the merged code; 2026-12-16 herdr-core-runner, the driver can start sessions in hc terminals and restarts none there; 2026-12-16 run-name-followups (#2055), with two features of one branch the driver reads the branch's own feature (unmerged, else newest) and refuses only when it cannot tell, naming the fix; 2026-12-16 quiet-run-name-lookup, the Need that names `fr ops gate --run` uses the cursor file's name and names both features when two features' cursors name one branch; 2026-12-17 a merged pull request held by an unpassed ops-pre or a malformed gate label waits too; no drain, other entries land while post-merge ops are open, and the report lists landed and ejected pull requests; a red release is told from a red pull request, a blocked release lets pull requests land, a release-only train forms when one is owed, and `fr triage queue release` retries or asks for a number (gates-and-queue R52, R53, R53a); 2026-12-17 a train can make the release, each slot ending with its release commit, made by the copy of the program at the tip of the base branch (gates-and-queue R35a, R56); 2026-12-17 review p8-r4, the board reads the environments with the driver's reader, for its own clone's repo, and says where it read none; 2026-12-17 the queue works in trains (one push for the green prefix, a red slot rebuilt once inside its train, the next train on the landed tip, a moved tip rebuilds the train), a refused push stays halted until retry, and gated pull requests of a later wave wait for the open wave's gates, with no build, CI or slot (gates-and-queue R35b, R35d, R36a, R36b); 2026-12-17 every fact the merge queue decides on (conflicts, trials, check waits, read-back landings, slot leases) is in the scope state, so `--once` and the cloud driver run trials too; the queue runs only under the drive lease, which batch merge and a scope with no state repo now take, and which is read again before each landing (gates-and-queue R34-R34b); 2026-12-17 a first approval is recorded at the head the approver labelled, from the forge's push record, and a later head counts only as a clean succession by patch-id (gates-and-queue R33); 2026-12-16 the queue has two entry kinds, a batch's PR and one the operator added; every known PR shows one state from a closed set, `fr triage queue list` prints them, `queue add` names a red or conflicting head, and the collected close-out is gone (gates-and-queue R29, R31, R32, R30); one continuous queue per repo, with no waves, no open or drained phase and no hold; a ready pull request lands whatever its wave, `batch defer` and `batch requeue` are gone and `fr triage queue retry` lifts a halt; the driver serves only a repo off the `repo` placement (gates-and-queue R28, R30); 2026-12-16 two ops units (`--gate ops-pre`, `--gate ops-post[@<env>]`), the pass `gate:ops-pre-passed`, no queue barrier and no `fr-queue:postmerge-done`, post-merge ops in landing order, `after` waits for a merged dependency's ops-post (gates-and-queue R29c-R29g); 2026-12-16 gate:ops-pre holds a merge and gate:ops-post the close-out, in place of gate:devops (gates-and-queue R29a); 2026-12-15 still true; `fr triage batch replace` and `--recover` now also accept omp (omp-harness phase 5), which docs/herdr-control-sessions.md describes; 2026-12-14 a feature's files are in one directory, features/<month>/<name>/ (fr-branch-layout); 2026-12-13 fr-branch-layout phase 2, still true; the covered code now asks fr.artifacts.layout where an artifact is, with the same paths, messages and refusals; 2026-12-12 still true; a held gate's rows and outcomes now include those recorded after the merge, which the exit-gates page describes (walks-after-merge); 2026-12-09 quiet-cutover phase 3, still true; the covered files changed only where they spell the artifact root, now docs/fr; 2026-12-08 metadata-off-product-branch lens review l-docs-accuracy-r2, l-errors-r7, r8, r14, a held close-out is retried when the feature's files or its ledger root change, its Need names the command, a refusal is a Need tried each pass, and an unread input is reported; 2026-12-08 metadata-off-product-branch review p8-r4, p8-r5, p8-r6, the driver calls the close-out in process (not the `fr closeout feature` command), retries a held one only after the feature's files on fr change or the operator closes it out by hand, and starts no close-out where it cannot read the placement; 2026-12-08 metadata-off-product-branch R8, R9 phase 8, under quiet and stealth the driver closes each landed batch out in process with one write to the fr branch, no session, branch or pull request, and records a held close-out once, trying again only when its reasons change; 2026-12-08 metadata-off-product-branch R16 phase 6, the driver exports no state and opens no export pull request, and imports no landed state files; a retired export key is refused naming the state branch; 2026-12-07 metadata-off-product-branch R4 phase 2, the driver reads a run, its gated rows and its intent anchor through the artifact view, on the fr branch under quiet and stealth, never as not found when that branch cannot be read; 2026-12-02 queue-overlap-authority lens review, an unread plan, unread pull request files and a failed trial are each said once with the reason; 2026-12-02 queue-overlap-authority phase 2, the queue orders a pull request that shares a file with one ahead behind the rest (A, C, B), and a trial merge onto the stack target hands a conflicting batch back before its build (R3-R8); the overlap lines name each side's source and read a plan's files (R1, R2); 2026-12-02 post-merge-steps still true after the merged push-settings-gate; 2026-12-02 post-merge-steps lens review, a failed restore says the state may be partial and a skipped file is named (l-errors-r1, r2); post-merge-steps phase 2, the driver imports the state paths a queue landing changed (R8-R12) (still true after the merged fix/queue-trust-required-checks and restart-fresh-sessions); 2026-12-01 lens l-docs-accuracy-r4, fr settings check reports driven triage scope under git.push ask or git.pr ask and names which; 2026-12-01 review p3-r5, under ask the driver pushes no branch and opens no pull request (it still pushes its own lease and state ref); a configuration change asks under git.pr only; 2026-12-01 under git.push or git.pr ask the driver pushes nothing and opens no pull request in that repo, its queue is held, its close-out waits and its export is a warning, and fr settings check counts queue as driven (push-settings-gate R8); 2026-12-01 still true; push-settings-gate phase 2 gates the operator-typed adopt, closeout, debt sweep and ops and tester gates, and adds a driver port, with no change to what this page says; 2026-12-02 fix/queue-trust-required-checks (gh#1905), under a push landing the merge-ref shortcut is off while the base branch requires a check, and a push refused for a required check not yet reported is retried, not a halt; 2026-12-01 restart-fresh-sessions phase 1 (a close-out PR opened after its close-out ended is adopted or shown as a duplicate; the post-merge restart spares fresh sessions); 2026-12-01 gate-blockers-shared, the driver passes a gate only when its recorded steps, ops and rows all close it, else reports gate-held (R1-R5); 2026-12-01 queue-followups-2 lens review (the merge-ref witness is opt-in by queue.trust_merge_ref, proven again every pass, and refused when another pull request shares the branch); 2026-12-01 queue-followups-2 phase 3 (a lone queue entry proven by its PR's merge ref lands without waiting for its own CI, its runs started after GitHub last rebuilt the merge; judgements schema 16); 2026-11-30 queue-followups-2 phase 1 (a single-repo drive defaults its clone to the working directory's when its origin is the scope repo; no command or help line changed); 2026-11-30 batch-driver-resilience, the driver restarts on new code after post_merge, stops or restarts on state a newer fr wrote, releases its lease by pushing only its removal, and re-runs cancelled-only CI once before a red hand-back (R1-R16); 2026-11-30 forge-text-redaction (the export guard checks its destination's visibility); 2026-11-30 a held environment instance (`gate:tester@prod`) holds a batch like its gate, and the driver passes instances in their order (tester-gate-walker R5, R6); 2026-11-30 batch-driver-truth lens review, a red head mid-run whose session is gone is handed back and needs you, the owed hand-back Need names the session status, and each retry reason is said once; 2026-11-30 batch-driver-truth phase 3, the queue owes an eject hand-back until it is delivered and shows a Need after 30 minutes (R8-R10a); 2026-11-30 batch-driver-truth phase 2, a done session takes a hand-back like an idle one, and a red hand-back waits for the run's deliver (R3-R5); 2026-11-30 batch-driver-truth phase 1, the in-flight cap has one rule shared by the plan and the executor (step 4 and the cap section); 2026-11-29 approved-fr counts only from an account with write permission, never a bot account, and --preapproved checks the login fr acts as (release-app-hardening-2 R1-R3); 2026-11-29 still true after the; 2026-12-05 a batch with a mistyped gate label (gate:devops@Prod) waits and the driver reports the label; it plans no gate pass for it (batch gate-truth-2); 2026-12-02 queue-overlap-authority lens review, an unread plan, unread pull request files and a failed trial are each said once with the reason; 2026-12-02 queue-overlap-authority phase 2, the queue orders a pull request that shares a file with one ahead behind the rest (A, C, B), and a trial merge onto the stack target hands a conflicting batch back before its build (R3-R8); the overlap lines name each side's source and read a plan's files (R1, R2); 2026-12-02 post-merge-steps still true after the merged push-settings-gate; 2026-12-02 post-merge-steps lens review, a failed restore says the state may be partial and a skipped file is named (l-errors-r1, r2); post-merge-steps phase 2, the driver imports the state paths a queue landing changed (R8-R12) (still true after the merged fix/queue-trust-required-checks and restart-fresh-sessions); 2026-12-01 lens l-docs-accuracy-r4, fr settings check reports driven triage scope under git.push ask or git.pr ask and names which; 2026-12-01 review p3-r5, under ask the driver pushes no branch and opens no pull request (it still pushes its own lease and state ref); a configuration change asks under git.pr only; 2026-12-01 under git.push or git.pr ask the driver pushes nothing and opens no pull request in that repo, its queue is held, its close-out waits and its export is a warning, and fr settings check counts queue as driven (push-settings-gate R8); 2026-12-01 still true; push-settings-gate phase 2 gates the operator-typed adopt, closeout, debt sweep and ops and tester gates, and adds a driver port, with no change to what this page says; 2026-12-02 fix/queue-trust-required-checks (gh#1905), under a push landing the merge-ref shortcut is off while the base branch requires a check, and a push refused for a required check not yet reported is retried, not a halt; 2026-12-01 restart-fresh-sessions phase 1 (a close-out PR opened after its close-out ended is adopted or shown as a duplicate; the post-merge restart spares fresh sessions); 2026-12-01 gate-blockers-shared, the driver passes a gate only when its recorded steps, ops and rows all close it, else reports gate-held (R1-R5); 2026-12-01 queue-followups-2 lens review (the merge-ref witness is opt-in by queue.trust_merge_ref, proven again every pass, and refused when another pull request shares the branch); 2026-12-01 queue-followups-2 phase 3 (a lone queue entry proven by its PR's merge ref lands without waiting for its own CI, its runs started after GitHub last rebuilt the merge; judgements schema 16); 2026-11-30 queue-followups-2 phase 1 (a single-repo drive defaults its clone to the working directory's when its origin is the scope repo; no command or help line changed); 2026-11-30 batch-driver-resilience, the driver restarts on new code after post_merge, stops or restarts on state a newer fr wrote, releases its lease by pushing only its removal, and re-runs cancelled-only CI once before a red hand-back (R1-R16); 2026-11-30 forge-text-redaction (the export guard checks its destination's visibility); 2026-11-30 a held environment instance (`gate:tester@prod`) holds a batch like its gate, and the driver passes instances in their order (tester-gate-walker R5, R6); 2026-11-30 batch-driver-truth lens review, a red head mid-run whose session is gone is handed back and needs you, the owed hand-back Need names the session status, and each retry reason is said once; 2026-11-30 batch-driver-truth phase 3, the queue owes an eject hand-back until it is delivered and shows a Need after 30 minutes (R8-R10a); 2026-11-30 batch-driver-truth phase 2, a done session takes a hand-back like an idle one, and a red hand-back waits for the run's deliver (R3-R5); 2026-11-30 batch-driver-truth phase 1, the in-flight cap has one rule shared by the plan and the executor (step 4 and the cap section); 2026-11-29 approved-fr counts only from an account with write permission, never a bot account, and --preapproved checks the login fr acts as (release-app-hardening-2 R1-R3); 2026-11-29 still true after the
---

## Why a loop and not a checklist?

[fr-triage](fr-triage.md) ranks a backlog and groups related issues into **batches**. A batch
goes the same way as any goal: one [fr-goal](01-fr-goal.md) run that ends in one pull
request. A batch created or edited with `--skill debug` runs fr-debugging instead.

Twenty issues become five or six runs, and then the work that is left is bookkeeping. You
start the runs in the right order and keep only a few going at once. You merge each pull
request when it is ready, and run the repo's install step so your tools match what merged.
You archive each finished run.

That bookkeeping is mechanical and easy to get wrong when done by hand late in the evening.
`fr triage batch drive` is the loop that does it. It does not judge anything and it never
approves a pull request. Every decision that needs a person stays with you; the driver does
the rest, in the same order, every time.

<!-- site:figure wave-of-batches -->

<!-- site:illustration parallel-line -->

## What are batches, waves and `after`?

A batch carries two optional fields:

- **`wave`**, a number. Batches of the same wave may run at the same time. Lower waves go first.
- **`after`**, a list of batch ids that must be **merged** before this one may start. Only a
  merged batch meets an `after`: a dispatch, or an open pull request, is not enough.

You set them with `fr triage batch create` and `fr triage batch edit` (`--wave N`,
`--after ID`, the second repeatable). These verbs refuse a batch id that does not exist, a
batch that names itself and a cycle, and leave the file as it was. If a batch's dependency
ends up cancelled, abandoned, `partial` or `left-scope` (its repo left the scope), the driver reports the batch as **blocked** and
never dispatches it; that one needs you. A batch is also blocked while one of its issues is
from an outside author that no operator admitted. `fr triage admit <key>` on that issue lifts
the block, and the next pass dispatches the batch. The label alone does not, and an edit to
the issue after admission blocks the batch again.

When creating or editing a batch, choose individual issues. An issue with any
native children or a valid epic index from a trusted author is a parent, not a
batch member. Closing all its children does not change that distinction.

Use waves for "these are independent, start them together" and `after` for "this one edits
what that one adds". A batch may have no wave. With no batch ids on the command line,
`drive` takes the batches that have a wave, and every batch when none has.

Two batches of one wave that change the same file may conflict when the second one lands.
So `fr triage batch suggest`, and `batch create` or `batch edit` of a batch in a wave, print each
such pair: the wave, the shared files, and two ways out. You can merge the two batches into one, or
move one to the next wave. fr guesses a batch's files from its pull request. With no pull
request yet, it reads the `files:` of each phase of the plan the batch's run wrote on its
branch, and with no plan it takes the paths its issues name. Each line says which of the
three it used (`PR`, `plan` or `cited`). When a plan cannot be read, one more line names the batch
and the reason, and its cited paths are compared instead. It leaves out generated files and the version files,
because the queue settles those itself. The verbs still write the batch, and the later
dispatch brief tells the session that whichever batch lands second gets the conflict hand-back.

The merge queue also looks at files to choose its order, but only at each pull request's own
changed files, never a plan or an issue. A waiting pull request that changes a file a pull
request ahead of it also changes goes behind the ones that share nothing.
"Ahead" means already built, or earlier and not itself moved back. So with A, B and C ready in
that order, where B shares a file with A and C shares a file only with B, the queue takes A, C,
B. A pull request already built never moves, the wave's close-out stays last, and a pull
request whose files fr could not read shares nothing; the driver says so once for each pull
request and head. The order moves nothing between waves.

## What does one pass do?

The driver runs in passes. Each pass starts by re-reading the forge, so it works from what
is true now, not from what it remembers. In order, a pass:

1. **Reports what it will not touch.** The driver leaves alone a batch holding an issue that
   another scope has claimed. It also leaves alone a pull request on a batch branch that is
   not that batch's, or one by an author the repo has not allowed (`pr_authors` in
   `.fr/triage.yaml`, by default you). It names a pull request that is not the batch's once,
   and never merges it. It reports a batch another scope holds as held on every pass.
2. **Merges what is ready, through one queue.** Every merge the driver makes goes
   through the merge queue. Each repo has one queue, and it runs whenever the driver runs. It
   has no waves: a pull request joins it as soon as it is ready, whatever its wave. A pull
   request enters the queue only when it is open, its checks are green, it carries
   **your** `approved-fr` label (fr counts it only when the account that last added it
   holds write, maintain or admin permission on the repo, never a bot account; otherwise it
   says so, and someone with write permission removes the label and adds it again), and its
   run has delivered: every run cursor at the pull
   request's head that names its branch records `deliver` done. In a repo that keeps its
   run files on the `fr` branch (placement quiet or stealth), the driver reads the cursors
   from that branch by the pull request's head branch. A repo whose `fr` branch it cannot
   read is a refusal with the fetch that fixes it, never "no cursor". Your approval is for the
   head you labelled: fr takes the newest head pushed before the label from the forge's record
   of pushes to the branch, and the record must end at the head the pull request has now. A head
   pushed after the label counts only when it follows the labelled head and keeps the same
   change. A force-pushed head never counts. When the forge cannot say which head came first
   (a pull request from a fork, or a record that does not reach back to the pull request), the
   pull request shows `unapproved` and fr says why. After a head that does not count, you
   remove the label and add it again at the current head. The driver marks nothing ready for you before you approve it: it holds an
   unapproved pull request as awaiting approval, and the queue goes on without it. It holds
   an approved pull request whose run has not delivered as "approved, not delivered", and
   never marks it ready or merges it. A pull
   request you approved that is still a draft is marked ready by the driver when the queue
   builds it. Your
   approval belongs to the pull request's own changes, not to one commit: a merge of the
   base branch with no conflict to resolve, or an empty commit, keeps it. Other changes to
   its diff void it and remove the label: an edit (even to spaces or to a binary file), a
   block of changes moved to another place in the file, a merge you resolved by hand, and a
   branch rewritten. If git cannot read the diff in one pass, the approval is held for that
   pass and the label stays.

    Your label is the approval, so taking it off ends the approval. The driver records
    that and writes nothing to the pull request. To approve again, add the label again.
    If you add the label while the pull request has a conflict the queue cannot resolve,
    the driver waits: it keeps the label, records nothing, and says so once. When the
    conflict is fixed, it records your approval at the new head, so you do not need to
    approve a second time. Each time the driver removes the label itself, it writes one
    comment on the pull request that says why and what to do next. It writes it once per
    head, and not at all when the repo turns comments off.

    The queue never changes a pull request's branch. It builds each ready pull request on
    the base branch and on the ones ahead of it, tests that combination on a branch of its
    own, and lands the longest green run with one atomic push.

    On `fr-queue/**` pushes, quiet CI reads each combination's `fr-queue-v1` trailer
    back to the fetched default branch. Each names its predecessor and the pull request,
    head, branch and fork owner, or identifies a release on top. The trailer name is
    reserved: do not use it in a pull request title or replayed commit message. A slot
    built by an older driver without that record must be rebuilt by the current driver.

    The queue works in **trains**. When no train is being tested or landed, it takes the
    ready pull requests, up to its depth, as one train and builds their combinations. A pull
    request that becomes ready while a train is tested waits for the next train, and nothing
    is built for it until then. When each slot of the train has a result, the queue lands
    the green slots before the first red one in one push, and the train ends. A red slot is
    first built once more inside its train. If it fails again, its pull request leaves the
    queue and goes back to its session, and the pull requests after it join the next train.
    If the base branch moves under a train for any other reason, the queue builds the same
    train again on the new tip. A landing push that finds the tip moved lands nothing, and
    the next pass builds the train again on the new tip.

    A repo can let its trains make its releases: `release: train` under `queue:`, with
    `release_program:`, the repo's own release program as a list of arguments (super-fr's
    is `scripts/release_program.py`). Each slot then ends with one more commit,
    the release commit for the pull requests up to that slot. CI tests the slot with that
    commit, so the suite runs at the new number, and the landing push moves the base branch
    to the release commit of the last green slot. The next slot is built on the slot's own
    combination, not on its release commit. The driver runs the copy of the program at the
    tip of the base branch, never the copy in a slot, because only that copy was reviewed: a
    pull request that changes the program changes the release from the train after it lands.
    The program runs with no forge token in its environment, on a throwaway repository of
    its own that shares nothing with the driver's clone. The driver then takes only the
    files the program changed and makes the release commit itself. A symlink in the slot is a
    plain file in that repository, and a release that changes one builds nothing. Before
    the program runs, the driver reads the tags from git and the pull requests the base
    branch's first-parent history names since the last final release. It reads each of
    those pull requests and each pull request of the train from the forge, with its labels.
    From them it works out which gates still wait, and it hands the program that verdict,
    the pull request records and, under the quiet placement, the commit of the `fr` branch.
    The program reads the change fragments from git itself: under quiet from that `fr`
    commit, under `repo` from the slot's own `.changes/`. A pull request or a label the
    driver could not read does not stop the build: it makes the gate state unknown, so the
    program can cut a release candidate at most, never a final. The program decides a final,
    a release candidate or none. It computes the number from the tags, never from the
    version files. If the driver cannot read the tags or the `fr` commit, the program
    refuses, or the program fails, no slot is built, so no slot is tested without the
    release it should carry. A slot built on a slot of the same train counts every pull
    request of the train up to it. A merge-ref proof never counts for a slot with a release
    commit. `release: train` needs `land: push`, and no `version:` block.

    A red slot that carried a release is built once more without it. If it is red again,
    the pull request is at fault and goes back to its session. If it is green, the release
    is at fault: the queue lands the slots before it, with their release, and the train ends.
    After two such trains in a row, the queue stops putting a release on its trains, so pull
    requests still land, and the board says so. `fr triage queue release --retry` lets the
    next train carry a release again. Just before the landing push, the driver makes the
    release again from the same inputs. When the kind, the number or the notes changed, the
    train is built again. When the commit it makes differs from the one recorded, the queue
    halts and lands nothing, because the record could have been written by someone else.

    When no pull request is ready and no release is blocked, the driver asks the program
    whether a release is owed for the base branch as it stands, for example after
    `fr gate pass` passed the last gate. If one is, it forms a train that holds only the
    release commit, and lands it once CI is green on it. `fr triage queue release --version
    <X>` asks for a train with that number; the program refuses a number that is taken, not
    above the last final, or a final that a gate still holds. A refused number is recorded,
    the board shows why, and pull requests keep landing; `fr triage queue release --cancel`
    drops an asked number. A release that landed but has no tag yet is not owed again, so
    the driver does not run the program for it. The release workflow then only checks the
    tip of the base branch and tags it, on every push to it and once a day; it tags only the
    number the program makes from the inputs the release commit records. See the merge
    protection page.

    In a repo that turns it on,
    a pull request alone in the queue can skip the wait for its own run. Its combination
    has the same parents and the same files as the merge GitHub tests for the pull request.
    The repo turns this on with `trust_merge_ref: true` under `queue:` in its
    `.fr/triage.yaml`, and only when its pull request CI checks out that merge (the default
    of `actions/checkout`), not the pull request's own head; it is off by default. If the
    base branch has not moved since the queue recorded it, and the checks passed on runs of
    that pull request alone, against the default branch, started after that and after
    GitHub last rebuilt that merge, and no other pull request uses the same branch, the
    driver treats the combination as green. GitHub rebuilds the merge a little after the
    base branch moves, or when the pull request changes its base, so a run started before
    the rebuild may have tested an older merge. GitHub links a run to every pull request
    with the same branch, so a second pull request on that branch could stand in for the
    first. It still pushes and lands it the same way. When the queue lands by push and a
    rule on the base branch requires a check, the driver does not use this shortcut. That
    rule checks the exact commit pushed, so the combination waits for its own checks. A
    green run on the merge does not count there. With `--yes` it records this once as a
    `queue_trusted` event, a record only: the driver checks the proof again on every pass
    and never takes the event as proof by itself. If any read fails, the combination waits
    for its own checks, and the driver says why once. The queue has two kinds of entry: a
    batch's pull request, and a pull request you add yourself (below). Both enter under one
    rule: open, approved at its head, its own checks green, no conflict, and no `gate:ops-pre`
    still open. fr's own close-out, archive and housekeeping pull requests are not entries:
    in a repo the driver serves, a close-out opens no pull request at all. A record an
    older driver wrote with such an entry shows that entry as `legacy`. When the checks of a combination fail twice, or the
    pull request conflicts, it leaves the queue and the driver hands it back to the batch's
    session if that session is idle or done, at most twice per dispatch. A done session has
    finished a turn and still takes a message. If the session is gone, or
    after those two hand-backs, the pull request shows under **Needs you now**. A cancelled
    check does not count as failed. CI cancels a run when a newer run replaces it, so the
    driver waits for the new run. If no new run comes within `queue.check_wait_minutes`, the
    check shows under **Needs you now**, the same as a check that never reported. Some
    conflicts are not real, and the queue settles them itself. Two pages that both moved
    their `reviewed:` date keep the later date. A generated file, or a generated block in a
    page, is written again by the commands the repo lists as `mirrors:` in
    `.fr/triage.yaml`, and the files those commands write in whole are listed as
    `generated:`. The commands come from the base branch, but the scripts they run come
    from the pull requests in the combination. The queue trusts that code as far as it
    tests it. The commands run in a copy of the files with no git folder, with no forge
    token, no SSH agent and an empty home folder, and the queue takes back only the
    generated files they wrote. This keeps a mistake small, but it is not a sandbox: the
    commands run as your user. If a command fails, or it changes any other file, the pull
    request goes back to its session. A repo whose
    base branch requires a forge merge queue, or that has not said how its checks run on the
    combinations (`queue.ci` in `.fr/triage.yaml`), is held, and the driver says what to add.
    A pull request that `gate:ops-pre` holds is not admitted until the DevOps stage passes
    it. A batch's pull request is held this way when its run's plan has a pre-merge op, with
    or without the label, since anyone who can triage can remove a label. A plan the driver
    could not read holds it too, and the line says why. A debug batch needs no plan when
    its only run completed the shipped `fr-debugging@1` workflow, recorded its debug
    journal and delivered this pull request, and the feature records this head and holds
    no plan. If two active batches claim the same branch, naming just the debug batch
    does not clear the hold. An explicit `gate:ops-pre` still holds it. The pass is
    the label `gate:ops-pre-passed` with its marker (see
    [fr-devops-gate](fr-devops-gate.md)). The driver admits it only with that pass at its
    current diff, then lands it like any other entry. Post-merge ops hold nothing behind it,
    and other entries land while they are open. A batch whose `after` names a merged batch waits
    until every `ops-post` instance of that batch's PR has passed. After it lands, **Needs you
    now** names `fr ops gate --run <id>`, where the id is the name of the run's cursor file.

    **How you see the queue.** Each pass prints one line per repo: the base, then each
    pull request the queue knows with exactly one state, then what has landed. The states
    are a closed set:

    - `unapproved`: no approval at its head yet;
    - `ready`: admitted, and waiting for a place in a combination;
    - `red at <sha>: <checks>`: its own head, or its combination, failed the named checks;
    - `conflicts: <paths>`: it does not merge cleanly, in the named paths (`paths unknown`
      until the driver has tried the merge);
    - `gated: <gate>`: a pre-merge gate, such as `ops-pre`, is still open;
    - `waiting: <why>`: the rule does not admit it yet, for a reason the other states do not
      name, such as CI still running, another base branch, or a held queue; a gated pull
      request that waits for an earlier wave shows `waiting: gates of wave <N> (#<n>, …)`
      with the merged pull requests it waits on;
    - `in train <base> slot <n>`: it is in a combination under test;
    - `landed <sha>`, and `legacy` for an entry of a kind the queue no longer has.

    A pull request that closes without landing leaves the line. The Batches page shows the
    same lines, and `fr triage queue list` prints them at a terminal. It reads only the state
    that `fr triage collect` wrote, so it changes nothing and asks the forge nothing. A pull
    request you added that the driver has not yet built is on the list too. Each queued pull
    request also carries one comment that starts with `<!-- fr-queue -->`. The driver edits it
    as the pull request moves: queued at a place, testing in a combination, ejected (with
    why, and what to do), or landed. Only a pull request in the queue has one, and the place
    counts entries that are in testing. The driver trusts only a comment
    that a trusted author wrote. No comment is written where `forge.comments` is `off`. Problems go to **Needs you now**, each with a command to paste. A report lists
    the pull requests that the queue landed or ejected. It shows the CI cycles, the wall time
    and the approvals of each, and it goes on the Batches page. A record that an older driver
    wrote can also name deferred pull requests and the release its drain asked for; the
    report still shows those.

    **When the queue halts.** A push the remote refuses, or a merge the forge refuses, halts
    the queue. It then builds and lands nothing, and **Needs you now** says why. Fix the
    cause and run `fr triage queue retry <owner/repo> --yes`. Without `--yes` the
    command only prints what it would do. The next pass builds again. A refusal that
    persists halts the queue anew. One refusal is not a halt: a push refused only because a
    check the base branch requires has not yet reported on that commit, when no other rule
    refused it. The driver tries the push again on each pass. If the check still has not
    reported after `check_wait_minutes`, counted from the first refusal the record holds,
    the queue halts and **Needs you now** says why. A push that a rule or a permission
    refuses stays halted when the base branch moves. Only `fr triage queue retry`, or a
    change of `queue.land`, lifts it.

    **Gated pull requests wait for their wave.** A pull request with a post-merge gate
    (`gate:tester`, `gate:ops-post`, or an instance of one at an environment) joins the
    queue only when every pull request merged since the last final release that still waits
    on such a gate is of its own wave. A gate on a pull request merged before that release
    holds no final, so it parks no wave. When fr cannot read the last final release, no gated
    pull request joins, and the line says why. A pass label counts only when an account with
    write permission that is not a bot added it, as for a release. If anyone else added it,
    the gate still holds. When fr cannot check who added it, no gated pull request joins, and
    the line says why. The board reads the same release and pass labels for the repo of the
    clone it runs in. For another repo, it shows the gated pull requests as waiting and says
    that it did not read them. A merged pull request also waits when it merged before `gate:ops-pre` passed, or
    when it carries a gate label fr cannot read, as `fr release status` counts it. When none waits, the lowest wave with a gated pull request ready goes first. A pull
    request with no post-merge gate joins from any wave, and one you added belongs to the
    wave whose gates are open. Until it joins, a gated pull request is on the waiting list.
    The queue builds nothing for it and runs no CI for it, and its session holds no slot. A
    conflict with the base branch is shown on its line, but it is not handed back while the
    pull request waits. When fr cannot read which merged pull requests still wait on a gate,
    or a pull request's own labels, no gated pull request joins, and the line says why. This
    keeps the gate walks of one wave apart from the next, so that a final release can be cut
    between waves. An instance at an environment that the repo lists with `holds_final:
    false` (`environments:` in `.fr/settings.yaml`) holds only its feature's close-out, so it
    is not counted here. The driver reads that list from each repo's clone. The Backlog and
    Batches pages use the same reader, but only for the repo of the clone their command runs
    in. Where the list was not read, every instance counts, and the waiting line says that
    the list was not read. When the repo lists no environments, every instance counts too.

    **Adding a pull request of your own.** `fr triage queue add --pr <n>` puts any open pull
    request of the repo into the queue, if it is based on the default branch and comes from
    the repo itself by an allowed author. `fr triage collect` must have read it since it
    opened, so run collect first. It lands once you add `approved-fr` and its own checks are
    green, and then joins the queue like a batch's pull request. When its own head is red or
    conflicting, `fr triage queue add` still adds it, and prints a note with that state: the
    failing checks, or the paths. The queue holds it out until its head moves, and **Needs
    you now** names it at once, because no session will fix it for you. If fr cannot read its
    checks, the note says so and the add stands. If it has not landed after `queue.stall_hours`,
    counted from when you added it or from the queue's last landing, **Needs you now** names
    `fr triage queue remove --pr <n>`, which takes it out again. A pull request the driver will not admit, for example one whose author is
    no longer allowed, goes there at once. This works in a repo with no batch too. The driver does not stop
    while a pull request you added is open and has not landed: it keeps running until it
    lands, you remove it, or it shows in **Needs you now**.
    With `--preapproved`, the driver adds `approved-fr` itself at each head whose checks are
    green and that does not conflict, while you are an allowed author, the login fr acts as
    holds write permission, and the pull request is still based on the default branch. It first comments the
    head and the change it approved, then records the approval at that head, and only then
    adds the label. So a push before the driver looks again does not slip in unchecked: it
    changes the diff and cancels the approval. Any later green push to the branch lands,
    so remove the pull request to stop it. While the repository's settings turn off forge
    comments or labels, the driver approves nothing: it writes no comment, label or record,
    and says so once.

    **No waves to leave.** The queue has no waves, so a batch that cannot merge holds no
    other batch back: the others land when they are ready. `fr triage batch defer` and
    `fr triage batch requeue` are gone, and each says so in one line. To stop a batch, run
    `fr triage batch cancel <id>`. Waves still order the work: the driver starts the batches
    of the lowest wave first, and it does not wait for the wave before it to finish.

    **Only a repo off the product branch.** The driver serves only a repo that keeps fr's
    files on its `fr` branch (the quiet or stealth placement). A repo whose placement is
    `repo` is refused: the driver dispatches and merges nothing there, and **Needs you now**
    names `fr placement move --to quiet`. `fr triage batch dispatch`, `adopt` and `fr triage
    queue add` refuse it the same way, before they write anything. A placement that fr cannot
    read is refused as unread, never taken for `repo`.

    When a batch pull request's checks fail, the driver hands it back to the batch's session
    if that session is idle or done, at most twice per dispatch. This holds for a draft as well as
    for a ready pull request, approved or not. A red pull request is handed back only once its
    run has delivered at that head, or has no run cursor. While the run is still at a step, the
    run's own loop owns the red head: the driver says so once and shows no need for it. If the
    run is at a step but its session is gone, no loop is left to fix the head: the driver hands
    it back as before, records that no session can take it, and the pull request shows under
    **Needs you now** as a red pull request its session cannot fix. While the
    cursor cannot be read (no clone, a failed read, or a read at an older head), the driver says
    once that the hand-back waits, and the pull request still shows under **Needs you now** as
    failing CI. A pull request with red checks is never shown
    as awaiting approval. If the session is gone, or after those two hand-backs, the pull
    request shows under **Needs you now**.
    Before it hands a pull request back, the driver checks one thing. Sometimes the gate
    check failed only because a job in the same CI run was cancelled, for example when a job ran
    out of time or its runner was lost. The session cannot fix that, and a re-run clears it. When every
    failing check is a gate check, each of those runs is a finished pull-request run of
    `ci.yml` on its first attempt, at least one job in it was cancelled, and no job in them
    failed for another reason, the driver
    re-runs the failed jobs of those runs instead of handing the pull request back. It does
    this once for each head. While that re-run goes, the driver says once that it waits and
    hands nothing back. If the forge still does not show the re-run after 30 minutes, the
    driver hands the pull request back. If the re-run fails again, or the forge refuses to read or to re-run, the
    driver hands the pull request back as before and says so once. The merge queue's own builds are not changed.
    The driver never approves, and it never waits for CI inside a pass.

    **When you upgrade:** the old driver merged a ready pull request in any repo. The queue
    does not. A repo with no `queue:` block merges nothing, and the driver says so under
    **Needs you now**. To restore merging, add `queue: {ci: push}` to `.fr/triage.yaml` and run
    every workflow that reports a required check on pushes to `fr-queue/**`. A repo with no
    CI at all takes `queue: {ci: none}`.

3. **Closes out what merged.** The driver closes each landed batch out itself, in the same
    process, as soon as it is ready. It does the same work as `fr closeout feature`, by
    calling that close-out directly in its own process: one commit and one push to the `fr`
    branch. No session starts, and no branch or pull request reaches the repo. The batch
    does not wait for the rest of its wave or for another close-out in the repo.

    If the close-out is held, for example because a Test Plan step has no outcome or an
    issue could not be filed, the driver records the hold and shows it under Needs you now.
    The entry gives each reason and the command that records the missing outcome. The
    driver does not try again on every pass. It tries again only after something changes in
    the files the close-out reads on the `fr` branch. These are the files in the
    feature's directory, `after-merge/` included. An outcome recorded after the merge goes to
    `after-merge/`, so recording it is enough. To try again sooner, run `fr closeout feature
    --feature <branch>` yourself: the driver sees that the feature is closed out and records
    it.

    A close-out can also be refused, for example when the forge cannot be read. A refused
    close-out writes nothing, so the driver shows the refusal under Needs you now and tries
    again on each pass. If the driver cannot read where a repo keeps fr's files, it starts
    no close-out of any kind there, and it shows the read failure under Needs you now. If
    it cannot tell whether a held close-out's files changed, it says so and does not try
    again until it can.

    A batch that the queue landed is ready for its close-out at once. A batch that merged
    outside the queue waits for its release commit, or for ten minutes. The close-out starts
    only when every landed batch of the wave is ready and the driver could read its state.
    A batch that is gated, held, or already has a close-out of its own does not count, and a
    batch with no wave stands alone. Until then the driver names the batches it waits for,
    and why. A paced pass that would
    otherwise read nothing still reads a repo whose ten minutes ran out since the last pass.

    Before it archives, the close-out migrates the artifacts it is about to archive. A run
    cursor written for an older version can be stale after a feature merges. The close-out
    runs `fr migrate artifacts --yes --path <file>` for exactly those files, as its own
    commit. Then it archives. The driver accepts that commit as part of the archive, as
    long as it changes only files the archive moves. A migration that rewrites the whole
    repository cannot run per file, and the close-out then stops there as it always did.

    A close-out session can go on working after the driver gave up on it and ended it with
    no pull request, and open one later. The driver notices that pull request on the
    close-out's branch. If no other close-out of the same batches is open or merged, it
    reopens the close-out and does not start a second one, and its line names the command
    that records the pull request. If another one is open or merged, two pull requests now
    close out the same batches: the driver shows both under Needs you now and changes
    neither, and you close one. After a `post_merge` that rebuilds the tools, the driver also
    leaves alone any session it started in the same pass or in the last ten minutes, so a
    session that is still loading is not restarted
    ([herdr control sessions](../herdr-control-sessions.md)). Under herdr-core it restarts no
    session at all, because hc cannot show a draft that a restart would discard, and it says
    once how many it left alone.

    A batch held by an unpassed `gate:tester` or `gate:ops-post` (or an environment instance of
    either, such as `gate:tester@prod`) waits, and so does one with a mistyped gate label such as
`gate:ops-post@Prod`, which the driver reports until you fix the label. The wave's
    close-out leaves it out. Its own close-out follows once its gate passes; see
    [exit gates](fr-exit-gates.md). The close-out opens no pull request, so the driver merges
    no archive pull request. The driver no longer exports a finished
    wave's state into the repo and opens no pull request for it: the state of a scope is its
    `fr-triage/<scope-id>` branch, and nothing else. A repo's `.fr/triage.yaml` that still
    carries an `export:` key is refused, naming that branch. A pull request that an older
    driver opened for an export is an ordinary pull request now, and the driver leaves it
    alone: close it. The `fr triage state export` and `import` commands still copy the state
    by hand.

4. **Dispatches what may start.** It counts the batches in flight (dispatched, or with an
   open pull request) over every batch in the state file. A batch whose pull request is on
   the waiting list (its wave's gates are not open) takes no slot, so later waves' finished
   work never starves a batch of the open wave. The planning step and the step that
   starts sessions read that one count: the plan names the batches that hold a slot, and the
   second step counts from the plan, never from batch stages. If the second step must still
   refuse a dispatch the plan ordered, it prints a warning with its own running count, the cap
   and the batches the plan counted, never a plain hold. While that count is under the cap,
   it starts the next batch by wave, then merge order, then id. It skips any batch whose
   `after` batches have not all merged. A landing the queue made frees its slots on the next
   pass, not in the pass that made it.
5. **Tidies.** The driver closes a finished batch's sessions, and the close-out session
   once every batch it closed out is finished. When it sees a wave go from
   unfinished to finished while duplicate candidates exist, it prints one `dedupe` line
   naming the `fr triage check` command to judge them.

Each action prints one line, in the same words whether the driver runs once or in a loop,
and a pass ends with a one-line summary. A pass fetches each repo at most once. If that
fetch fails, every later read of that repo in the pass sees the same failure, and the pass
does not try again.

## What happens when a pass fails?

A looping driver sorts every failure into one of two kinds.

- A **transient failure** is one that another pass may heal: a forge call that timed out, a
  push that the remote refused (a permission or a hook), a git error. The pass ends and the
  driver waits. The wait starts at `--interval` and doubles after each failed pass in a row,
  up to 15 minutes (or `--interval`, if that is longer). The first pass that works resets it. After ten failed passes in a row,
  the driver stops, as if it had met a refusal.
- A **refusal** is one that only you can fix: another writer moved the state ref, another
  driver holds the scope, the forge cannot do what the driver asked, or a setting fr reads
  strictly is wrong. The driver stops with exit 2 and keeps its lease. It writes the
  cause, the message, the time, the fr version and the command to resume to the scope's
  `driver.yaml`. It also renders the Batches page once, so the stop shows there.
  Under **Needs you now** a **Driver stopped** row names the cause and the command to run,
  until the driver passes again.

`--once`, a run without `--yes` and the cloud entry `fr triage drive pass` keep their exit
codes for every failure.

A pass can also meet state that a newer fr wrote: a `facts.json` or `judgements.yaml` whose
schema number is higher than this fr reads. Trying again cannot help, so the driver does not
retry and does not treat it as a transient failure. If a newer fr is already installed on this
host, the driver ends its loop and restarts on it. If not, it stops with exit 2, names the file
and the schema, and tells you to install an fr that reads it and start the driver again. The
failure ledger counts it under the cause `state:newer-schema`.

Every refusal, every transient failure and every crash is counted by cause in a **failure
ledger**, `driver-failures.yaml`. The ledger and `driver.yaml` live on this host and never
travel in the state ref. A cause never holds message text, so a host name or a path cannot
leak through it. `fr triage drive failures` lists the causes, the most frequent first.
Add `--file --yes` to file one issue per cause that has none, in the scope's state repo
(or the scope's own repo). The command files each cause once, adds a comment when its count
grew, and files a new issue when the cause recurs after its issue was closed. It never
writes the message into the issue.

## How do you keep it running?

`fr triage batch drive --supervise --yes` runs a **supervisor**, and the supervisor runs the
driver as its child. It does not take the lock or the lease: the child does. It needs a
loop, so it does not combine with `--once`, and it needs `--yes`.

The supervisor restarts the driver when it ends in a way you did not ask for. An exit
with code 0, 2 or 3, or a clean stop on SIGINT, SIGTERM or SIGHUP, is deliberate: the
supervisor ends with the driver's code. After a stop on a signal, that code is 128 plus
the signal number (130 after an interrupt or a SIGTERM stop). Any other exit code, or a
death by another signal such as SIGKILL, is a crash.

The supervisor waits 5 seconds before the first restart and doubles the wait each time,
up to 5 minutes. If the driver crashes a sixth time within 30
minutes, the supervisor stops as a refusal with cause `crash-loop`, and the board shows it
as above. Each crash is counted in the ledger as `crash:<signal or code>`.

The supervisor never detaches. It stays in the session that started it. When that session's
process ends, or the supervisor receives SIGHUP, SIGINT or SIGTERM, it sends SIGTERM to the
driver and SIGKILL after 10 seconds if the driver is still alive, then exits 0. The driver also checks
that its supervisor is still its parent, between passes and during its waits, and stops
cleanly if it is not.

`fr triage drive status` tells you what holds the scope, and changes nothing. It shows the
driver's pid, whether it is alive on this host, which process supervises it, how many
restarts there were, when the last pass ran and the last refusal. It exits 0 when a live
driver holds the scope and 3 when none does. A lease that another host holds is reported
as held elsewhere and is not probed.

Everything a looping driver and its supervisor print also goes to `drive.log` in the scope's
state directory, one line each with a UTC time and a kind: `pass`, `action`, `transient`,
`refusal`, `restart` or `stop`. The file stays on this host. At 5 MB it moves to
`drive.log.1`, and the next file replaces the previous one, so two files at most remain.
`fr triage drive log` prints the last 50 lines, `-n N` changes the count, and `-f` keeps
printing new lines until you press Ctrl-C. The Batches page shows the newest 50 entries in
an **Activity** panel, newest first. With no log, the panel says no driver has run.

## Why is there a cap?

`--max-inflight` (default 4) is the most batches that may be in flight, dispatched and
unmerged, at once. It counts every batch in the scope's state, not only the ones you gave
this run of `drive`. The cap exists because every in-flight batch is a live agent session
and an open pull request somebody may have to review; a wave of fifteen would bury you.

## When does it merge, and what does it refuse?

The driver refuses to merge any of these:

- an unapproved draft;
- a pull request whose checks are pending, failing or absent;
- a pull request without your label;
- a pull request from a fork or a foreign author;
- a batch another scope holds.

It refuses to guess. When a push alters a batch's diff, fr removes the label, and you label
it again: you approved those changes, not a branch.

The driver hands a real merge conflict back to the batch's session when that session is
idle, or to a fresh session on the batch's branch. It does not wait for the queue to take a pull request. Each pass it tries every open batch
pull request that the forge shows as conflicting, draft or ready, approved or not. A pull
request that the queue holds in a slot is left to the queue, which rebases or ejects it. The try is a trial merge with the default
branch in a scratch checkout that the driver always removes. It uses the real merge's rules
for version files and lock files, so one that the driver would resolve is not a conflict. It
also sorts the conflicts as the queue's build does: a `reviewed:` stamp is not a conflict.
A generated block or a whole generated file is not a conflict either, but only when the repo
declares `mirrors:`.
The try does not model a rebase or a mirrors run that fails.
The driver tries a given head against a given default-branch commit once for each process.
A pull request that has been handed back for its current head is not shown as awaiting
approval: its card says it is conflicting and handed back. The brief says to merge the base without
rebasing, and to regenerate generated files rather than resolve them by hand. A batch gets
two hand-backs; after that it sits in the board's **Needs you now** until you resolve it. A batch
with no session to take the conflict, because it has no dispatch and no named runner, goes there at once.

When the queue ejects a batch's pull request for a conflict or a red combination, it writes
down that the session is owed a hand-back before it writes the eject. If the message then
fails, for example because herdr is down, the next pass sends it again. It stops once a
hand-back of the same kind is recorded at that head, whatever it delivered (to the session, to a
fresh session, held for you, or to no one), or when the head changes. A hand-back
still owed after 30 minutes shows under **Needs you now** as "Hand-back owed", with the pull
request and its head, and, when the session's status was read, what the session is doing (for
example, "its session is working"). While a retry sends nothing, the driver says each reason
once: the same reason is not repeated on every pass, but a new one (the session is now blocked)
is said.

In a repo whose queue lands by push and squashes or merges, a conflict the queue meets does
not send the session to the base branch. The brief names the commit the pull request will sit
on when it comes back: the last combination still standing in the queue, by its slot branch
and commit, or the base branch when none stands. That commit is what the base branch becomes
once the pull requests ahead of it land, so a session that merges it does not conflict again
when they do. If the commit stops leading to the base branch, because a pull request ahead
left the queue or someone pushed to the base branch, the driver sends the brief again with the
new commit. That second brief is free: it does not use up one of the two hand-backs. A pull
request whose branch still holds a combination that left the queue is not built at all. Its
session gets one brief to rebuild the branch without that commit, the only brief that allows a
force-push. The push may only replace the head the brief names: if the branch moved since, git
refuses it, and the session waits for a new brief. If no head the queue handed back earlier is
free of it, the pull request goes to **Needs you now**. A pull request that is not a batch has no session, so its Need names the commit to
merge. When git cannot answer one of these questions, the driver holds the pull request for
that pass and says so. If git still cannot answer after `queue.stall_hours`, for example
because the commit is missing from the driver's clone, **Needs you now** names the commit.

In the same kind of queue, the driver does not wait for a batch that shares a file with a
pull request ahead of it to reach the build before it looks for a conflict. On a pass that
builds, rebuilds and lands nothing, it tries to merge that batch's head onto the commit a
hand-back would name now, in a scratch checkout. The try pushes nothing. Its result is
recorded in the queue's record in the scope's state, so it is tried once for each head and
commit, whichever driver runs the pass: `--once` and the cloud driver, which start a new
process for each pass, use a result the same way a driver that keeps running does.
On a later pass, if the head and that commit are still the same and the try left a conflict,
the queue ejects the pull request and hands it back as it would for a conflict met at build.
The line says `found by a trial merge onto <commit> ahead of the build`. If either moved, the
driver tries again. When two pull requests conflict on the same file, only the first in queue
order is handed back on a pass; the second keeps its place and is judged again on the next
pass, so their sessions are not told about the same file at once. A clean try changes
nothing. A try that git could not run is said once, with git's reason, the pull request waits as if it were
clean, and the driver tries again on the next pass. Only batches are tried, and only when the queue lands by push with `merge` or
`squash`.

A repo can set `merge_method` in `.fr/triage.yaml`. The driver uses it before the forge's
default method, because the default is only the default of the person who asks. Without
either, the driver uses the one method the repo allows. Under the quiet and stealth placements the file is on the configuration branch. There the driver ignores the keys that run commands or decide merges (`post_merge`, the version commands, `mirrors`, `generated`, `pr_authors`, `queue`, `exit`, `export`) unless the forge enforces a pull-request rule on that branch. It says so once per repo. Where a repo allows several and fr
reaches the forge through REST only, the driver refuses every merge until you name one.

When the queue lands by push, only a merge commit works. GitHub closes a pushed pull
request as unmerged if its commit is a squash or a rebase. So the driver holds the queue
of a repo that chooses one of those two methods, and its message names the fix: set
`merge_method: merge`, or set `queue.land: merge` to land through the forge's merge API.
With `queue.land: merge`, a rebase lands, but the driver warns once. A rebase puts the
branch's own commits on the default branch, and a release that finds pull requests in the
first-parent log cannot see them.

The driver cannot answer a question, so it does not push to a repo that asks before a push.
When a repo's settings, read from the driver's clone of it, set `git.push: ask` or
`git.pr: ask`, the driver pushes no branch and opens no pull request in that repo. It still
pushes its own lease and state ref, which hold no work of the repo. Its merge
queue is held, and the queue line names the setting. Its close-out waits, and the close-out
line says why. Settings that fr cannot read hold
the repo too, because they might say `ask`. The other repos of the scope go on as usual.
`fr triage batch merge` runs the same queue and holds the repo the same way. Under `ask` you
land those pull requests and run `fr closeout feature --feature <id>` yourself, at a terminal.
`fr settings check` reports the conflict when `.fr/triage.yaml` sets `queue`, `post_merge`,
`version` or `post_merge_restart` under `git.push: ask` or `git.pr: ask`, and
names the setting that asks.

## Why can you stop it and start it again?

The driver keeps nothing of its own. It reads the dispatch, merge and close-out events
recorded in the scope's `judgements.yaml`, and the forge. Kill it between any two actions
and run it again: it repeats nothing the files can show. The one thing that can run twice is
`post_merge`, which is at-least-once; a command that is safe to repeat is a good
`post_merge`.

A `post_merge` often installs new code, because it runs the repo's install step. The host driver
notes the code it started with: the fr version, where the package lives and a fingerprint of
its files. After a `post_merge` that ran, it asks the installed fr for the same three facts.
If any of them changed, it ends its loop and restarts on the new code, and it says why on one
line. If none changed, it runs on. If it cannot read the answer (no answer within 30 seconds,
or an answer it cannot use), it runs on and says once why it could not read it. Driver runs
that cannot restart themselves, such as the cloud pass and `batch merge`, never do this.

When the driver stops cleanly, or stops to restart, it releases the scope's lease by pushing
one commit that removes only `lease.yaml` from the state ref. It builds that commit on the ref
state it last fetched or pushed, and pushes it only if the ref has not moved and its lease is
this driver's. The release reads no state file except the lease and the file that names the
state repo, so a state file that a newer fr wrote cannot block it. If it cannot push, the stop
says that the remote lease was left to expire, and why. A refusal keeps its lease, as above.
On every stop, a refusal too, the driver checks whether the state directory holds changes its
last push did not carry. If it does, or if it cannot tell, the stop says so and names
`fr triage state push`.

In loop mode it waits `--interval` seconds between passes (the flag's default applies when
you give none), and reads the forge again at the start of each. A lock file in the scope's
state directory refuses a second driver on the same host. The scope's drive lease refuses a
driver on another host, naming the holder, before that driver reads the queue: there is one
driver per scope. The merge queue runs only under the lease. `fr triage batch merge` takes
it as the drive does and releases it when it ends, a refusal or an error included. A scope with no state repo keeps its lease in its state directory, and
a driver that holds none is refused. Just before each landing the driver reads the lease
again, on the state ref too. If another holder took it in the meantime, the driver stops with
exit 2, names that holder, and pushes and writes nothing more; its state is pushed only on the
state ref's commit it last fetched or pushed, so nothing it wrote reaches the new holder. A
lease that cannot be read lands nothing that pass. A comment or label the old driver wrote in
its last moment stays, and the new holder's next pass writes over it what that pass decides.

Every fact the merge queue decides on is in the scope's state: a conflict met at a build,
a trial's result, when a landing began to wait on a check, which landing read back merged,
and what each slot held. A driver stopped after any step of a landing (slots pushed, checks
read, landing pushed, close-out written) is followed by one that ends in the same place: no
pull request lands twice, none is lost, and no combination whose result is known is pushed to
its slot again. `--yes` is what
makes it act: without it `drive` prints the plan one pass would follow and exits, loop mode
included.

`--once` makes a single pass. It exits 0 when it acted or everything is done, and 3 when it
did nothing and work remains (a draft, CI, a dependency, a blocked batch). It exits 2 when
it refused, and a forge write that fails exits 1. On the host, `--once --yes` refuses with
exit 2 and the looping command when its pass would dispatch a batch, because one pass
leaves the rest of the wave undone. `--single-pass` says the one pass is deliberate.

## Where do you act?

We built the driver around the few moments that are yours:

- **Approve.** Label a green batch pull request `approved-fr`.
- **Pass a gate.** A merged pull request holding `gate:tester` or `gate:ops-post` (or an
  environment instance of either) waits for you to walk it or pass it ([exit gates](fr-exit-gates.md)).
  The driver passes it alone only when its rows are walked and its recorded Test Plan steps
  and operations close it too. Otherwise it reports `gate-held`, once, naming each open item
  and the walker command.
- **Unblock.** A stopped driver, a blocked batch, a conflict past its hand-backs, a failed
  `post_merge` and failing CI on a batch each show under **Needs you now** on the Backlog page. It gives one
  row per item, each linking the pull request or issue.

`fr triage batches` writes the Batches page, `batches.html`: a Kanban of every batch by stage
with four "Needs you" lanes (developer, reviewer, tester, devops). While a driver runs with
`--yes` it re-renders that page on every pass. (`fr triage board` is the old name of the
command and still works.)

Every card of a batch with an open pull request starts with one line, its verdict: for example
"Approved, merges next", "Not ready: CI running", "Approved, not delivered" or "Not ready:
queue held: <reason>". Under it, the card lists the facts that verdict came from: whether the
run delivered, the checks, the merge state, the approval, whose move it is (the session, the
driver or you) and the next action, with a link. The page and the driver read one function, so
the page never says "merge ready" for a pull request the driver would hold. The page works
from the facts it collected, and it shows when that was, because the checks, an approval's diff
and the base branch can have moved since. A close-out or archive pull request gets the
same lines, with its trust rule where a batch has "delivered": the rule admitted it, or this is
why it did not.

The driver keeps the other pages current too. After the Batches page, each pass that
collected re-renders the Backlog, the Issues page and History. It also
renders Origins when `origins-facts.json` exists, and Architecture when `subsystems.yaml`
exists. Each page states when it was rendered. A pass that only plans (no `--yes`), one that
stands quiet because nothing changed, and an essential-only one (the quota is low) render no
page. A page that cannot be written gives one warning for each distinct cause, and the pass
goes on.

Architecture counts lines with git, so the driver measures only on the first pass of a
process that writes pages (a restart, or each wake of the cloud driver) and on a pass in
which a wave finished. Within a process, every other pass reuses that measurement. When the
scope's repo has no usable clone, Architecture renders with no measurement and the driver
says so once. It never shows a remembered one.

The driver also stores a snapshot, the record that the Backlog's "Since last report" and the
History replay read. It stores one on the first page-writing pass of a scope that has no
page memory yet, when the board differs from the last stored snapshot. After that it stores
one each time a wave finishes, and at no other time.

The driver keeps a small memory in the scope's state directory, in `drive-pages.json`: the
waves that were unfinished at its last page-writing pass, and whether a snapshot is still
owed. It holds no line counts. It travels in the state ref, so the rules are the same for the
host driver and for the cloud driver, which starts a new process on every wake. A wave that
finishes while no driver runs, or on a pass that writes no page, is snapshotted by the next
pass that writes pages. If the Backlog write fails on that pass, the snapshot stays owed
until a write succeeds. A file that is not exactly in that shape counts as no memory.
A snapshot taken by hand with `fr triage backlog` still
happens whenever the board changed.

## Where does it run?

On your machine the driver starts each batch's session through the `herdr` runner, so it
runs from inside a herdr pane, or through the `herdr-core` runner from inside an hc terminal. It can also run as a long-lived Claude Code cloud session that
runs `fr triage drive pass` on each wake. That driver runs no `post_merge`, because every
session it starts installs the current release first. The [cloud guide](../cloud-setup.md)
lists the prerequisites for that mode.
