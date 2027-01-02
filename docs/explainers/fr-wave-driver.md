---
title: "The wave driver: Running a Backlog Without Babysitting It"
date: 2026-11-12
draft: false
tldr: |
  Triage turns a backlog into batches, each one run and one pull request. The wave driver
  is the loop that takes those batches through to merged: it dispatches them in waves up to
  two limits, merges what you approved, and closes out what landed. What it decides on is written down, so you can stop it and start it again.
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-triage/SKILL.md
  - packages/fr/src/fr/triage/batch_drive.py
  - packages/fr/src/fr/triage/batch_drive_types.py
  - packages/fr/src/fr/triage/handback_rules.py
  - packages/fr/src/fr/triage/handback_plan.py
  - packages/fr/src/fr/triage/ci_rerun.py
  - packages/fr/src/fr/triage/ci_timeout.py
  - packages/fr/src/fr/triage/queue_timeout.py
  - packages/fr/src/fr/commands/triage_batch_cmd.py
  - packages/fr/src/fr/commands/triage_queue_cmd.py
  - packages/fr/src/fr/triage/wave_driver*.py
  - packages/fr/src/fr/triage/drive_limits.py
  - packages/fr/src/fr/commands/triage_drive_cmd.py
  - packages/fr/src/fr/triage/session_tabs.py
  - packages/fr/src/fr/triage/batch_dispatch.py
  - packages/fr/src/fr/triage/queue_handback.py
  - packages/fr/src/fr/triage/recovery_tests.py
  - packages/fr/src/fr/triage/batch_preflight.py
  - packages/fr/src/fr/triage/pacing.py
  - packages/fr/src/fr/triage/probe.py
  - packages/fr/src/fr/triage/activity.py
  - packages/fr/src/fr/triage/session_watch.py
  - packages/fr/src/fr/triage/supervise.py
  - docs/cloud-setup.md
---

## Why a loop and not a checklist?

[fr-triage](fr-triage.md) ranks a backlog and groups related issues into **batches**. A batch
goes the same way as any goal: one [fr-goal](01-fr-goal.md) run that ends in one pull
request. A batch created or edited with `--skill debug` runs fr-debugging instead.

Twenty issues become five or six runs, and then the work that is left is bookkeeping. You
start the runs in the right order and keep only a few going at once. You merge each pull
request when it is ready, and run the repo's install step so your tools match what merged.
You close out each finished run.

That bookkeeping is mechanical and easy to get wrong when done by hand late in the evening.
`fr triage batch drive` is the loop that does it. It does not judge anything, and no approval
is its own decision. When you approve a pull request in advance (`fr triage queue add
--preapproved`), it adds the label for you once the checks are green. Every decision that needs a person stays with you; the driver does
the rest, in the same order, every time.

The driver serves only a repo whose placement is quiet or stealth (see "Only a repo off the
product branch" below). So every `.fr/` file this page names is in the repo's configuration
space: on the `fr-config` branch under quiet, and on the tracking repo's configuration branch
under stealth.

<!-- site:figure wave-of-batches -->

<!-- site:illustration parallel-line -->

## What are batches, waves and `after`?

A batch carries two optional fields:

- **`wave`**, a number. Batches of the same wave may run at the same time. Lower waves go first.
- **`after`**, a list of batch ids that must be done before this one may start. A **merged**
  batch meets an `after` once its pull request owes no post-merge operation (`gate:ops-post`). If
  the driver cannot tell whether one is owed, it waits. A dispatch, or an open pull request, is
  not enough. An **obsolete** batch (never dispatched, and every issue in it is closed or waits
  for a live walk) has nothing that landed, so it no longer meets an `after` by itself: the
  dependent is **blocked** until you waive the prerequisite or remove it from `after`. A batch
  dispatched before this rule is left alone.

You set `wave` and `after` with `fr triage batch create` and `fr triage batch edit` (`--wave N`,
`--after ID`, the second repeatable). These verbs refuse a batch id that does not exist, a
batch that names itself and a cycle, and leave the file as it was. If a batch's dependency
ends up cancelled, abandoned, `partial`, obsolete or `left-scope` (its repo left the scope), the
driver reports the batch as **blocked** and never dispatches it until you waive the dependency or
remove it from `after`; that one needs you. A batch is also blocked while one of its issues is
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
because the queue settles those itself. Standalone commands using saved facts can
still flag those files if their exclusions came only from a local owner grant.
The verbs still write the batch, and the later
dispatch brief tells the session that whichever batch lands second gets the conflict hand-back.
It also tells a session under quiet to fetch the default branch, `fr` and `fr-config` before reading the plan
or configuration. The artifacts live on the `fr` branch, not the product branch.

The merge queue also looks at files to choose its order, but only at each pull request's own
changed files, never a plan or an issue. A waiting pull request that changes a file a pull
request ahead of it also changes goes behind the ones that share nothing.
"Ahead" means already built, or earlier and not itself moved back. So with A, B and C ready in
that order, where B shares a file with A and C shares a file only with B, the queue takes A, C,
B. A pull request already built never moves. A close-out is never in the queue. A pull
request whose files fr could not read shares nothing; the driver says so once for each pull
request and head. The order moves nothing between waves.

### The landings a dependent starts from

A merged prerequisite is not enough on its own. Its **landing** is the commit its pull request put
on the default branch: the merge commit the forge names, never the pull request's own head, so a
squash merge counts too. Before it dispatches a batch with prerequisites, the driver fetches each
repository, reads each merge commit and checks that the default branch holds it. On a runner whose
sessions run on this host it also checks that the batch's **start** holds the landings of its
prerequisites in its own repository: the HEAD of its workspace, else its local branch, else its
branch on origin. When there is none, it makes the branch at the default branch's commit it just
checked. A prerequisite in another repository is proven on that repository's default branch
alone, and a waived one's landing is not proven at all. Before the launch it records the landings for the branch in the
clone's git configuration, and the worker's brief says to enter with
`fr isolation up --branch <branch> --requires <sha>`, which refuses a checkout without them. On a
remote runner (`claude-cloud`) the driver checks only origin's default branch, and the worker makes
the same check in its own clone. `fr triage batch dispatch` and `fr triage batch adopt` ask the same
rule first (merged, no `ops-post` owed, the typed obligations read, or waived) and then make the
same proof. A prerequisite in another repository is checked in that repository's clone: give the
driver one with `--checkout <owner/repo>=<path>`. Without one, the dependent is held, and the
hold says to give the clone, waive the prerequisite or remove it from `after`. A command run by
hand reads only its own repository's clone, so for a prerequisite in another repository it says
to let the driver start the batch, given `--checkout <owner/repo>=<path>`, or to waive the
prerequisite or remove it from `after`; its other holds say "run the same command again" where
the driver's say the next pass. A merged prerequisite whose typed obligations cannot be read
waits, and the driver says why once, with the forge's error. The next pass checks again, for 10
passes; after that, the next pass that plans does. A command run by hand says to run it again. A forge that cannot list a pull request's comments (GitLab,
Gitea) never answers, and a waiver does not lift it: to start the
dependent without it, remove it from `after` with the printed `fr triage batch edit`, which
takes an `--after` change at every stage a batch is dispatched from (proposed, cancelled or
abandoned). A forge answer that cannot be read at all, whatever went wrong, is the same: that
batch waits or holds, and the pass goes on.

What it cannot prove **holds** the batch, and the hold says which prerequisite, the landing
expected, what was found, and how to recover:

| Hold | When | What to do |
|------|------|------------|
| `fetch-failed` | the repository could not be fetched, its default branch could not be named, or the driver has no clone of it | nothing, the next pass tries again; if origin's default branch was renamed, the printed `git -C <clone> remote set-head origin --auto`; with no clone, `--checkout` or the printed waive or edit |
| `landing-unread` | the forge read failed, or names no merge commit | nothing, or waive it if the forge never names one |
| `other-base` | the pull request merged into another branch | if origin's default branch is now that branch, the printed `remote set-head`; else bring that branch into the default branch, then waive it |
| `not-landed` | the default branch lacks the merge commit | nothing: the next pass checks again (see below) |
| `shallow` | a shallow clone cannot answer | `git -C <clone> fetch --unshallow origin` |
| `stale-start` | the batch's branch or workspace lacks a landing | the printed steps: fetch the default branch and merge it in |
| `start-unread` | the workspace, the branch or its record cannot be read | what git says, at the path it names; for a record value that names no landing, the printed `git config` command that removes it |
| `branch-taken` | a batch never dispatched whose branch is already on origin | adopt the session working on it (`fr triage batch adopt`), or cancel the batch; nothing is deleted |

A hold takes no in-flight slot and stops no other batch. The next pass checks it again, for 10
passes; after that, the next pass that plans does (one after a change on the forge or in the
judgements, or the next full pass). Each hold counts its 10 passes on its own: a
hold whose kind or finding changes is a new one, one that clears is forgotten, and neither another
hold nor the merge queue's own retries use them up. The batch starts once the last landing arrives, with nothing
more from you. A failed read of a merged pull request is asked once per pass and once per page
render, however many batches wait on it. A later move of the default
branch holds nothing. fr never changes a branch or workspace that exists, and the driver does not
replace, restart or start afresh a session whose branch lacks a landing recorded for it. `batch
adopt` of a batch with prerequisites needs the same proof. `batch dispatch` of a batch that is
already dispatched is refused as before, with no proof asked. A driver stopped at any point launches
the batch once when it starts again. The Operations and Overview pages show the hold; where they could
not read the clones, where a clone cannot be read, or where a clone's `origin/HEAD` names no
default branch, a batch with
prerequisites reads "its prerequisites' landings were not checked here" and is never shown as
next: the pages never contact origin or write a clone. A batch that waits for a prerequisite's
post-merge ops or for typed obligations that cannot be read is a Waiting card that says so, as
Next up does, whether its prerequisite's labels or the gate put it there, and waits for that
prerequisite. The
commands the pages print carry the page's own `--repo` or `--org` and `--dir` or
`--workspace`, so they read the same state.

### Waiving a prerequisite

`fr triage batch waive <batch> --after <prerequisite> --reason <text>` lets a batch start without
that prerequisite's landing. It takes only a prerequisite the batch names and that is finished
(merged, partial, obsolete, cancelled, abandoned or left-scope), and keeps the stage it was waived
at: if the prerequisite moves to another stage, the waiver no longer counts, and neither does a
waiver older than the prerequisite's last dispatch or cancel. A prerequisite that is reopened and
then becomes obsolete again without a dispatch keeps its waiver: nothing records that move. It
never lifts an `ops-post` hold. `fr triage batch edit` that removes a prerequisite from `after`
removes its waiver too, so adding it back waits for it again. When a waived prerequisite's
landing is recorded for the branch already, the next dispatch or adopt takes it out of the
record, and so it does for a prerequisite removed from `after` (an entry `--requires` added, with
no batch named, stays). A second waiver of the same prerequisite replaces the first. The waiver is the
batch's `waivers` list, not an event, and the brief names the waived prerequisite.

## What does one pass do?

The driver runs in passes. A pass of a looping driver, or of the cloud driver, starts by asking the forge what changed,
and reads again the repos that did (see **What wakes the driver** below). `--once`, and a run
without `--yes`, read every repo. In order, a pass that is not quiet:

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
   says so, and someone with write permission removes the label and adds it again; where
   `.fr/triage.yaml` lists `approvers:`, that account must also be on the list, and fr checks it
   on every pass, as [Who approves a merge](../merge-protection.md#who-approves-a-merge) says),
   and its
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
   pass and the label stays. Under the quiet placement the change fragment is on `fr`, not
   in the diff, so the approval also holds a digest of its path and text. A later change to the
   fragment voids the approval the same way, and the comment says the change fragment
   changed. If the fragment cannot be read, the approval is held. A label added before the
   fragment last changed is not recorded: remove it and add it again.

    Your label is the approval, so taking it off ends the approval. The driver records
    that and writes nothing to the pull request. To approve again, add the label again.
    If you add the label while the pull request has a conflict the queue cannot resolve,
    the driver waits: it keeps the label, records nothing, and says so once. When the
    conflict is fixed, it records your approval at the new head, so you do not need to
    approve a second time. Each time the driver removes the label itself, it writes one
    comment on the pull request that says why and what to do next. It writes it once per
    head, or, when the change fragment changed, once for each approval that ends. It writes
    none when the repo turns comments off.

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
    `release_program:`, the repo's own release program as a list of arguments (super-fr's is
    `scripts/release_program.py`). Each slot then ends with one more commit, the release commit
    for the pull requests up to that slot. CI tests the slot with that commit, so the suite runs
    at the new number, and the landing push moves the base branch to the release commit of the
    last green slot. The next slot is built on the slot's own combination, not on its release
    commit. The driver runs the copy of the program at the tip of the base branch, never the
    copy in a slot, because only that copy was reviewed: a pull request that changes the program
    changes the release from the train after it lands. The program runs with no forge token in
    its environment, on a throwaway repository of its own that shares nothing with the driver's
    clone. The driver then takes only the files the program changed and makes the release commit
    itself. A symlink in the slot is a plain file in that repository, and a release that changes
    one builds nothing. Before the program runs, the driver reads the tags from git and the pull
    requests the base branch's first-parent history names since the last final release. It reads
    each of those pull requests and each pull request of the train from the forge, with its
    labels. From them it works out which gates still wait, and it hands the program that
    verdict, the pull request records and, under the quiet placement, the commit of the `fr`
    branch. The program reads the change fragments from git itself: under quiet, those of the
    train's own pull requests at the release's `fr` commit, and those of the ones merged before
    at the `fr` commit the forge's push log gives for their merge (never later than the
    release's), under `repo` from the slot's own `.changes/`. A slot whose pull request's
    fragment is not the approved one is not built. A label the driver could not read does not
    stop the build: it makes the gate state unknown, so the program can cut a release candidate
    at most, never a final. A pull request it could not read does the same under `repo`; under
    quiet no slot is built, because its change fragment is not known. The program decides a
    final, a release candidate or none. It computes the number from the tags, never from the
    version files. If the driver cannot read the tags or the `fr` commit, cannot tell from the
    push log where `fr` stood for a merged pull request, or cannot read the change fragment of
    one in the train, no slot is built. The same holds when the program refuses or fails. So no
    slot is tested without the release it should carry. When builds have been refused for
    `queue.stall_hours` and none has gone through since the first refusal, a looping driver
    shows that as a Need with the cause, in its output and on the pages it writes. The time
    starts again after a restart, and after a pass that has nothing to build or whose queue is
    held. So `--once` and the cloud driver never show it. A page that you draw does not show it
    either. The time runs on while the open train waits because the driver cannot tell whether
    one of its pull requests is still approved. A slot built on a slot of the same train counts
    every pull request of the train up to it. A merge-ref proof never counts for a slot with a
    release commit. `release: train` needs `land: push`, and no `version:` block.

    A red slot that carried a release is built once more without it. If it is red again,
    the pull request is at fault and goes back to its session. If it is green, the release
    is at fault: the queue lands the slots before it, with their release, and the train ends.
    After two such trains in a row, the queue stops putting a release on its trains, so pull
    requests still land, and the board says so. `fr triage queue release --retry` lets the
    next train carry a release again. Just before the landing push, the driver makes the
    release again from the same inputs. When the kind, the number or the notes changed, the
    train is built again. It asks this of a slot with no release too: when one is owed now
    (unless the train carries none on purpose, after a red release), or a pull request's change
    fragment is not the approved one, the train is built again. When the commit it makes differs from the one recorded, the queue
    halts and lands nothing, because the record could have been written by someone else. When
    the driver cannot read what the release is made from, it keeps the train, lands nothing in
    that pass and tries again later, within the same limit as the check below.

    A train also stays as it is while the driver cannot tell whether one of its pull requests
    is still approved, because git or the change fragment could not be read. It says why, once
    for each cause. When a later read may still tell, it reads again on each pass, and asks for you
    once the same cause has lasted for `queue.stall_hours`. A driver that restarts counts that
    time again. When no later read can tell, it asks for you once the train has not moved for
    `queue.stall_hours`. Take `approved-fr` off that pull request to let the train go on without
    it.

    Before any landing push, the driver also merges the pull requests of the train again and
    compares the files with each tested combination. The parents of a commit do not say what
    files it holds, so a commit with the right parents could still carry something else. When
    the files differ, the queue halts and lands nothing. That can also happen when a command
    under `mirrors:` or `version:` changed since the build, or does not write the same output
    each time. `fr triage queue retry` then builds and tests the train again. When a merge
    cannot be made for another reason, such as a failed git command, nothing lands in that pass
    and a later one tries again (see **What wakes the driver**). After `queue.check_wait_minutes` of such tries the queue halts
    and names the cause.

    When no pull request is ready, no release is blocked and none is on an infrastructure hold
    (see **When a job runs out of time**), the driver asks the program whether
    a release is owed for the base branch as it stands, for example after `fr gate pass` passed
    the last gate. If one is, it forms a train that holds only the release commit, and lands it
    once CI is green on it. `fr triage queue release --version <X>` asks for a train with that
    number; the program refuses a number that is taken, not above the last final, or a final
    that a gate still holds. A refused number is recorded, the board shows why, and pull
    requests keep landing. When the driver cannot read what the release is made from, or the
    program crashes, the ask stands and a later pass tries again. An unread gate state does the
    same to an asked final, but an asked release candidate can still be made. While an ask
    stands and no release is blocked or on an infrastructure hold, no new train of pull
    requests starts; while a release is on that hold, trains of pull requests go on and land
    first, ask or not. `fr triage queue release --cancel` drops an asked number. A release that landed but has no tag yet is not
    owed again, so the driver does not run the program for it. A base branch that stands at a
    tagged release candidate can still owe its final, so there the program is asked. `drive`
    keeps running until such a train lands, even when every batch is closed out. It stops with
    exit 3 when the release is blocked or on an infrastructure hold, or could not be made in ten
    passes in a row, since then it needs you. The release workflow only checks the tip of the base branch and tags it, on
    every push to it and once a day; it tags only the number the program makes from the inputs
    the release commit records. See the merge protection page. A missing `release:` behaves as
    `none`, which runs the queue without releases. A repo still set to `workflow` is held
    without starting its batches or landing its queue entries. Its sessions are not re-homed or
    restarted, and its open PRs do not keep the driver polling. An unmet `after` dependency on
    that repo blocks the dependent chain. Other work continues, but even a gate in another repo
    cannot label its issues. When only blocked work remains, the driver stops with exit 3. A
    queue retry or release request must wait until you set `release: train` or `release: none`;
    you can still cancel a pending request.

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
    green run on the merge does not count there. The shortcut is also off unless a ruleset
    blocks force-pushes to the base branch: if the branch could move back, it could read as
    unmoved although a run tested the pull request on another commit. The driver cannot see
    who may bypass the ruleset, and it does not read classic branch protection for this. With
    `--yes` it records this once as a
    `queue_trusted` event, a record only: the driver checks the proof again on each pass that
    reads the repo and never takes the event as proof by itself. If any read fails, the combination waits
    for its own checks, and the driver says why once. The queue has two kinds of entry: a
    batch's pull request, and a pull request you add yourself (below). Both enter under one
    rule: open, approved at its head, its own checks green, no conflict, and no `gate:ops-pre`
    still open. A batch whose delivery relies on the merge queue also needs the queue proven
    enforced in that pass ([below](#when-does-it-merge-and-what-does-it-refuse)). fr's own
    close-out, archive and housekeeping pull requests are not entries:
    in a repo the driver serves, a close-out opens no pull request at all. A record an
    older driver wrote with such an entry shows that entry as `legacy`. If a collected
    close-out from that driver blocks a placement move, stop the driver and
    [check that exact item](fr-triage.md#when-an-old-collected-close-out-blocks-a-placement-move)
    rather than putting its archive in the queue. When the checks of a combination fail twice, or the
    pull request conflicts, it leaves the queue and the driver hands it back to the batch's
    session if that session is idle or done, at most twice per dispatch. A done session has
    finished a turn and still takes a message. If the session is gone, a
    conflict goes to a fresh session on the batch's branch, and failed checks show under **Needs
    you now**. So does either one after those two hand-backs. A cancelled
    check does not count as failed. CI cancels a run when a newer run replaces it, so the
    driver waits for the new run. If no new run comes within `queue.check_wait_minutes`, the
    check shows under **Needs you now**, the same as a check that never reported. When the
    required check of a combination failed only because a job of its `ci.yml` run was
    cancelled, by hand or because its runner was lost, the driver starts the failed jobs
    again, once. If the check fails again, the combination counts as failed. It also counts as
    failed when the jobs have not started again `queue.check_wait_minutes` after the driver
    first asked for it. Some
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

    **When a job runs out of time.** GitHub cancels a job at its time limit and marks it with
    its own note, "The job has exceeded the maximum execution time" (or "The job running on
    runner … has exceeded the maximum execution time …"). The driver reads those
    notes for the cancelled jobs of a red combination. When every failure is explained by the
    time limit, the combination has a *confirmed timeout*: the checks show no test failure and
    no job cancelled for another reason. A failed required check counts as explained only when it is
    shown to sum up the cut-off jobs, as `ci-ok` does: it ran in their run and started after
    every one of them had ended. A required ordinary job that failed while they ran, or a check
    whose start or end the forge does not give, keeps the recovery above. The checks cannot
    tell an ordinary required job that only started after the cut-off jobs ended (it waited
    for a runner, say) from such a gate, so one that then failed is excused too. That is why
    every hold names the failed checks it excused beside the timed-out jobs ("also failed:
    ci-ok") and says to read their logs as well. The
    driver then re-runs the failed jobs on the same commit,
    at most twice for one head of the pull request, so its CI runs three times. One re-run
    counts once, however many runs it starts again. It records each re-run in the queue's
    record before it asks the forge, and then that the forge answered, so a driver that
    restarts neither counts one twice nor skips asking for it: at worst it asks again, and the
    forge answers that the re-run is already going. While a re-run the record holds is going,
    the combination waits on it: one failed read of its checks does not make it red. The
    count holds across a restart, a
    rebuild and a move of the base branch. Only the front-most combination that timed out is
    re-run: the ones behind it hold the same pull requests and wait. When the re-runs are
    spent, or a re-run does not start within `queue.check_wait_minutes` of the driver's first
    request for it, and every combination ahead is green, those land and the pull request is
    set aside on an **infrastructure hold**. It keeps its approval, no session is asked for a
    fix, no release is called at fault, and the other pull requests go on without it. The
    queue line, the Operations page, `fr triage queue list` and the pull request's queue comment
    show `infrastructure hold:` with the run, the jobs that timed out, how many runs of CI
    timed out for that head (across rebuilds and moves of the base branch, since the last
    `fr triage queue retry`; a re-run that never started is not one), why it is held and what
    to do next, and **Needs you now** shows it once.
    After spent re-runs, a change that makes tests hang looks the same, so read the logs of
    the named jobs first. After a re-run that did not start, the hold says what the forge
    last answered (a missing permission to re-run, say): read the logs of what also failed, if
    it names any, and fix what stops the re-run. Then
    `fr triage queue retry <owner/repo> --yes` lifts the hold and gives the pull request fresh
    re-runs, and a new push to its branch lifts its own hold. Either way it joins a new
    combination, which needs its own green CI. A timeout is never a pass, but the merge-ref
    proof of the same tree, where the repo trusts it, still lands a combination that timed out,
    as it lands one whose CI is pending. A release-only train that times out gets the same two
    re-runs; then the train ends with the release on hold and no release fault, and no
    release-only train forms again on the same base branch until `fr triage queue retry` or a
    move of the base branch. Ending this way neither adds to nor clears the count of release
    faults in a row; a pull request held in a train leaves that count to the train's own end.
    While the notes of a cancelled job cannot be read, the combination waits, no proof lands
    it, the driver says why once for that commit and cause, and after
    `queue.check_wait_minutes` **Needs you now** says why. Under `--yes` the queue's record
    holds when that began, so a driver that runs one process per pass asks too; a read that
    works again ends it, and a later failure counts from its own start. A real test failure,
    beside a timeout or not, keeps the recovery above, except in a required job that started
    only after the cut-off jobs ended, which a hold names as said above. A job cancelled by
    hand keeps the recovery above too.

    **How you see the queue.** Each pass prints one line for each repo it reads that has a batch or a pull request you
    added: the base, then each
    pull request the queue knows with exactly one state, then what has landed. The states
    are a closed set:

    - `unapproved`: no approval at its head yet;
    - `ready`: admitted, and waiting for a place in a combination;
    - `red at <sha>: <checks>`: its own head, or its combination, failed the named checks;
    - `conflicts: <paths>`: it does not merge cleanly, in the named paths (`paths unknown`
      until the driver has tried the merge);
    - `gated: <gate>`: a pre-merge gate, such as `ops-pre`, is still open;
    - `waiting: <why>`: the rule does not admit it yet, for a reason the other states do not
      name, such as CI still running, another base branch or a held queue. In any repo, a diff
      or a change fragment that could not be read is one too. So is a failed read of who added
      the label, in a repo with an `approvers:` list. The next pass reads it again. A gated pull request that waits for an earlier wave shows
      `waiting: gates of wave <N> (#<n>, …)` with the merged pull requests it waits on;
    - `in train <base> slot <n>`: it is in a combination under test;
    - `landed <sha>`, and `legacy` for an entry of a kind the queue no longer has;
    - `infrastructure hold: <runs> timed out (<jobs>) in <n> attempts…; next: …`: its CI ran
      out of time on every attempt, or a re-run of it did not start, with what the forge
      answered (see **When a job runs out of time**). A release on such a hold shows on the
      line too, after the base.

    A pull request that closes without landing leaves the line. The Operations page shows the
    same lines, and `fr triage queue list` prints them at a terminal. It changes nothing. It
    reads the state that `fr triage collect` wrote and, where they can change a line, the live
    answers that [the board reads too](fr-triage.md); what it could not read is a `note:` line
    on stderr. It does not read the last final release, so there a gated
    pull request can still show `waiting` when the page shows it ready. A pull
    request you added that the driver has not yet built is on the list too. Each queued pull
    request also carries one comment that starts with `<!-- fr-queue -->`. The driver edits it
    as the pull request moves: queued at a place, testing in a combination, ejected (with
    why, and what to do), set aside on an infrastructure hold (with why, and what to do), or
    landed. Only a pull request the queue knows has one: one in the queue, or one it set aside
    on such a hold. The place counts entries that are in testing. The driver trusts only a comment
    that a trusted author wrote. No comment is written where `forge.comments` is `off`. Problems go to **Needs you now**, each with a command to paste. A report lists
    the pull requests that the queue landed or ejected. It shows the CI cycles, the wall time
    and the approvals of each, and it goes on the Operations page. A record that an older driver
    wrote can also name deferred pull requests and the release its drain asked for; the
    report still shows those.

    **When the queue halts.** A push the remote refuses, or a merge the forge refuses, halts
    the queue. It then builds and lands nothing, and **Needs you now** says why. Fix the
    cause and run `fr triage queue retry <owner/repo> --yes`. Without `--yes` the
    command only prints what it would do: the halt and every infrastructure hold it lifts
    (one whose pull request the collected facts give as open at the held head, or at a head
    they could not read, or do not give at all; a closed or merged one's stands no more; a
    release's on the base branch the queue stands on), and that every timeout count of that
    queue starts again.
    Without `<owner/repo>` it acts on every queue of the scope that has either. It refuses
    when there is neither. The next pass builds again. A refusal that
    persists halts the queue anew. One refusal is not a halt: a push refused only because a
    check the base branch requires has not yet reported on that commit, when no other rule
    refused it. The driver tries the push again on the next passes (see
    **What wakes the driver**). If the check still has not
    reported after `check_wait_minutes`, counted from the first refusal the record holds,
    the queue halts and **Needs you now** says why. A push that a rule or a permission
    refuses stays halted when the base branch moves. Only `fr triage queue retry`, or a
    change of `queue.land`, lifts it.

    **What wakes the driver.** Unless the quota is low, every 15 minutes a pass of a looping
    driver, or of the cloud driver, reads every repo. Between those, a pass first asks the forge what changed, which costs almost nothing. It
    reads the repos that changed, and also a repo in these cases:

    - Its queue changed. So `fr triage queue add`, `remove`, `retry` and `release` act on the
      next pass, also when you start the driver again. If that pass cannot read the repo, a
      later one does, and a driver that still owes a retried release does not end as done.
    - An open train has a result. While a train is testing, the driver asks for the checks of
      each combination and of its pull requests. The first pass after the result lands the
      train, builds a red slot once more, or hands a pull request back.
    - Work on its queue did not go through, for example because a push failed or an
      approval could not be read. After ten tries
      in a row with no change to the queue, the driver tries it every 15 minutes, unless the
      quota is low.
    - A release there is not finished, a close-out has just become due, or one that an older
      driver started is not archived. A close-out that was refused waits for the next pass that
      reads the repo.
    - A batch there is held: a prerequisite's landing or its start is not proven, or a
      prerequisite's typed obligations could not be read. For 10 passes each hold reads its repo
      again (see [The landings a dependent starts from](#the-landings-a-dependent-starts-from)).

    A change to the batches themselves, for example with `fr triage batch edit`, also wakes the
    driver: the next pass plans again and may dispatch, without reading a repo for it. So does
    the first pass after a low quota held the dispatches. A worker slot that freed while a
    limit held a batch also wakes the driver when both limits then have room, and that pass
    reads the held batches' repos (see [Why are there two limits?](#why-are-there-two-limits)).
    After a
    pass that failed once it had read the forge, the next one reads every repo again, or,
    while the quota is low, those with
    open work. A pass that finds none of this is quiet: it reads no repo, plans nothing and acts
    on no batch. With `--yes` it still shows workers that have no tab (see below).
    On your machine, a looping driver also prints what the sessions do on a quiet pass. It also
    writes the Operations, Overview, Roadmap and Issues pages once when a wait for your answer or
    its notice changed,
    or when the driver has just started with batches in flight, unless the quota is low. It
    tries again on the next pass when a page could not be written or published. The cloud driver
    has no session watch: its quiet pass says nothing about sessions and writes no page.

    While the forge quota is below `--quota-floor`, the driver waits four times as long between
    passes and dispatches nothing. It then reads a repo that changed only when work is open
    there: a live batch, an open train, or an open close-out or archive pull request. It still
    reads the repos in the cases above. The read every 15 minutes covers only the repos with
    such work.

    **Gated pull requests wait for their wave.** A pull request with a post-merge gate
    (`gate:tester`, `gate:ops-post`, or an instance of one at an environment) joins the
    queue only when every pull request merged since the last final release that still waits
    on such a gate is of its own wave. A gate on a pull request merged before that release
    holds no final, so it parks no wave. When fr cannot read the last final release, no gated
    pull request joins, and the line says why. A pass label counts only when an account with
    write permission that is not a bot added it and a `fr:gate-pass` comment for the same gate
    by such an account is on the pull request, as for a release
    ([what a pass label needs](fr-exit-gates.md#what-a-pass-label-needs)). Otherwise the gate
    still holds, also when its `gate:<g>` label is gone. So `collect` also lists the merged pull
    requests that carry a pass label, the last updated first. A pull request merged after the
    last final release was updated after it too. When that list returns its limit before it
    reaches the last final release, or fr cannot check a pass, no gated pull request joins, and
    the line says why. A batch whose pass label does not count is not closed out, and a batch
    that waits for it keeps waiting. The board reads the same release and pass labels for the repo of the
    clone it runs in. For another repo, it shows the gated pull requests as waiting and says
    that it did not read them. A merged pull request also waits when it merged before `gate:ops-pre` passed, or
    when it carries a gate label fr cannot read, as `fr release status` counts it. When none waits, the lowest wave with a gated pull request ready goes first. A pull
    request with no post-merge gate joins from any wave, and one you added belongs to the
    wave whose gates are open. Until it joins, a gated pull request is on the waiting list.
    The queue builds nothing for it and runs no CI for it. It holds no outstanding slot, but
    its worker still holds a worker slot while it is active. A
    conflict with the base branch is shown on its line, but it is not handed back while the
    pull request waits. When fr cannot read which merged pull requests still wait on a gate,
    or a pull request's own labels, no gated pull request joins, and the line says why. This
    keeps the gate walks of one wave apart from the next, so that a final release can be cut
    between waves. An instance at an environment that the repo lists with `holds_final:
    false` (`environments:` in `.fr/settings.yaml`) holds only its feature's close-out, so it
    is not counted here. The driver reads that list from each repo's clone. Overview and the
    Operations page use the same reader, but only for the repo of the clone their command runs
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
    In a repo with an `approvers:` list, `--preapproved` only records your request. The driver
    acts on it while the pull request carries a `preapproved-fr` label that a login on the list
    added last. Until then it approves nothing and says why. When that label goes, the approval
    ends on the next pass, unless a login on the list added `approved-fr`; then remove that label
    too. An `approved-fr` label that does not count does not stop the driver: it
    makes its own checks and records its approval, and leaves the label as it is. The login the
    driver runs as must [not be on the list](../merge-protection.md#set-up-two-logins). If it has
    to be, the labels it adds [count by themselves](../merge-protection.md#set-up-two-logins).
    With `--preapproved`, the driver adds `approved-fr` itself at each head whose checks are
    green and that does not conflict, while you are an allowed author, the login fr acts as
    holds write permission, and the pull request is still based on the default branch. It first comments the
    head and the change it approved, then records the approval at that head, and only then
    adds the label. So a push before the driver looks again does not slip in unchecked: it
    changes the diff and cancels the approval. Any later green push to the branch lands,
    and under quiet so does a later change of its change fragment, so remove the pull request to stop it. Where the repo has the list you can take
    `preapproved-fr` off instead, and `approved-fr` too if a login on the list added it. While the repository's settings turn off forge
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
    driver hands the pull request back as before and says so once. The merge queue follows the same rule for its own builds, except for a combination whose jobs ran out of time (see **When a job runs out of time**).
    The driver decides no approval itself, and it never waits for CI inside a pass.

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

    Once the driver records a close-out as archived, that landing is closed out for good. No
    later pass, and no driver started later, adopts it or closes it out again. This holds
    even when the close-out pull request that the record names was closed without merging.

    A close-out can also be refused, for example when the forge cannot be read. A refused
    close-out writes nothing, so the driver shows the refusal under Needs you now and tries
    again on each pass that reads the repo, at least every 15 minutes unless the quota is low. If the driver cannot read where a repo keeps fr's files, it starts
    no close-out of any kind there, and it shows the read failure under Needs you now. If
    it cannot tell whether a held close-out's files changed, it says so and does not try
    again until it can.

    A batch that the queue landed is ready for its close-out at once. A batch that merged
    outside the queue waits for its release commit, or for ten minutes. A paced pass that would
    otherwise read nothing still reads a repo whose ten minutes ran out since the last pass.

    After a `post_merge` that rebuilds the tools, the driver
    leaves alone any session it started in the same pass or in the last ten minutes, so a
    session that is still loading is not restarted
    ([herdr control sessions](../herdr-control-sessions.md)). Under herdr-core it restarts no
    session at all, because hc cannot show a draft that a restart would discard, and it says
    once how many it left alone.

    Once the driver holds its lease, at the end of every `--yes` pass, also a quiet pass, an
    essential-only pass and one that a forge error or a refusal cut short, the driver asks each
    runner that can show its sessions to show the live workers of its batches. With no batch
    ids, these are the workers of every dispatched batch of the scope, also one with no wave.
    A pass that cannot fetch the state or take the lease shows nothing, because a driver
    without the lease must not act. Under herdr-core a worker with no Herdr tab and no
    `herdr.space` label gets one, and the driver says once why it cannot confirm one
    ([workers in Herdr tabs](../herdr-control-sessions.md#workers-in-herdr-tabs)). This reads
    no forge and never changes the pass. A pass stopped by Ctrl-C or a signal shows nothing.

    A batch held by an unpassed `gate:tester` or `gate:ops-post` (or an environment instance of
    either, such as `gate:tester@prod`) waits, and so does one with a mistyped gate label such as
`gate:ops-post@Prod`, which the driver reports until you fix the label. Its close-out
    follows once its gate passes; see
    [exit gates](fr-exit-gates.md). The close-out opens no pull request, so the driver merges
    no archive pull request. The driver no longer exports a finished
    wave's state into the repo and opens no pull request for it: the state of a scope is its
    `fr-triage/<scope-id>` branch, and nothing else. A repo's `.fr/triage.yaml` that still
    carries an `export:` key is refused, naming that branch. A pull request that an older
    driver opened for an export is an ordinary pull request now, and the driver leaves it
    alone: close it. The `fr triage state export` and `import` commands still copy the state
    by hand.

4. **Dispatches what may start.** It starts the next batch by wave, then merge order, then
   id, while both limits have room (see [Why are there two limits?](#why-are-there-two-limits)).
   A batch with an `after` that is not met or a landing that is not proven, one a claim or
   intake holds, and one that waits for a live walk takes no slot. Each is reported with its
   reason first: a prerequisite that can never be met as blocked, a landing or a start that is
   not proven as held. A batch that only waits for a prerequisite is not reported: the pass line
   counts it as pending and the pages say why. That is one whose prerequisite is not finished
   yet, owes its post-merge operations (a `gate:ops-post` label or typed obligations), or has
   pull request labels that could not be read. One whose prerequisite's typed obligations could
   not be read is counted as pending too, and the driver says why once. A pull request on the
   waiting list (its wave's gates are not open) holds no outstanding slot, so later waves'
   finished work never starves a batch of the open wave. The planning step and the step that
   starts sessions count the same way: the plan names who holds each slot, and the second
   step counts from the plan, adding what this pass started and handed back. A hand-back or
   a re-home made earlier in the pass takes its worker slot at once, so a start the plan
   ordered can then read `held` with the worker limit's words. If only the outstanding count
   disagrees with the plan, it prints a warning with both counts, never a plain hold. A runner
   that refuses or fails to start a batch is reported with its own words: that batch holds no
   slot, the next batch may start in the same pass, and the refused one is tried again later.
   Once two starts in a row on one runner did not happen, that runner is not asked again in
   that pass. A batch whose start failed goes behind every batch that has not failed, so two
   batches that can never start do not keep the others from starting. One refusal still ends
   the driver with exit 2: the runner already holds the batch's session live, and no dispatch
   is recorded for it.
   A landing the queue made frees its slots on the next pass, not in the pass that made it.
5. **Tidies.** The driver closes a finished batch's sessions: its own, its close-out's, and
   each session it started to resolve a conflict. One that is still working or blocked stays
   open until a later pass. It also closes a close-out session that
   an older driver started, once every batch it closed out is finished. When it sees a wave go from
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
  the driver stops, as if it had met a refusal. A pass that meets the forge's rate limit is
  neither kind and does not count toward the ten: the driver waits until the limit resets or,
  when the forge gives no reset time, for `--interval`, doubling up to 15 minutes.
- A **refusal** is one that only you can fix: another writer moved the state ref, another
  driver holds the scope, the forge cannot do what the driver asked, or a setting fr reads
  strictly is wrong. The driver stops with exit 2 and keeps its lease. It writes the
  cause, the message, the time, the fr version and the command to resume to the scope's
  `driver.yaml`. It also renders the Operations page once, so the stop shows there.
  Under **Needs you now** a **Driver stopped** row names the cause and the command to run,
  until the driver passes again.

`--once`, a run without `--yes` and the cloud entry `fr triage drive pass` keep their exit
codes for every failure.

An unreadable or malformed `models.yaml` in the target repo or your user configuration stops a batch
launch with exit 2. The driver names the file and problem, including the YAML line and
column when available. Fix the file before resuming. A wave claim can already exist,
but the failed launch starts no runner and adds no dispatch marker.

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
driver and SIGKILL after 80 seconds if the driver is still alive, then exits 0. The driver may need
that long: it waits up to 65 seconds for a session read in progress to end. The driver also checks
that its supervisor is still its parent, between passes and during its waits, and stops
cleanly if it is not.

`fr triage drive status` tells you what holds the scope, and changes nothing. It shows the
driver's pid, whether it is alive on this host, which process supervises it, how many
restarts there were, when the last pass ran and the last refusal. It shows both limits from
this host's `drive-limits.json`: each limit and its count, who is in each, and the batches a
limit held. Then it lists what each
batch in flight does, from this host's record and with its age (see
[What does each batch in flight do?](#what-does-each-batch-in-flight-do)). It exits 0 when a
live driver holds the scope and 3 when none does. A lease that another host holds is reported
as held elsewhere and is not probed. The record is on the host that drives. So with another
host's lease the command lists no batch and no limits: it names that host, says the limits
are read there, and you run the command there.

Everything a looping driver and its supervisor print also goes to `drive.log` in the scope's
state directory, one line each with a UTC time and a kind: `pass`, `action`, `transient`,
`refusal`, `restart`, `stop` or `wait`. The file stays on this host. At 5 MB it moves to
`drive.log.1`, and the next file replaces the previous one, so two files at most remain.
`fr triage drive log` prints the last 50 lines, `-n N` changes the count, and `-f` keeps
printing new lines until you press Ctrl-C. The Operations page shows the newest 400 lines in
a closed **Activity** section, newest first. Lines of one routine kind (collect, quiet pass,
claim refresh, adopt, a queue line that repeats the one before) become one line with their
number and the time of the first and last; every other line is shown whole. Some errors quote
the last lines of a session's terminal. The page ends such a line there, so what the driver
wrote after them (the cause, when the next pass runs) is left out too, and says that they are
in `drive.log` on this host. With no log, the section says no driver has run.

## What does each batch in flight do?

A batch's stage says where it is, not what its session does now. So a looping `--yes` driver
runs a **session watch** beside its passes. Every 15 seconds it reads the session of each batch
in flight, and of a landed batch whose close-out session still works. It keeps what it sees in
`activity.json` in the scope's state directory. Only your user can read that file, and it stays
on this host. `--once --yes` looks once, at the end of the pass. A run without `--yes` looks
once too and saves nothing.

fr infers nothing. Each fact has its evidence and its age:

| Fact | When |
|---|---|
| waits for your answer | the runner reports a block with the kind `question` or `permission` |
| blocked, reason unknown | a block of another kind, or with no kind |
| working | the session works, or is idle while background work runs; with the run's step (`implementing`, `reviewing`) when it is known, and `step read 10h 0m ago` when later passes could not read it |
| CI running | the pull request's checks are pending at its head |
| in the merge queue | the queue holds it (`ready`, `in train`, `waiting`) |
| waits for your approval | delivered, green and not approved |
| completed | the run delivered, and nothing above holds |
| stalled | the session is idle and owes work |
| idle | the session is idle, and owes nothing yet |
| session gone | the runner has no session for it, and the run has not delivered |
| unknown | no good read of the session for 5 minutes, or the runner cannot say |

An age with `≥` counts from fr's first look. A wait keeps its age over restarts and failed
reads. A read that fails ends nothing. The fact stays, and says when it was last seen. After 5
minutes with no good read it becomes unknown. An open wait does not: it stays a wait, with the
time it was last seen. A wait ends only when the session does something else, asks again, is
replaced or is gone, or the batch leaves flight.

The summary keeps its counts and adds a breakdown of the batches in flight, by the first fact
of each: `in flight 4 (1 working, 3 wait for your answer, longest 17h 2m)`. A quiet pass
prints the same breakdown. When fr could read no session for more than 5 minutes, it adds
`; no session read for 12m`: what the breakdown says may be over. A wait that opens or ends is
one line of its own.

When the session watch cannot do something, it prints one warning with the cause, for example
`hc is not on PATH` or `no answer in time`. It prints the same cause again only after that
thing worked once. A failed `alert` command is a warning each time. It names each batch and
level: `the alert command failed for a (escalation), b (reminder): curl exited 22`.

When a wait opens, the watch tells the orchestrator at once, again after 5 minutes, and an
escalation after 15 minutes. It never types into a worker's terminal and never answers a
form. [Waits and notices](../herdr-control-sessions.md#waits-and-notices) says how fr finds the
orchestrator, when it types, how to label it and how to set the `alert` command. The worker
limit reads the same sessions: a worker that waits for your answer still holds its slot. One
that is idle or done holds none, unless it has work in the background, was started or handed
work less than 5 minutes ago, or is being moved to a new session.

On herdr-core the question's text never leaves the session. It is not in the record, the log, a
notice, the pages or the forge. A Claude cloud session is different: when it is blocked, its
**Session blocked** row on Overview shows the text that the cloud gives. Think of that before
you publish the pages of a scope with cloud sessions.

## Why are there two limits?

A batch in flight costs two things. Its pull request is work you may have to review. Its
worker is an agent session that uses the host. These do not grow together: a delivered batch
waiting for CI, the queue or your approval has a pull request but an idle worker. So the
driver has two limits, and a batch starts only when both have room.

- **The outstanding limit**, `--max-inflight` (default 4, 3 for the cloud driver's
  `drive pass`), counts the batches of this drive that are dispatched and not landed. It counts
  the batches you named, else the default selection. A batch outside them never counts. A
  gated pull request on the waiting list does not count, and neither does a batch of a repo
  the driver refuses. A batch of a repo this pass could not read still counts.
- **The worker limit**, `--max-workers` (default: the same number as `--max-inflight`),
  counts every active worker of the scope, in this drive or not, once per batch. A worker is
  active when its runner says it works, or is idle with work in the background; when it waits
  for your answer or is blocked; when it was started or handed work less than 5 minutes ago
  (a runner may not list a new session yet); while it is being moved to a new session on a
  newer fr, and a hand-back waits until that is done; and when fr cannot read its state. A state fr
  cannot read is never a free slot. Any other worker that is idle or done with nothing in the
  background, or gone, holds no slot. A batch that landed or was cancelled is looked at for
  24 hours from its landing or its last event. Every event counts except two: the record that
  the batch was archived and the record that its claims were released. Neither is about a
  worker. A close-out that a runner started has an event of its own, which counts.
  After the 24 hours a batch counts only while its worker still works, waits for your answer
  or is blocked. If fr cannot read that worker then, it holds no slot, and fr reads it again
  on the next pass.

When a limit holds a batch, the line names the limit with its option and number, each batch
in it with why it counts, and what frees a slot:

```text
held new: the worker limit (--max-workers 2) is full: a (working), b (waits for your answer); a slot frees when one of them goes idle, finishes or is gone
```

Each pass that is not quiet ends with both counts, as in `outstanding 3 of 4, workers 2 of
2`. Such a pass with `--yes` leaves what it counted in `drive-limits.json` in the state
directory, on this host only. The Operations page and Next up on Overview show both limits
from that record, with when it was read. So does `fr triage drive status`, unless another
host holds the lease. Without a record, or with one that cannot be read, they say so and use
the defaults. When a worker goes idle and both limits then have room, the next pass starts a
held batch, even when nothing changed on the forge, unless the quota is below its floor.

Each note under the title of the Operations page and Overview is a warning or information:

- **A warning** starts with the word *Warning* and has an amber bar. It says what fr could not
  read or do, or what it found out of order. It may need you to act.
- **Information** is grey and says that no action is needed.

The limits are information, also when a limit is full or no driver has run on this host. A
record of the limits that is there and cannot be read is a warning.

When the page or the driver's last pass could not read the session of a batch that the driver
still looks at, there is one warning. It names each batch with its wave and says who could not
read it. When a card shows unknown, the warning says so. It also says whether the batch holds a
worker slot:

- A batch in flight or inside its 24 hours keeps its slot. When the driver's last pass did not
  count the batch, for example because it read the session as idle, the warning says that the
  batch held none.
- A batch past its 24 hours keeps its slot when the driver's last pass read it as working or
  blocked, and only the page could not read it.
- A batch past its 24 hours that the driver could not read either holds no slot, and the next
  pass reads it again.

The warning says what to do: check that the runner can be reached from this host. Leave the
batch as it is, because its session may still work.

Two more causes keep a slot while the batch is in flight, each with a warning of its own: the
batch's repo is not in the collected facts, or the list of moved sessions (the re-homes
ledger) cannot be read.

The other batches on a runner that cannot be read have been out of flight for over 24 hours.
They are one line of information, also when the warning names the same runner. An archived batch
past its 24 hours is always there, even if it was last seen working. The line that says a page
shows the driver's record of a session it could not read is information too.

The error behind an unread session is given once on the page, in details that you open. The
details stay open when the page reloads. A runner's own words are quoted as its own. Any
advice in them is for new work and does not move a running session. `fr triage drive status`
also gives a cause that many batches share once, with those batches.

fr never stops a worker, closes a session or drops a pull request to free a slot. The
host's own capacity ledger ([Host capacity](../host-capacity.md)) is a separate count, which
the driver does not use yet.

## When does it merge, and what does it refuse?

The driver refuses to merge any of these:

- an unapproved draft;
- a pull request whose checks are pending, failing or absent. A repo with no CI has
  no checks to wait for, so there this refusal does not apply. A repo has no CI when its
  `.fr/profiles.yaml` records the `ci` service as `none`. Under quiet the driver reads that file
  on `fr-config`, and only while that branch is protected. With no `ci` service recorded, the
  default branch must hold no CI configuration. When the driver cannot read the file, it does
  not take the repo for one with no CI, and a queue set to `ci: none` is held with the reason;
- a pull request without your label;
- a pull request from a fork or a foreign author;
- a batch another scope holds;
- a batch whose delivery relies on the merge queue, in a pass that did not prove the queue
  enforced.

A batch's run can deliver on green CI from an older `main` when the forge enforces the queue's
own proof (queue-verified delivery, described in the workflow shapes reference). The queue
still builds and tests the combination that lands, so the batch needs no new CI run when
`main` moves. The driver admits such a batch only after it reads, once in the pass for each
repo with one, that the repo still meets every condition: the `queue:` block, the rulesets
with their strict gate checks and force-push block, and empty bypass lists. Until then the
card reads "Approved, held: its evidence relies on the merge queue, and <reason>", and
`fr triage batch merge` says the same. When a condition no longer holds, the batch leaves its
train. Restore what the reason names, or have the session deliver again on the current
base: it reopens the run's `deliver` step, fetches the base, and gives a full-suite log. CI
counts then only from a newer pull-request run that also reports the new base. In a repo that
declares `tests: ci`, wait for that run first, and give a log only when the forge keeps
reporting the old base. Reopening a debug
run also reopens its declaration and its review, so the fix is reviewed again first. The
workflow shapes reference has the commands. When the read failed for now, the driver reads
it again on the next pass, and an open
train that holds such a batch waits as it is, landing nothing. The driver says the cause once,
and once it has lasted `queue.stall_hours` it asks for you on every pass. The hold does not
change whether the batch counts as delivered, whether a red pull request goes back to its
session, or whether the board asks for your label. A board drawn without live reads, and a
facts file collected by an older fr, hold the batch too.

It refuses to guess. When a push alters a batch's diff, fr removes the label, and you label
it again: you approved those changes, not a branch.

The driver hands a real merge conflict back to the batch's session when that session is
idle or done. It does not wait for the queue to take a pull request. On each pass that reads the repo it tries every open batch
pull request that the forge shows as conflicting, draft or ready, approved or not. A pull
request that the queue holds in a slot is left to the queue, which builds its combination again or ejects it.
A gated one on the waiting list is not tried either: its line in the queue shows the conflict
while it waits. The try is a trial merge with the default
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
whose session is gone goes there at once. Only a conflict that the queue itself ejects can go
to a fresh session on the batch's branch, when the batch was dispatched or names a runner.

When the queue ejects a batch's pull request for a conflict or a red combination, it writes
down that the session is owed a hand-back before it writes the eject. If the message then
fails, for example because herdr is down, a later pass sends it again, within 15 minutes unless the quota is low. It stops once a
hand-back of the same kind is recorded at that head, whatever it delivered (to the session, to a
fresh session, held for you, or to no one), or when the head changes. A hand-back
still owed after 30 minutes shows under **Needs you now** as "Hand-back owed", with the pull
request and its head, and, when the session's status was read, what the session is doing (for
example, "its session is working"). While a retry sends nothing, the driver says each reason
once: the same reason is not repeated on every pass, but a new one (the session is now blocked)
is said.

Each brief that hands a pull request back asks for the checks that the pull request's repo
declares. This holds for a conflict (an eject, a brief sent again, a conflict found early, or a
fresh session), for the brief that rebuilds a branch, and for red CI. The driver reads the
policy the way a phase brief does. A repo can declare `tests: ci` in `.fr/ci.yaml`. The
declaration counts when the forge protects the configuration branch or, under quiet only, when a
[current owner grant](../merge-protection.md#trust-one-quiet-configuration-commit) covers its
commit. In such a repo the worker runs the tests that cover what it changed or resolved. Then,
last, it runs the repo's `fast_tier` command, printed whole, with `{base}` filled in. If the
repo names no fast tier, the worker runs nothing broader. The brief says that these checks are
advisory and that CI on the pushed head is the full-suite evidence. The worker runs the full
suite locally only when the forge keeps reporting the old base after a push. Any other repo
gets the brief it got before: a conflict brief asks for the test suite, and a red CI brief asks
for no tests.

Sometimes the driver cannot read that policy, or the fast tier names `{base}` and git cannot
name the default branch. Then the driver holds the hand-back: it sends nothing and records
nothing. It says why once for that head and cause, with the clone it read and, for a default
branch, the fix. It tries again on a later pass. A held hand-back uses up none of the two, the
pass does not count it as work done, and other repos' hand-backs go on. When the hand-back of an
eject is held, the eject's line says so. If it is still owed after 30 minutes, its "Hand-back
owed" row gives the unread policy in place of the session's status.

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
commit, also with `--once`, which starts a new process for each pass. The cloud driver makes
no such try: it uses a result a host driver recorded, and otherwise meets the conflict at build.
On a later pass, if the head and that commit are still the same and the try left a conflict,
the queue ejects the pull request and hands it back as it would for a conflict met at build.
The line says `found by a trial merge onto <commit> ahead of the build`. If either moved, the
driver tries again. When two pull requests conflict on the same file, only the first in queue
order is handed back on a pass; the second keeps its place and is judged again on the next
pass, so their sessions are not told about the same file at once. A clean try changes
nothing. A try that git could not run is said once, with git's reason, the pull request waits as if it were
clean, and the driver tries again on a later pass that reads the repo, within 15 minutes unless the quota is low. Only batches are tried, and only when the queue lands by push with `merge` or
`squash`.

A repo can set `merge_method` in `.fr/triage.yaml`. The driver uses it before the forge's
default method, because the default is only the default of the person who asks. Without
either, the driver uses the one method the repo allows. Under quiet and stealth the file
is on the configuration branch. The driver ignores keys that run commands or decide merges
(`post_merge`, the version commands, `mirrors`, `generated`, `pr_authors`, `queue`, `exit`)
unless the forge enforces a pull-request rule there or, under quiet only, a
[current owner grant](../merge-protection.md#trust-one-quiet-configuration-commit)
covers the exact commit collected this pass. It obeys `approvers:` without such a rule, because
ignoring that list would let every login with write access approve. Neither authority brings back the retired
`export` key. Where a repo allows several and fr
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
pushes its own lease and state ref, and, when it closes a landed feature out, fr's own
bookkeeping branch. Its merge queue is held, and the queue line names the setting. Settings that fr cannot read hold
the repo too, because they might say `ask`. The other repos of the scope go on as usual.
`fr triage batch merge` runs the same queue and holds the repo the same way. Under `ask` you
land those pull requests yourself, at a terminal.
`fr settings check` reports the conflict when `.fr/triage.yaml` sets `queue`, `post_merge`,
`version` or `post_merge_restart` under `git.push: ask` or `git.pr: ask`, and
names the setting that asks.

## Why can you stop it and start it again?

The driver decides on what is written down: the dispatch, merge and close-out events in the
scope's `judgements.yaml`, and what the forge shows. Beside those it keeps small files of its
own, which say what it read and drew last, what failed, and which runs it asked to move to a
new release. Kill it between any two actions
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
says that the remote lease was left to expire, and why. If the connection fails during the
push, the stop says that the remote lease may be there until it expires. A refusal keeps its
lease, as above.
On every stop, a refusal too, the driver checks whether the state directory holds changes its
last push did not carry. If it does, or if it cannot tell, the stop says so and names
`fr triage state push`.

In loop mode it waits `--interval` seconds between passes (the flag's default applies when
you give none), and asks the forge what changed at the start of each. A lock file in the scope's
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
it refused. A forge write that fails, or a runner that refuses, raises or fails to start a
batch, exits 1. A runner that already holds a batch's session live, with no dispatch
recorded, exits 2. On the host, `--once --yes` refuses with exit 2 and the looping command when its
pass would dispatch a batch, because one pass
leaves the rest of the wave undone. `--single-pass` says the one pass is deliberate.

## Where do you act?

We built the driver around the few moments that are yours:

- **Approve.** Label a green batch pull request `approved-fr`. In a repo with an `approvers:`
  list, only the logins on it can.
- **Pass a gate.** A merged pull request holding `gate:tester` or `gate:ops-post` (or an
  environment instance of either) waits for you to walk it or pass it ([exit gates](fr-exit-gates.md)).
  The driver passes it alone only when its rows are walked and its recorded Test Plan steps
  and operations close it too. When the rows are walked and something else is still open, it
  reports `gate-held`, once, naming each open item and the walker command. It reads the rows
  as they stood when the pull request merged, at the commit the forge's push log names, and
  keeps that commit in `judgements.yaml` (with `--yes`) until no post-merge gate holds the pull
  request. A walk, a Test Plan outcome or an operation's evidence that this commit already
  holds counts for nothing, so evidence recorded before the merge does not pass the gate by
  itself: when that alone would have passed it, the driver reports `gate-held`, once, naming
  those rows, what else is open and the walker; walk it after the merge. The evidence of a
  `pre-merge` operation and the n/a of a step the merged spec declares as nothing to walk
  belong before the merge and count. When it cannot tell
  that commit, or cannot read what it holds, it passes none of the pull request's gates and
  reports `gate-held` with the reason. Under quiet the report also names
  `fr gate pass --pr <n> --gate <gate>`. Under stealth `fr gate pass` and the walkers' pass are
  refused in a stealth workspace: the walker records the walk, and a person with write access to
  the target changes the gate's label to its `-passed` one and writes
  [the comment it needs](fr-exit-gates.md#what-a-pass-label-needs). Where fr may write no label (a
  stealth workspace, or `forge.labels: off`), the driver's own pass is refused too, and it says
  so once. The driver also passes no gate that a run's [obligations marker](fr-exit-gates.md)
  says is owed: its walker passes it, or `fr gate pass --run <id>`.
  An ops-post gate that the plan's operations hold is never the driver's to pass: walk it with
  `fr ops gate --run <id>`. When those operations cannot be read, the driver reports each ops
  gate `gate-held`, with the reason and the same way out. Of the gates of a fix with no plan it
  says nothing while it can read the landing: [the tester gate](../tester-gate.md) says how to
  walk them.
- **Unblock.** A stopped driver, a blocked batch, a conflict past its hand-backs, a failed
  `post_merge` and failing CI on a batch each show under **Needs you now** on Overview. It gives one
  row per item, each linking the pull request or issue.

`fr triage operations` writes the Operations page, `operations.html`. Its Flow view shows each
wave that owes something, one row per batch with its stage, what happens now and the one party
it waits for; its Kanban view shows every batch by stage with four "Needs you" lanes
(developer, reviewer, tester, devops). [fr-triage](fr-triage.md#how-do-you-read-operations)
says how to read it. While a driver runs with
`--yes` it re-renders that page on every pass that collected. A pass that stands quiet because
nothing changed, and an essential-only one (the quota is low), leave the last page as it is.
There is one exception, on your machine only. After a wait for your answer opened, ended or got
a new notice line, the next quiet pass of a looping driver writes the Operations, Overview,
Roadmap and Issues pages once, unless the quota is low. The cloud driver's quiet pass writes no
page.
(`fr triage batches` and `fr triage board` are old names of the command and still work, and
`batches.html` forwards to the new page.) Where the scope publishes the board, the driver hands
the `publish` command a copy, still called `batches.html`, that holds nothing a session told
fr: no session status, age, tab or command, no Time per wave and no log.

Every card of a batch with an open pull request starts with one line, its verdict: for example
"Approved, merges next", "Not ready: CI running", "Approved, not delivered" or "Not ready:
queue held: <reason>". Under it, the card lists the facts that verdict came from: whether the
run delivered, the checks, the merge state, the approval, whose move it is (the session, the
driver or you) and the next action, with a link. The page and the driver read one function, so
the page never says "merge ready" for a pull request the driver would hold. The page works
from the facts it collected and from live answers it reads when it is drawn: whether an approval
label counts, whether CI failed only on cancelled jobs, whether the repo's git settings ask, and,
for gated pull requests, the last final release. Whether a pass label counts is what `fr triage
collect` stored. It shows when the facts were collected, because the checks, an approval's diff
and the base branch can have moved since. A close-out or archive pull request gets the
same lines, with its trust rule where a batch has "delivered": the rule admitted it, or this is
why it did not.

The driver keeps the other pages current too. After the Operations page, each pass that
collected re-renders Overview, Roadmap (reading the charts from the clones it uses), the Issues
page and History. It also
renders Origins when `origins-facts.json` exists, and Architecture when `subsystems.yaml`
exists. Each page states when it was rendered. Rendering Origins neither collects nor
classifies, so its render date is always recent; the page also dates its defect facts, its
classification and the scope's forge facts, and its Coverage section names the commands that
refresh it, with the driver's own scope options. A pass that only plans (no `--yes`), one that
stands quiet because nothing changed, and an essential-only one (the quota is low) render no
page, except the Operations, Overview, Roadmap and Issues pages that a quiet pass on your machine
writes after a wait or its notice changed (above). A page that cannot be written gives one
warning for each distinct
cause, and the pass goes on.

Architecture counts lines with git, so the driver measures only on the first pass of a
process that writes pages (a restart, or each wake of the cloud driver), on a pass in
which a wave finished, and on a pass after `subsystems.yaml` changed or after a measurement
that failed. Within a process, every
other pass reuses that measurement, and the page keeps the time it was taken (`code
measured`). When the scope's repo has no usable clone, Architecture renders with no
measurement and the driver says so once. It never shows a remembered one, and it never
measures the directory it runs in. Any pass that renders Architecture may add an entry to the
definition record, `definitions/`, which travels in the state ref: when two hosts record one
change, a fetch keeps the branch's copy, warns of each local entry it replaced, and the next
render records what is still missing as one change. A
push by an fr from before this record leaves it out of the branch, so upgrade every host of a
shared scope together.

The driver also stores a snapshot, the record that Overview's "Since last report" and the
History replay read. It stores one on the first page-writing pass of a scope that has no
page memory yet, when the board differs from the last stored snapshot. After that it stores
one each time a wave finishes, and at no other time.

The driver keeps a small memory in the scope's state directory, in `drive-pages.json`: the
waves that were unfinished at its last page-writing pass, and whether a snapshot is still
owed. It holds no line counts. It travels in the state ref, so the rules are the same for the
host driver and for the cloud driver, which starts a new process on every wake. A wave that
finishes while no driver runs, or on a pass that writes no page, is snapshotted by the next
pass that writes pages. If the Overview write fails on that pass, the snapshot stays owed
until a write succeeds. A file that is not exactly in that shape counts as no memory.
A snapshot taken by hand with `fr triage overview` still
happens whenever the board changed.

## Where does it run?

On your machine the driver starts each batch's session through the `herdr` runner, so it
runs from inside a herdr pane, or through the `herdr-core` runner from inside an hc terminal. It can also run as a long-lived Claude Code cloud session that
runs `fr triage drive pass` on each wake. That driver runs no `post_merge`, because every
session it starts installs the current release first. The [cloud guide](../cloud-setup.md)
lists the prerequisites for that mode.
