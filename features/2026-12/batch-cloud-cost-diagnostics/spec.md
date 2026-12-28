---
fr_schema: 4
---
# A run with tokens but no dollars says why

A completed Claude Code Cloud run recorded tokens for every model and no dollar amount. The usage
file, `fr run cost` and the pull request all showed `—`, and a fresh close-out session could not say
why, or whether the amount could still be found (super-fr#2288). Why that run has no price is still
not known, and this spec claims no cause for it.

What the code does on `main` at `7f94aefe2f`:

- The Claude Code reader takes dollars from the last price record (`cost-state`) of the session's main
  transcript. A transcript with no such record and one whose record holds no usable total look the
  same afterwards: no price, no reason.
- The usage file stores only `usd: null`. On the `fr` branch 47 Claude Code session entries are in
  that state.
- Claude Code writes a price record when a session exits and another after each resume. In 54 of the
  231 transcripts on the operator's host, more work followed an earlier price record. A capture taken
  at that point books the old, too low total as `exact`. Only sessions without a price are read again,
  so nothing corrects it.
- The price record says when the harness could not price a model (`hasUnknownModelCost`). fr ignores it.
- A total that covers only some of a run's sessions is printed like a full one.
- The pull request text says `fr run cost` reads the price afterwards. It does not: it reads the
  usage file.

The operator decided: the reason is stored in the usage file, a price that does not cover the whole
session counts as no price, and only Claude Code gets specific reasons in this change.

**Words used here.** An *unpriced session* is one fr read tokens for and has no dollars for. An
*unread session* is one fr could not read at all (`unavailable` in the file).

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | For an unpriced Claude Code session fr records exactly one reason from a fixed list: the transcript holds no price record; its last price record has no usable total; work follows its last price record; the harness flagged a model it could not price. |
| R2 | A Claude Code price that does not cover the whole session (work follows it, or the harness flagged an unpriced model) is no price: no dollars are shown or stored for that session, and a later capture may price it. A later main-thread message counts as work only when it is a new message by a real model. Tokens are kept in full. |
| R3 | The reason is stored with the session in the usage file, so it can be read without the transcript. The file takes no other new content: no text from a transcript, no path, no host name. Older files still read, and an entry with no stored reason, from any harness, is reported as "no reason recorded". |
| R4 | `fr run cost` names each unpriced session with its reason, in words that say what fr saw and what it cannot tell. In particular, no price record means that fr cannot tell a session that was still open from one the harness never priced. Unread sessions keep their own, different line. |
| R5 | `fr run cost` says for each unpriced session whether the amount can still be found: the transcript is on this host, so a later capture can add the price once the harness has written a complete one; the transcript is on this host but another host label recorded the session, so a later capture here can add it only while the run is still being delivered, and afterwards `--recompute` shows it without storing it; or the transcript is not on this host, so only the host that ran the session can price it, and only while it keeps the transcript. Under `--recompute` every session was just read here, so the first answer applies. |
| R10 | Figures carried over from an old run cursor (a `migrated` capture) are not sessions: they are left out of the counts, the reasons and the recovery answers, and keep the note they have today. |
| R6 | When any session of a run is unpriced or unread, `fr run cost` and the pull request's cost section say how many sessions have no price, mark a total that covers only some sessions as partial, and say that a dollar budget cannot be checked against the record. The pull request gives counts per reason and no session ids. |
| R7 | `fr usage report` shows the reason beside an unpriced session, in both formats, and marks a partial total. When its cached copy of a session has no price or could not be read, it reads the session again and uses that reading, priced or not; it keeps the cached copy only when the session can no longer be read. |
| R8 | Reading a run's cost from a fresh session never adds that session's spend to the run, whether or not the original transcript is there. |
| R9 | An unknown amount is never shown as zero, and fr never computes a price from list rates. |

## Design

**Reading (R1, R2).** `Cost` in `fr.usage.model` gets `missing`, one of `no-price-record`,
`price-unusable`, `price-incomplete`, `model-unpriced`, or nothing. Only the Claude Code reader sets
it. The reader walks the main transcript in file order, because price records carry no time. The
checks run in the order unusable, incomplete, flagged model, so a session that can still be fixed by
its next exit says so. A message whose id was already seen before the price record is a copy, and a
`<synthetic>` one served nothing; neither is work. Limit: work that only a subagent did after the last
price record, with no main-thread message after it, is not detected.

**Storing (R3).** `SessionEntry` in `fr.usage.file` gets an optional `unpriced` with the same four
values. It is refused on an unread session and on one that has dollars. The usage kind moves from
version 2 to 3 with a migration that changes only the stamp, and a capture that writes into an older
live file stamps it 3. Archived files are not rewritten. The existing merge rules stay: a session read
again keeps the new reading, a session that can no longer be read keeps the old one with its reason.

**Saying (R4 to R7).** One new module, `fr.usage.unpriced`, owns every sentence: the words per reason,
the three recovery answers, the coverage count and the budget line. It prints nothing. `fr run cost`,
the cost section, `fr usage report` and the note `fr archive` prints all use it, so they cannot
disagree. Recovery is worked out when printing, from the host label of the capture and whether the
transcript is found here. It is never stored, because it changes. Finding a transcript uses the
existing lookup by exact session id (`fr.usage.sources`), never "the current session" (R8).

`effective_entries` in `fr.run.cost` drops the host label. The part of it that picks one live reading
per session becomes `live_readings`, which returns each reading with its host label and leaves
`migrated` captures out (R10). `effective_entries` calls it and returns what it returns today, so its
other callers, `fr usage compare` among them, do not change. When two hosts read one session, the
reading of the later capture in the file is shown, as today.

Two containers may share a host name, and one container may change its name. So the answer
"not on this host" rests on the transcript, not on the label.

**Not changed.** `fr usage compare`, what `fr closeout feature` prints, and the price rules of the
OpenCode, Hermes and omp readers. A too low price that is already stored as `exact` stays: a refresh
reads only sessions without a price, and the file cannot show which old prices were too low. No price is guessed for the pilot run.

## Design shape

```text
packages/fr/src/fr/
  usage/model.py                 Cost.missing                         (R1)
  usage/readers/claude_code.py   _cost: picks the reason, drops a
                                 price that is not the whole session  (R1, R2)
  usage/file.py                  SessionEntry.unpriced                (R3)
  usage/capture.py               a stored reason stamps the file 3    (R3)
  artifacts/registry.py          usage version 2 -> 3                 (R3)
  usage/unpriced.py        + new: reason words, recovery, coverage    (R4-R7)
  artifacts/usage_unpriced_v3.py + new: 2 -> 3, stamp only (imported by
                                 artifacts/__init__.py)               (R3)
  run/cost.py                    live_readings: reading + host label  (R5, R10)
  commands/run_cmd.py, record/pr_body.py, usage/rollup.py, usage/render.py,
  commands/usage_cmd.py, archive.py    print what unpriced.py says

last price record in the main transcript
  none ---------------------------> no-price-record   \
  total is not a number ----------> price-unusable     | tokens kept,
  new work after it --------------> price-incomplete   | dollars unknown
  harness flagged a model --------> model-unpriced    /
  otherwise ----------------------> exact dollars (as today)

later, any reader of the usage file
  reason stored?   no --> "no reason recorded"
  transcript here? yes, same host label  --> a later capture can add it
                   yes, other host label --> a capture here adds it until the run is
                                             delivered; then --recompute shows it
                   no                    --> only the original host can
```

## Verification

strategy: candidate

The installed build reads a priced session, a token-only session and a resumed one from staged
transcripts, then reads the same runs again with the transcripts gone and an unrelated priced session
present.

## Test Plan

Nothing to walk: the candidate walk exercises every requested case against the installed build before merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-cloud-cost-diagnostics--cloud-cost-diagnostics | `derio-net/super-fr` | `2026-12-batch-cloud-cost-diagnostics--cloud-cost-diagnostics` | — |
