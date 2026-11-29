---
fr_schema: 2
---
# Epics as a first-class artifact, and the fr-wayfinding skill that writes them

Issue: derio-net/super-fr#1658 (sub-issue of epic #1652). Takes the epic part of #1657.

## Background

fr has features: one spec, one plan, one PR. It has no record of a design that spans several
features. Epic #1652 showed the gap. Its architecture (vocabulary, decisions D0 to D15, the order
of S1 to S4) was first written as "Part I" of the S1 spec, then moved into the issue body, where
it has no stamp, no validator and no review. Nothing in fr records that #1653 to #1656 belong to
one design.

What the code does today:

- `fr.artifacts.registry` registers every artifact kind with a stamp, a locator and a structure
  validator (`ArtifactKind`, `registry.py:93`). There is no `epic` kind. `fr.artifacts.paths`'s
  `_TABLE` (`paths.py:72`) is the one table of artifact directories; it has no epic row.
- Journal scopes are `spec | plan | debug` (`JournalScope`, `journal/model.py:53`), one directory
  each (`SCOPE_DIRS`, `model.py:101`). The `input` header token is valid only on a spec-scope
  `discovery` entry (`_ONE_KIND_TOKENS`, `model.py:330`).
- Logical references are `spec:<slug>[#anchor]` and `plan:<slug>` (`LOGICAL_KINDS`,
  `acceptance/logical.py:22`), resolved live then archived across feature roots.
- A spec's front matter carries one key, `fr_schema`; `_read_front_matter_key`
  (`registry.py:375`) reads only the key it is asked for. `SpecMeta` (`spec.py:49`) holds the
  title and the plans table. Nothing parses an epic link.
- No fr code reads or writes native sub-issues: `Issue` in `triage/model.py:408` has no parent or
  children, and `GithubTracker.link_parent` (`tracker/github.py:132`) raises
  `NotImplementedError`.
- `Closes` lines are written by `closing_ref()` (`real_ghclient.py:574`,
  `real_ghrestclient.py:1133`) through the batch brief (`triage/batch_dispatch.py:222`), the
  collected close-out (`triage/batch_closeout.py:288`) and the PR body's owed section
  (`record/pr_body.py:709`), and suggested by `run/deliver.py:455` and
  `commands/journal_cmd.py:724`. None looks at an issue's children. #1189 was closed by such a
  line while four of its children were open.
- A triage `Feature` (`triage/model.py:929`) is a ranked group whose `ids` only the agent writes
  in `judgements.yaml`. A batch's `wave` and `after` (`model.py:1580`) order dispatch. Nothing
  links a batch or a wave to a feature group.
- `fr-brainstorming` writes one spec. Run on an epic it produces a giant spec or the "Part I"
  workaround.

Prior art: Matt Pocock's `wayfinder` skill (`mattpocock/skills`, MIT). Its map is an index of
decisions, never a deliverable; each open question is one ticket; it plans before it builds. A
parked spec on this repo (2026-10-10) found that upstream's orchestrating skills cannot be invoked
by an agent.

Operator decisions (question round, 2026-11-29): the skill is `fr-wayfinding`; the file is the
record and the issue body is an index fr renders; native sub-issues, the close invariant, the
triage feature group and the conversion of #1652 are all in this feature; the skill is fr-native
and credits wayfinder; a decision is a journal entry first and the file follows; verification is
`candidate` with one live row.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A registered artifact kind `epic`, version 1, lives at `docs/superpowers/epics/<slug>.md` (archived: `docs/superpowers/implemented/epics/`). Both directories are rows of `fr.artifacts.paths`'s table, so the file is placement-bound like a spec and `fr settings paths` names `FR_EPICS_DIR` and `FR_ARCHIVED_EPICS_DIR`. Its stamp is `fr_schema` in the front matter. |
| R2 | An epic file has front matter (`fr_schema`, optional `issue: <owner/repo#n>`) and, in this order, a `# ` title and the sections `## Brief`, `## Vocabulary`, `## Decisions`, `## Sub-features`, `## Open questions`, `## Non-goals`. Decisions are a table `ID, Decision, Journal` with ids `D<n>`; sub-features a table `ID, Slug, Issue, Needs, Builds` with ids `S<n>`; open questions a table `ID, Question, Blocks` with ids `Q<n>`. A table may be empty. The file stores no status. |
| R3 | The kind's structure validator, run by `fr validate artifacts`, refuses: a missing or misordered section; a duplicate or malformed id; a `Needs` or `Blocks` entry naming no sub-feature of this epic; a `Needs` cycle; a sub-feature slug used twice; an `Issue` cell that is neither empty nor an issue ref in the epic's own repo; an `issue:` in another repo. |
| R4 | The kind ships at version 1 with no registered migration. `fr migrate artifacts` and the CLI-entry gate treat an epic file like any other kind from the first release. A later shape change follows `.claude/rules/artifact-versioning.md` unchanged. |
| R5 | `epic` is a fourth journal scope: `docs/superpowers/journals/epics/<slug>.md`, archived beside the other scopes. The `journal` kind moves to version 5 with a stamp-only migration, and this repo's journals are migrated in the same PR. The `input` token is also valid on an epic-scope `discovery` entry. |
| R6 | Every row of `## Decisions` names, in its `Journal` cell, the id of a `decision` entry in the epic's journal that the operator answered. `fr epic check` refuses a row whose entry is missing, is not a decision, or was not answered by the operator, and a decision entry no row names unless a later entry supersedes it. |
| R7 | A decision changes by appending a new operator-answered `decision` entry and re-pointing the row to it in the same commit; the id `D<n>` is kept. A removed decision keeps its row, with the text `withdrawn` and the entry that withdrew it. An id is never reused. |
| R8 | `epic` is a logical reference kind: `epic:<slug>`, `epic:<slug>#D<n>`, `epic:<slug>#S<n>`, resolved live then archived like `spec:`. Unlike a spec anchor, an epic anchor is checked: a reference to an id the epic does not hold does not resolve. |
| R9 | A spec born from an epic carries `epic: <slug>#S<n>` in its front matter. The spec kind's validator refuses a value that does not resolve, and a second live spec naming the same sub-feature. The key is optional and no spec version moves: no released fr reads a spec's front matter beyond `fr_schema`. A test pins that the previous release's reader accepts such a spec. |
| R10 | `fr epic check --ready S<n>` exits non-zero while a sub-feature that S<n> needs has an open issue, or an open question blocks S<n>. `fr-brainstorming` and `fr-goal` run it before the first question when the work is an epic's sub-feature, and stop on a refusal. |
| R11 | `fr epic status <slug>` derives each sub-feature's state and stores none: `charted` (no issue), `open`, `specified` (a live spec names it), `planned`, `in progress` (a run exists), `delivered` (issue closed). It reads the forge unless `--offline`, which prints `—` for what only the forge knows. |
| R12 | `fr epic publish <slug>` previews, and with `--yes`: creates the epic issue when the file names none; creates an issue for every sub-feature that has none; attaches each sub-feature issue as a native sub-issue of the epic issue; writes the new numbers into the file and commits it; renders the index into the epic issue's body. It is idempotent. It refuses on the default branch when it would have to write the file. Under `forge.issues: off` it refuses and the epic stays without issues. |
| R13 | The index sits between `<!-- fr-epic:<slug> -->` and `<!-- /fr-epic -->`: the brief's first paragraph, a link to the file on the default branch, the decisions (id and text), the sub-features (id, issue, needs), the open questions and the non-goals, plus one machine-readable data line holding the slug and each sub-feature's id, issue and needs. Text outside the markers is kept. `fr epic check` refuses a live body whose index differs from the render (`--offline` skips it). |
| R14 | The forge port gains three operations: add a sub-issue, list an issue's sub-issues, read an issue's parent. The GitHub clients implement them over REST and GraphQL, so they work under `forge.api: rest`. On a forge without them, `publish` creates plain issues, writes `Part of <epic issue>` in each, and `fr epic check` reports the links as unchecked without failing. |
| R15 | On a forge with sub-issues, `fr epic check` refuses a sub-feature whose issue is not a sub-issue of the epic issue. A sub-issue of the epic issue that no sub-feature names is listed, not refused: an ask found while charting may be attached before it is charted. |
| R16 | An issue with open sub-issues is never closed by fr. `closing_ref` returns `Refs <ref>` with the reason for such an issue, so the batch brief, the collected close-out and the PR body's owed section all write `Refs`. `deliver` refuses a live PR body in which a closing keyword names such an issue, and says to write `Refs` or close the children first. The rule covers any parent issue, not only epics. |
| R17 | An epic issue is no deliverable. `fr triage batch create` and `edit` refuse an issue that has sub-issues or carries an epic index as a member, and `fr run start --issue` refuses it, each naming the children. An ask found on the epic issue becomes a sub-feature. |
| R18 | Triage facts move to schema 9: each issue carries `parent` and `children` (ref and state), and `epics` holds what collect parsed from each index's data line. `fr triage check` gains three sets: a parent closed with open children; a parent whose children are all closed; an open epic that no feature names. |
| R19 | `fr epic close <slug>` refuses while a sub-feature's issue is open or a question is open. Otherwise it moves the epic file and its journal to the archive in one commit. The PR that carries that commit may close the epic issue, which R16 now allows. |
| R20 | Judgements move to schema 15: a `Feature` may carry `epic: <issue key>` in place of `ids`. Its members are then that issue's children in the facts, never a stored list. A feature with both `epic` and `ids` is refused. The agent still writes `rank`, `why` and `start`. The board renders an epic feature's members and state from the facts. |
| R21 | A batch's schedule may not contradict an epic's order. When a member of batch B is sub-feature S and S needs T, and T's issue is open, then the batch holding T must be reachable from B through `after`, or share B with T. `fr triage batch create`, `edit` and `dispatch` refuse otherwise, naming S, T and the `after` to add. `wave` is not checked: `after` is the constraint and a wave is a grouping. |
| R22 | A skill `fr-wayfinding` writes epics. It enters fr-isolation first, records the brief verbatim (redacted) as an epic-scope `input` entry, explores, asks one decision question at a time, records each answer as a decision entry and a `D<n>` row, splits the work into sub-features with their needs, moves what cannot be decided yet to `## Open questions`, runs `fr epic check`, publishes, and opens a PR. After the merge it hands each ready sub-feature to `fr-brainstorming` in `Needs` order. It writes no spec, no requirement and no acceptance row. |
| R23 | The skill's prose is harness-neutral: it names no harness's tool or argument outside a scoped per-harness clause, and it credits wayfinder (name, author, licence) without depending on it. It ships to every harness through the existing mirrors, the installer and the README table, with a docs page that covers it. |
| R24 | `fr-brainstorming` hands off to `fr-wayfinding` when a brainstorm turns out to be several independent subsystems, before it writes a spec. When its work is an epic's sub-feature it reads the epic, writes the `epic:` key, and cites the decisions the spec implements as `epic:<slug>#D<n>`. `fr-plan` and `fr-goal` change only as R10 says. |
| R25 | This PR adds `docs/superpowers/epics/event-driven-a-la-carte.md`, the architecture of #1652 as the first epic file, with #1653 to #1656 as S1 to S4, and its journal, whose decision entries cite the spec-journal entry `operator-decisions-r1` that recorded them. The specs of S1 and S2 gain their `epic:` key. Rendering the index into #1652 is the post-merge walk. |
| R26 | `fr epic` has the verbs `create`, `check`, `status`, `render`, `publish`, `close`. The group is gated by the artifact trigger (it writes a registered kind), and `fr.epic` imports no `typer` and no `fr.commands`. |

## Design shape

```
packages/fr/src/fr/
  epic/                      + new package (pure engine; no typer)
    model.py                 + Epic, Decision, SubFeature, OpenQuestion; parse_epic / render_epic (R2)
    check.py                 + structure (R3), journal linkage (R6, R7), ready (R10), forge links (R15)
    status.py                + derived state per sub-feature (R11)
    index.py                 + render the issue index + data line; parse it back (R13)
    publish.py               + plan/apply over the forge port (R12, R14)
    close.py                 + archive move (R19)
  commands/epic_cmd.py       + fr epic {create,check,status,render,publish,close} (R26)
  artifacts/
    paths.py                 ~ _TABLE: epic, epic-archived, journal-epics, journal-archived-epics (R1, R5)
    registry.py              + ArtifactKind("epic", 1); journal 4 -> 5 (R1, R5)
    structure.py             + validate_epic; ~ validate_spec reads the epic: key (R3, R9)
    journal_epic_scope.py    + stamp-only migration 4 -> 5 (R5)
  journal/model.py           ~ JournalScope + "epic"; SCOPE_DIRS; input token on epic scope (R5)
  acceptance/logical.py      ~ LOGICAL_KINDS + "epic"; checked anchors (R8)
  ghclient.py                ~ port: add_sub_issue, sub_issues, parent_issue; closing_ref (R14, R16)
  real_ghclient.py           ~ GraphQL implementations
  real_ghrestclient.py       ~ REST implementations
  tracker/github.py          ~ link_parent calls add_sub_issue
  run/deliver.py             ~ refuse a closing keyword on a parent with open children (R16)
  triage/
    model.py                 ~ Issue.parent/children; facts 9; Feature.epic; judgements 15 (R18, R20)
    collect.py               ~ read sub-issues; parse index data lines into facts.epics (R18)
    check.py                 + three sets (R18)
    batch.py                 ~ refuse an epic member (R17); needs-vs-after rule (R21)
    render.py / views.py     ~ an epic feature's members come from the facts (R20)
plugins/super-fr/skills/
  fr-wayfinding/SKILL.md     + the skill (R22, R23)
  fr-brainstorming/SKILL.md  ~ hand-off and sub-feature rules (R24)
  fr-goal/SKILL.md           ~ the ready check (R10)
  fr-triage/SKILL.md         ~ Feature.epic (R20)
  (OpenCode and Hermes mirrors regenerated; README table; install.sh)
docs/
  explainers/ + a page for epics and fr-wayfinding (covers the skill and fr/epic)
  superpowers/epics/event-driven-a-la-carte.md           + the first epic (R25)
  superpowers/journals/epics/event-driven-a-la-carte.md  + its journal (R25)
tests/scenarios/epics.sh     + the candidate walk
```

How the pieces relate:

```mermaid
flowchart LR
  J[epic journal<br/>decision entries] -->|each D row names one| E[epic file<br/>the record]
  E -->|fr epic publish renders| I[epic issue body<br/>index + data line]
  E -->|S rows| SI[sub-feature issues<br/>native sub-issues]
  SP[feature spec<br/>epic: slug#S n] -->|cites epic:slug#D n| E
  I -->|collect parses| F[triage facts<br/>epics, parent, children]
  SI --> F
  F --> FG[Feature with epic:<br/>members derived]
  F --> B[batch after<br/>must follow Needs]
```

## Design

### A. The file (R1 to R4)

Markdown with front matter, like a spec, so it reads well on the forge and diffs well in review.
The three tables carry everything fr must parse; the prose sections are free. Example:

```markdown
---
fr_schema: 1
issue: derio-net/super-fr#1652
---
# Event-driven, à la carte super-fr

## Brief
...
## Vocabulary
...
## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D2 | Two staffings: `solo` and `stations`. | d2 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | config-homes | #1653 | | Configuration homes: D12 to D15. |
| S2 | alacarte-settings | #1654 | S1 | À la carte settings. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals
...
```

The file stores no status because every status it could hold has an owner elsewhere (the issue's
state, the spec, the plan, the run). A stored copy would only drift, so R11 derives it.

An epic's slug has no date: it names a design that lives for months, and `epic:<slug>` is typed
often. Uniqueness is the validator's job (one file per slug, live or archived).

Under quiet and stealth an epic sits below the feature root of the branch that wrote it, at the
same relative path. The logical lookup already walks every feature root, so `epic:<slug>` resolves
the same way under every placement.

Sub-feature issues stay in the epic's own repo (R3). A cross-repo epic would put one repo's issue
refs into another repo's tracked file, which is the leak `fr.triage.privacy` exists to stop. It is
out of scope here.

### B. The journal (R5 to R7)

The journal is the log and the file is current truth, the same split as a plan journal and the
acceptance fragments. A decision is an operator's answer, so its proof is the journal entry fr
already knows how to verify (`answered_by`), and the file's row points at it. Changing a decision
never rewrites history: a new entry is appended and the row moves.

The journal kind moves to 5 although the entry grammar is unchanged. An fr at 4 has no `epics`
scope directory: it cannot address the file, and its archive sweep and scope checks would misfile
it. Under the rule's own test (a released fr could read the file) that is a shape change, so it
gets a stamp and a stamp-only hop, as the `lens` change did.

### C. References and the spec link (R8 to R10)

The link is stored once, in the spec: `epic: <slug>#S<n>`. The epic does not name its specs,
because a spec's dated slug does not exist when the epic is written. `fr epic status` finds the
spec by scanning for the key.

Decisions are cited as `epic:<slug>#D<n>` anywhere a logical reference is read. The anchor is
checked because an epic's ids are a closed set fr parses; a spec's `#R<n>` stays unchecked as
today.

The ready check makes "dependency order" a refusal instead of advice. It reads issue state from
the forge; offline it reports what it could not read and refuses.

### D. The issue index (R11 to R15)

The epic issue links to the file and shows an index of it; it does not replace it and is not
replaced by it. The file is reviewed by PR; the issue is where the forge's reader lands. fr owns
the text between the markers and nothing else in the body.

The data line follows the pattern `fr debt` uses (`fr-debt-figures`): one HTML comment holding
base64 JSON. It lets triage learn an epic's sub-features and needs from the forge alone, with no
product clone, which collect requires.

`publish` runs in the workspace before the merge when it must write issue numbers into the file,
and anywhere when the file already holds them (the #1652 case). The file link points at the
default branch and resolves once the PR merges.

### E. The close invariant (R16 to R19)

`closing_ref` is already the one function that spells a closing line, so the rule lands there and
every writer inherits it. It needs the issue's children: the port's new read, cached per command.
`deliver`'s check covers the lines an operator or agent typed by hand.

The rule is about parents, not epics, because #1189 was not an epic. An epic is the case fr can
also prevent upstream (R17).

### F. Triage (R18, R20, R21)

An epic and a triage feature group answer different questions. The epic says what the design is
and what must come before what. The feature group says how the operator ranks it against the rest
of the backlog. So the group keeps `rank`, `why` and `start`, and loses its hand-kept member list
when it names an epic: the members are the epic issue's children.

Waves stay a scheduling tool. `Needs` is the design's order; `after` is the schedule's. R21 makes
the second respect the first and adds nothing else. A wave number is not checked because two
batches in one wave can still be ordered by `after`.

### G. The skill (R22 to R24)

`fr-wayfinding` sits upstream of `fr-brainstorming`: it decides what the features are, not what
one feature does. It borrows three ideas from wayfinder: the record is an index of decisions; one
question at a time; plan before deliverables. It keeps fr's own: isolation first, the journal, the
PR. It is ad hoc, like `fr-debugging` today, with no run cursor. It becomes a workflow, and the
Architect station's, in S3 and S4 of #1652.

Its PR holds the epic file, its journal and nothing installable, so it needs no change fragment in
a consumer repo.

### H. Docs and release

A new explainer page covers `plugins/super-fr/skills/fr-wayfinding/` and `packages/fr/src/fr/epic/`.
`AGENTS.md`, the artifact-versioning rule's kind list and the fr-triage page are updated. The
change fragment is `minor`.

## Verification

strategy: candidate
- epic-forge-live: live — native sub-issue attachment and the rendered index can only be shown on a real forge; the pre-merge walk uses a fake one
gate: developer
gate: epic-forge-live=tester

## Test Plan

- pre-merge — CI: unit tests for the epic model and validator (each refusal of R3), the registry
  entry, the paths table and `fr validate artifacts` over this repo's own epic (R1 to R4, R25)
  (row `epic-artifact-kind`).
- pre-merge — CI: journal scope, the 4 to 5 hop asserted hop by hop from version 1, the `input`
  token, and the decision linkage refusals (R5 to R7) (row `epic-decisions-journal`).
- pre-merge — CI: logical references with checked anchors, the spec `epic:` key, the
  previous-release reader test, and the ready check (R8 to R10) (row `epic-spec-link`).
- pre-merge — CI: status, publish (plan, apply, idempotence, default-branch refusal,
  `forge.issues: off`), index render and round trip, drift refusal, the three port operations on
  both GitHub clients and the unsupported-forge path (R11 to R15) (rows `epic-issue-index`,
  `epic-sub-issues`).
- pre-merge — CI: `closing_ref` on a parent, each of its three writers, `deliver`'s refusal, the
  member and `--issue` refusals, `fr epic close` (R16, R17, R19) (row `epic-close-invariant`).
- pre-merge — CI: facts 9, judgements 15, the three check sets, the derived feature members on the
  board, the needs-versus-after refusals (R18, R20, R21) (row `epic-triage`).
- pre-merge — CI: the skill's prose (neutrality tripwire, attribution, the hand-off sentences),
  the mirrors, the installer and the README table (R22 to R24) (row `epic-wayfinding-skill`).
- pre-merge — candidate: `tests/scenarios/epics.sh` installs the candidate and, in a fixture repo
  with a fake forge, creates an epic, records decisions, checks, publishes, starts a sub-feature
  spec, sees the ready check and a `Closes` on the epic refused, and closes the epic (all rows but
  `epic-forge-live`).
- post-merge — tester: on this repo with the released build, `fr epic publish
  event-driven-a-la-carte --yes` renders the index into #1652 and keeps the text outside the
  markers; `fr epic check` passes against the live forge, including the sub-issue links of #1653
  to #1656; `fr triage collect` then shows the epic in the facts (row `epic-forge-live`).

## Out of scope

- An epic-shaped workflow and the Architect station (S3 and S4 of #1652). Until then
  `fr-wayfinding` runs without a run cursor.
- Wrapping or vendoring other upstream skills, and the wrap-or-copy rule in general (#1659).
- The rest of #1657: issues filed by a split that is not an epic (audit follow-ups, out-of-scope
  findings) becoming sub-issues.
- Cross-repo epics.
- Sub-issue support on forges other than GitHub.
- Closing a parent automatically when its last child closes. R18 reports it; the operator or
  `fr epic close` acts.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
