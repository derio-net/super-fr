<!-- fr:journal-schema=7 -->
# Journal: 2026-12-batch-cloud-cost-diagnostics

<!-- fr:journal kind=discovery scope=spec id=operator-brief created=2026-12-28T18:00:07+00:00 input=true -->
### operator-brief · discovery · Batch cloud-cost-diagnostics: explain unavailable Claude Cloud costs (#2288)

Batch `cloud-cost-diagnostics` of derio-net/super-fr: 1 issue, delivered as ONE pull request.
Batch title: Explain unavailable Claude Cloud costs.

super-fr#2288: Claude Cloud usage: explain why token counts are present but dollar cost is unavailable for a delivered run

**Pilot 7, fr 11.10.0, Claude Code Cloud, quiet placement.** A completed run recorded input, output, cache read and cache write counts for the main and subagent models. The published usage record contained no dollar amount and the PR cost table printed dashes. A fresh close-out session had no price figure to compare against the pilot budget. This is not a report of zero spend or missing token counts.

`packages/fr/src/fr/usage/readers/claude_code.py` intentionally relies on the main transcript’s last `cost-state` and leaves dollars unknown if none is present. We have not established whether the harness omitted that record, it arrived after capture, or fr could not use it. A different supervised run did report dollars. Do not infer a regression from that comparison.

### Desired outcome
- Explain the observable reason in the cost/usage report when possible, distinguishing missing harness pricing, incomplete capture and an unreadable source. State when the reason itself cannot be established.
- Indicate whether a supported later capture can recover the amount, and when losing the original session prevents that. A fresh reader must not attribute another session’s spend to this run.
- Keep tokens, never render unknown as zero, never invent a price from list rates, and do not copy private transcripts into published artifacts. Make it clear that a dollar budget cannot be verified from an unpriced record.

Exercise a priced session, a token-only session, and a later read without the original transcript.

<!-- fr:journal kind=decision scope=spec id=d-stored-reason created=2026-12-28T18:00:07+00:00 decided_by=operator -->
### d-stored-reason · decision · The reason for a missing price is stored in the usage file

Question 1 (persist): where the reason lives. Answer: a fixed reason code in the usage file, with a format bump 2 to 3 and a migration, so a close-out without the transcript can explain it.

<!-- fr:journal kind=decision scope=spec id=d-partial-price created=2026-12-28T18:00:07+00:00 decided_by=operator -->
### d-partial-price · decision · A price that does not cover the whole session is no price

Question 2 (partial): a Claude Code price followed by more work, or one the harness flags as missing a model. Answer: treat it as no price, with its own reason, so a later capture can correct it.

<!-- fr:journal kind=decision scope=spec id=d-claude-only created=2026-12-28T18:00:07+00:00 decided_by=operator -->
### d-claude-only · decision · Only Claude Code gets specific reasons

Question 3 (harnesses). Answer: Claude Code only; OpenCode, Hermes and omp sessions without a price say that no reason was recorded.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-28T18:00:07+00:00 decided_by=operator -->
### d-verification · decision · Verified by a candidate walk; no post-merge gate

Question 4 (verify): candidate. The installed build runs a priced session, a token-only session and a later read without the transcript; no gate after the merge.

<!-- fr:journal kind=discovery scope=spec id=stale-price created=2026-12-28T18:00:07+00:00 -->
### stale-price · discovery · A resumed session can carry an old, too low price

In 54 of 231 local Claude Code transcripts more work followed an earlier price record. A capture at that point reads the old total as exact, and refresh only revisits sessions with no price. The cause of the pilot run's missing price stays unestablished.
