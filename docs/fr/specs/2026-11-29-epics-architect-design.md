---
fr_schema: 3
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
- Three writers spell a closing line, each on its own: the batch brief, through `closing_ref()`
  (`real_ghclient.py:574`, `real_ghrestclient.py:1132`; its one caller is
  `commands/triage_batch_cmd.py:2276`); the collected close-out, a literal in a pure function
  (`triage/batch_closeout.py:288`) whose lines the close-out's trust rule reads back (`:88`,
  `triage/batch_drive.py:893`); and the PR body's owed section (`record/pr_body.py:716`), which
  already writes `Refs` for a ref in its `held` map. `run/deliver.py:455` and
  `commands/journal_cmd.py:724` suggest such lines. Five call sites close an issue directly
  through the port's `edit_issue_state`. None looks at an issue's children. #1189 was closed by such a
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

The independent spec review (17 findings, all in scope) changed the first draft: the close rule
no longer rests on `closing_ref`; the feature is limited to the `repo` placement; a batch refusal
that tied `after` to an epic's order was cut to a board warning, because no decision asked for a
refusal.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A registered artifact kind `epic`, version 1, lives at `docs/superpowers/epics/<slug>.md` (archived: `docs/superpowers/implemented/epics/`). Both directories are rows of `fr.artifacts.paths`'s table, and `fr settings paths` names `FR_EPICS_DIR` and `FR_ARCHIVED_EPICS_DIR`. Its stamp is `fr_schema` in the front matter. This feature serves the `repo` placement only: under quiet or stealth every `fr epic` verb refuses, naming the placement. |
| R2 | An epic file has front matter (`fr_schema`, optional `issue: <owner/repo#n>`) and, in this order, a `# ` title and the sections `## Brief`, `## Vocabulary`, `## Decisions`, `## Sub-features`, `## Open questions`, `## Non-goals`. Decisions are a table `ID, Decision, Journal` with ids `D<n>`; sub-features a table `ID, Slug, Issue, Needs, Builds` with ids `S<n>`; open questions a table `ID, Question, Blocks` with ids `Q<n>`. A table may be empty. The file stores no status. |
| R3 | The kind's structure validator, run by `fr validate artifacts`, reads one file and refuses: a missing or misordered section; a duplicate or malformed id; a `Needs` or `Blocks` entry naming no sub-feature of this epic; a `Needs` cycle; a sub-feature slug used twice; an `Issue` cell that is neither empty nor an issue ref in the epic's own repo; an `issue:` in another repo. Checks that read other files (R6, R9, a slug that a live and an archived epic share) belong to `fr epic check`. |
| R4 | The kind ships at version 1 with no registered migration. `fr migrate artifacts` and the CLI-entry gate treat an epic file like any other kind from the first release. A later shape change follows `.claude/rules/artifact-versioning.md` unchanged. |
| R5 | `epic` is a fourth journal scope: `docs/superpowers/journals/epics/<slug>.md`, archived beside the other scopes. The `journal` kind moves to version 5 with a stamp-only migration, and this repo's journals are migrated in the same PR. Version 5 also holds two header tokens, valid only on an epic-scope `decision` entry: `supersedes=<entry id>` and `imported=<scope>:<slug>#<entry id>`. The `input` token is also valid on an epic-scope `discovery` entry. |
| R6 | Every row of `## Decisions` names, in its `Journal` cell, the id of a `decision` entry in the epic's journal. That entry either carries `decided_by=operator`, or carries `imported=` naming an entry that exists in the journal it names. `fr epic check` refuses a row whose entry is missing, is not a decision, or carries neither, and a decision entry that no row names and no later entry supersedes. |
| R7 | A decision changes by appending a new `decision` entry that carries `supersedes=<the entry the row named>` and re-pointing the row to it in the same commit; the id `D<n>` is kept. A removed decision keeps its row, with the text `withdrawn`, pointing at the superseding entry that withdrew it. An id is never reused. |
| R8 | `epic` is a logical reference kind: `epic:<slug>`, `epic:<slug>#D<n>`, `epic:<slug>#S<n>`, resolved live then archived like `spec:`. Unlike a spec anchor, an epic anchor is checked: a reference to an id the epic does not hold does not resolve. |
| R9 | A spec born from an epic carries `epic: <slug>#S<n>` in its front matter. The key is optional and no spec version moves, because the spec front matter has no closed-world reader: every reader loads it as an open mapping and takes the one key it asks for. A test pins that `_read_spec_stamp`, `parse_spec` and `validate_spec` accept a spec with the key. `fr epic check` refuses a spec whose key does not resolve and two live specs that name one sub-feature. An archived spec is never edited to add the key. |
| R10 | `fr epic check <slug> --ready S<n>` exits non-zero while a sub-feature that S<n> needs is not delivered, or an open question blocks S<n>. A sub-feature is delivered when its issue is closed; when it has no issue, when the spec that names it is archived. Offline, with an issue it cannot read, the check refuses and says so. `fr-brainstorming` and `fr-goal` run it before the first question when the work is an epic's sub-feature, and stop on a refusal. |
| R11 | `fr epic status <slug>` derives and prints, per sub-feature, four facts and stores none: the issue's state, the spec that names it (live or archived), its plan, and its run. It reads the forge unless `--offline`, which prints `—` for the issue's state. |
| R12 | `fr epic publish <slug>` previews, and with `--yes`: creates the epic issue when the file names none; creates an issue for every sub-feature that has none; attaches each sub-feature issue as a native sub-issue of the epic issue; writes the new numbers into the file and commits it; renders the index into the epic issue's body. It is idempotent and prints every forge object it created. It has no undo: the preview says that a PR closed unmerged leaves its issues and index behind. It refuses on the default branch when it would have to write the file. Under `forge.issues: off` it refuses and the epic stays without issues. |
| R13 | The index sits between `<!-- fr-epic:<slug> -->` and `<!-- /fr-epic -->`: the brief's first paragraph, a link to the file on the default branch, the decisions (id and text), the sub-features (id, issue, needs), the open questions and the non-goals, plus one machine-readable data line holding the slug and each sub-feature's id, issue and needs. Text outside the markers is kept. `fr epic check <slug>` refuses a live body whose index matches neither the render of the checkout's file nor the render of the default ref's file (`--offline` skips it), so a branch that changed and re-published an epic does not fail every other checkout before it merges. |
| R14 | The forge port gains three operations: add a sub-issue, list an issue's sub-issues, read an issue's parent. The GitHub clients implement them over REST and GraphQL, so they work under `forge.api: rest`. On a forge without them, `publish` creates plain issues, writes `Part of <epic issue>` in each, and `fr epic check` reports the links as unchecked without failing. |
| R15 | On a forge with sub-issues, `fr epic check` refuses a sub-feature whose issue is not a sub-issue of the epic issue. A sub-issue of the epic issue that no sub-feature names is listed, not refused: an ask found while charting may be attached before it is charted. |
| R16 | fr never closes an issue that has open sub-issues, by keyword or directly. By keyword: the batch brief and the collected close-out write `Refs <ref>` for a member that the facts show with an open child, and the close-out's trust rule expects that line for it; the PR body's owed section writes `Refs` for such an issue through its existing `held` map; `deliver` refuses a live PR body in which a closing keyword names such an issue, and says to write `Refs` or close the children first. Directly: the GitHub clients' `edit_issue_state` refuses to close an issue with an open sub-issue, naming the children. `closing_ref` is unchanged. The rule covers any parent issue, not only epics. |
| R17 | An epic issue is no deliverable. `fr triage batch create` and `edit` refuse as a member an issue that has sub-issues or carries a trusted epic index (R18), and `fr run start --issue` refuses it, each naming the children. An ask found on the epic issue becomes a sub-feature. |
| R18 | Triage facts move to schema 23: each issue carries `parent` and `children` (ref and state), and `epics` holds what collect parsed from each index's data line. Collect accepts an index only from an issue whose author passes its existing intake trust gate. It reads children only for issues that the list read already marks as parents, never one forge read per open issue. A facts file below 23 reads the three keys as empty until the next collect. `fr triage check` gains three sets: a parent closed with open children; a parent whose children are all closed; an open epic that no feature names. |
| R19 | `fr epic close <slug>` refuses while a sub-feature is not delivered (R10's rule) or a question is open, and for an epic with no sub-feature. Otherwise it moves the epic file and its journal to the archive in one commit. The PR that carries that commit may close the epic issue, which R16 now allows. |
| R20 | Judgements move to schema 15: a `Feature` may carry `epic: <judgement key of the epic issue>` in place of `ids`. Its members are then that issue's children in the facts, never a stored list. A feature with both `epic` and `ids` is refused, and so is an `epic` key in a file stamped below 15, naming schema 15. A feature whose epic issue is not in the facts renders with no members and the note `epic not collected`. The agent still writes `rank`, `why` and `start`. |
| R21 | The board warns, and refuses nothing, when a batch's schedule runs ahead of an epic's order: for each open batch with a member that is sub-feature S, it lists every sub-feature that S needs whose issue is still open and is in no batch that this batch comes `after`. `wave` plays no part. |
| R22 | A skill `fr-wayfinding` writes epics. It enters fr-isolation first, records the brief verbatim (redacted) as an epic-scope `input` entry, explores, asks one decision question at a time, records each answer as a decision entry and a `D<n>` row, splits the work into sub-features with their needs, moves what cannot be decided yet to `## Open questions`, runs `fr epic check`, publishes, and opens a PR; after a review edit it publishes again before the merge. It then hands the epic to triage: it adds the `Feature` entry with `epic:` to the scope's judgements, asking the operator for its rank, or prints the entry when the scope has no triage state. After the merge it hands each ready sub-feature to `fr-brainstorming` in `Needs` order. It writes no spec, no requirement and no acceptance row. |
| R23 | The skill's prose is harness-neutral: it names no harness's tool or argument outside a scoped per-harness clause, and it credits wayfinder (name, author, licence) without depending on it. It ships to every harness through the existing mirrors, the installer and the README table, with a docs page that covers it. |
| R24 | `fr-brainstorming` hands off to `fr-wayfinding` when a brainstorm turns out to be several independent subsystems, before it writes a spec. When its work is an epic's sub-feature it reads the epic, writes the `epic:` key, and cites the decisions the spec implements as `epic:<slug>#D<n>`. `fr-plan` and `fr-goal` change only as R10 says. |
| R25 | This PR adds `docs/superpowers/epics/event-driven-a-la-carte.md`, the architecture of #1652 as the first epic file, with #1653 to #1656 as S1 to S4, and its journal, whose decision entries are `imported=` from the spec-journal entry `operator-decisions-r1`. The live spec of S2 gains its `epic:` key; the archived spec of S1 is left as it is. Rendering the index into #1652 is the post-merge walk. |
| R26 | `fr epic` has the verbs `create` (scaffolds an empty epic file and its journal), `check`, `status`, `render` (prints the index and writes nothing), `publish` and `close`. `check` takes a slug and checks every live epic without one. The group is gated by the artifact trigger (it writes a registered kind), and `fr.epic` imports no `typer` and no `fr.commands`. |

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
    __init__.py              ~ imports the migration (one nobody imports never runs)
  journal/model.py           ~ JournalScope + "epic"; SCOPE_DIRS; input, supersedes, imported tokens (R5)
  commands/journal_cmd.py    ~ _validate_scope accepts epic (R5)
  acceptance/logical.py      ~ LOGICAL_KINDS + "epic"; checked anchors (R8)
  ghclient.py                ~ port: add_sub_issue, sub_issues, parent_issue (R14)
  real_ghclient.py           ~ GraphQL implementations; edit_issue_state refuses a parent (R16)
  real_ghrestclient.py       ~ REST implementations; the same refusal (R16)
  record/pr_body.py          ~ the held map also holds a parent with open children (R16)
  run/deliver.py             ~ refuse a closing keyword on a parent with open children (R16)
  commands/run_cmd.py        ~ start --issue refuses an epic issue (R17)
  commands/triage_batch_cmd.py ~ the brief's closing line reads the facts (R16)
  triage/
    model.py                 ~ Issue.parent/children; facts 23; Feature.epic; judgements 15 (R18, R20)
    collect.py               ~ read sub-issues of parents; parse trusted index data lines (R18)
    check.py                 + three sets (R18)
    batch.py                 ~ refuse an epic member (R17)
    batch_closeout.py        ~ Refs for a member with an open child; the trust rule follows (R16)
    render.py / views.py     ~ an epic feature's members from the facts (R20); the order warning (R21)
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
  F --> B[board warning<br/>batch ahead of Needs]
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

Under quiet and stealth a feature root belongs to the one branch that claimed it. An epic is
edited by many branches over its life (a changed decision, a publish, the close), so it has no
feature root to live in. Where a shared, long-lived artifact sits under those placements is its
own design question; until it is answered the verbs refuse there (R1).

Sub-feature issues stay in the epic's own repo (R3). A cross-repo epic would put one repo's issue
refs into another repo's tracked file, which is the leak `fr.triage.privacy` exists to stop. It is
out of scope here.

### B. The journal (R5 to R7)

The journal is the log and the file is current truth, the same split as a plan journal and the
acceptance fragments. A decision is an operator's answer, so its proof is the journal entry fr
already carries (`decided_by=operator` on a decision entry), and the file's row points at it.
Changing a decision never rewrites history: a new entry is appended, names the one it supersedes,
and the row moves. `supersedes` is what lets the check tell a replaced entry from an orphan.

A decision copied from an earlier journal was not answered in the session that copies it, so it
may not claim `decided_by=operator`. It says where it came from instead (`imported=`), and the
check follows the reference. The #1652 conversion is the first use.

The journal kind moves to 5. An fr at 4 does reach `journals/epics/` (its locator is
`**/*.md`) and reads stamp 4 as current, then fails on every entry: `scope=epic` is outside its
closed `JournalScope`, and it knows neither new token. That is a shape change under the rule, so
it gets a stamp and a stamp-only hop, as the `lens` change did. `fr.ops.trust`'s own scope list
stays as it is: manual operations are recorded in plan journals only.

### C. References and the spec link (R8 to R10)

The link is stored once, in the spec: `epic: <slug>#S<n>`. The epic does not name its specs,
because a spec's dated slug does not exist when the epic is written. `fr epic status` finds the
spec by scanning live and archived specs for the key. A spec that was archived before this
feature (S1 of #1652) has no key and is never given one: the archive is frozen, and its
sub-feature's state comes from its closed issue.

Decisions are cited as `epic:<slug>#D<n>` anywhere a logical reference is read. The anchor is
checked because an epic's ids are a closed set fr parses; a spec's `#R<n>` stays unchecked as
today.

The ready check makes "dependency order" a refusal instead of advice. An epic without issues
(`forge.issues: off`, or never published) still has an answer: its sub-feature is delivered when
the spec that names it is archived.

### D. The issue index (R11 to R15)

The epic issue links to the file and shows an index of it; it does not replace it and is not
replaced by it. The file is reviewed by PR; the issue is where the forge's reader lands. fr owns
the text between the markers and nothing else in the body.

The data line follows the pattern `fr debt` uses (`fr-debt-figures`): one HTML comment holding
base64 JSON. It lets triage learn an epic's sub-features and needs from the forge alone, with no
product clone, which collect requires.

`publish` runs in the workspace before the merge when it must write issue numbers into the file,
and anywhere when the file already holds them (the #1652 case). The file link points at the
default branch and resolves once the PR merges. A later branch that changes a live epic publishes
before its own merge too; between that publish and the merge the live index matches the branch's
file and not the default ref's, which is why R13 accepts either.

The data line is read from an issue body, and anyone may open an issue. Collect therefore takes an
index only from an author its intake gate already trusts, so a forged index cannot make R17 refuse
a batch.

### E. The close invariant (R16 to R19)

There is no single function that spells a closing line, so the rule lands where each writer
already gets its facts. The batch brief and the collected close-out are built from the triage
facts, which now carry `children` (R18); the close-out stays a pure function and its trust rule
expects `Refs` for the same members. The owed section already downgrades a `held` ref, so a parent
with open children joins that map. `deliver`'s check covers the lines an operator or agent typed
by hand. The direct closes all pass through the port, so one refusal in the GitHub clients covers
the five call sites, at the cost of one read before a close.

The rule is about parents, not epics, because #1189 was not an epic. An epic is the case fr can
also prevent upstream (R17).

### F. Triage (R17, R18, R20, R21)

An epic and a triage feature group answer different questions. The epic says what the design is
and what must come before what. The feature group says how the operator ranks it against the rest
of the backlog. So the group keeps `rank`, `why` and `start`, and loses its hand-kept member list
when it names an epic: the members are the epic issue's children.

Waves stay a scheduling tool. `Needs` is the design's order; `after` and `wave` are the
schedule's. The two are not tied by a refusal: the ready check (R10) already stops a sub-feature
whose needs are open at the point work starts, and the board shows a schedule that runs ahead
(R21). A refusal at batch create, edit and dispatch is left to a follow-up if the warning proves
too weak.

The feature group is the triage agent's to write, as today. The skill adds it at the end of its
run (R22), and R18's third set reports an epic that still has none.

### G. The skill (R22 to R24)

`fr-wayfinding` sits upstream of `fr-brainstorming`: it decides what the features are, not what
one feature does. It borrows three ideas from wayfinder: the record is an index of decisions; one
question at a time; plan before deliverables. It keeps fr's own: isolation first, the journal, the
PR. It is ad hoc, like `fr-debugging` today, with no run cursor. It becomes a workflow, and the
Architect station's, in S3 and S4 of #1652.

Its PR holds the epic file, its journal and nothing installable, so it needs no change fragment in
a consumer repo.

### H. Plans

One spec, four plans, in this order; each is one PR and leaves `main` working:

1. The kind, the journal scope, the logical references and the offline verbs (R1 to R11, R19, R26).
2. The forge port, `publish`, the index and the close rule (R12 to R17).
3. Triage: facts 23, judgements 15, the check sets, the board (R18, R20, R21).
4. The skill, the other skills' changes, the docs and the #1652 conversion (R22 to R25).

Plans 2 and 3 touch three modules under the line budget (`run_cmd.py`, `triage_batch_cmd.py`,
`triage/batch_drive.py`); new code goes into `fr/epic/` and the triage modules beside them.

### I. Docs and release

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
  entry, the paths table and the quiet and stealth refusals (R1 to R4) (row `epic-artifact-kind`).
- pre-merge — CI: journal scope, the 4 to 5 hop asserted hop by hop from version 1, the `input`,
  `supersedes` and `imported` tokens, and the decision linkage refusals (R5 to R7) (row `epic-decisions-journal`).
- pre-merge — CI: logical references with checked anchors, the spec `epic:` key and the three
  readers that accept it, and the ready check with and without issues (R8 to R10) (row `epic-spec-link`).
- pre-merge — CI: the six verbs, the artifact-trigger gating and the import rule (R26); status, publish (plan, apply, idempotence, default-branch refusal,
  `forge.issues: off`), index render and round trip, the two-sided drift check, the three port operations on
  both GitHub clients and the unsupported-forge path (R11 to R15) (rows `epic-issue-index`,
  `epic-sub-issues`).
- pre-merge — CI: each of the three closing-line writers on a parent, the close-out trust rule,
  `deliver`'s refusal, the port's refusal to close a parent, the member and `--issue` refusals,
  `fr epic close` (R16, R17, R19) (row `epic-close-invariant`).
- pre-merge — CI: facts 23 (and a file below it), judgements 15 (and an `epic` key below it), the
  index trust gate, the bounded sub-issue read, the three check sets, the derived feature members
  and the order warning on the board (R18, R20, R21) (row `epic-triage`).
- pre-merge — CI: the skill's prose (neutrality tripwire, attribution, the hand-off sentences),
  the mirrors, the installer and the README table (R22 to R24) (row `epic-wayfinding-skill`).
- pre-merge — CI: `fr validate artifacts` and `fr epic check --offline` pass over this repo's own
  epic and its imported decisions (R25) (row `epic-forge-live`).
- pre-merge — candidate: `tests/scenarios/epics.sh` installs the candidate and, in a fixture repo
  with a fake forge, creates an epic, records decisions, checks, publishes, starts a sub-feature
  spec, sees the ready check and a `Closes` on the epic refused, and closes the epic (all rows but
  `epic-forge-live`).
- [tester] (rows: epic-forge-live) post-merge — operator-driven, once the last of the four plans
  (Design H) has merged: on this repo with the released build, `fr epic publish
  event-driven-a-la-carte --yes` renders the index into #1652 and keeps the text outside the
  markers; `fr epic check` passes against the live forge, including the sub-issue links of #1653
  to #1656; `fr triage collect` then shows the epic in the facts.

## Out of scope

- An epic-shaped workflow and the Architect station (S3 and S4 of #1652). Until then
  `fr-wayfinding` runs without a run cursor.
- Wrapping or vendoring other upstream skills, and the wrap-or-copy rule in general (#1659).
- The rest of #1657: issues filed by a split that is not an epic (audit follow-ups, out-of-scope
  findings) becoming sub-issues.
- Cross-repo epics.
- Epics under the quiet and stealth placements.
- Refusing a batch whose `after` contradicts an epic's `Needs` (R21 only warns).
- Sub-issue support on forges other than GitHub.
- Closing a parent automatically when its last child closes. R18 reports it; the operator or
  `fr epic close` acts.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-11-30-epics-kind-and-verbs | `derio-net/super-fr` | `2026-11-30-epics-kind-and-verbs` | — |
