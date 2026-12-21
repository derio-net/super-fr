---
name: fr-review
description: Review an existing spec, plan, completed implementation phase or debug fix and stop. Use for standalone review, not for writing missing work, reopening completed work or delivering a PR.
---

# fr-review

Announce: “I’m using fr-review for the next outstanding review only.”

## Choose the boundary before dispatch

Use the existing isolation workspace; never start another one for a child. Identify
one applicable run and inspect `fr run status <id> --json` and `fr pickup --run <id> --json`.
The requested review must be next and still owed, with every input owned and readable.
Refuse ambiguity, a held unit, unsupported entry, missing input, skipped prerequisite
or completed review. Do not implement, reopen, or manufacture evidence.

| Request | Stop flags | Required work already present |
| --- | --- | --- |
| Spec | `--stop-after spec-review` | spec |
| Combined light | `--stop-after spec-plan-review` | spec and plan on fr-goal-light |
| Mechanical plan check | `--stop-after plan-review` | plan, spec and prior review proof |
| Debug fix | `--stop-after review` | existing debug run and fix |
| Phase N | `--stop-after implement --stop-phase N --stop-member review-phase` | implementation of N, spec and plan |

With a run, select those flags on `fr run advance <id>` before doing work;
include `--continue` only to leave an intentional pause the operator asked to leave.
With no run only a document can enter: `fr run adopt <spec-or-plan-dir> --workflow
<shape> <stop flags> --preview`. Use the plan directory for either plan review.
Proceed only if the preview puts the cursor exactly at this review. Repeat the
same command replacing `--preview` with its printed `--expect <digest>`, then advance.
On changed inputs start again from preview. Never adopt a debug or phase review.

## One driver, fresh review

Follow fr-goal’s solo dispatch discipline. Read the issued `unit` and keep its
ticket, step, item, ordered skills, named agent and tier together. CLI plan review
is the engine's check; report its result, never sign it off yourself. For spec or
combined review use fr-goal §2 (both documents for light); for phase review §6,
including independent visual evidence when owed; for a fix use fr-debugging §3.
Even a skill-only review needs a fresh independent reviewer. Never reuse an author,
prior dispatch or the driver. Give the reviewer the applicable artifacts, decisions
and exact return rule. No child gets a new workspace or operator powers.

Claim the returned child id with `fr run claim <id> --step <step> [--item phase/N]
--ticket <ticket> --revision <revision> --agent <child>` as soon as known. Receive the actual return.
Check the findings against the work. Preserve every id and scope, journal the review
and each disposition; unresolved work holds. Do not invent a return or take over
implementation. Use the issued record template, including `ticket`, and resolve
with `fr run resolve <id> --step <step> [--item phase/N] --record <file>`.
Report any unobservable checks as such. Never turn a pause into a delivery claim.
Leave the handoff with result, logical artifact references, open decisions and next
action or explicit completion. Report the pause and stop; do not chain more work.
