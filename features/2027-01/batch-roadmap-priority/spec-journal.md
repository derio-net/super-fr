<!-- fr:journal-schema=8 -->
# Journal: 2027-01-batch-roadmap-priority

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-01T21:27:31+00:00 input=true -->
### brief · discovery · Issue super-fr#2315: Triage experience S6 roadmap-priority

Title: Triage experience: S6 roadmap-priority

Body: Give Roadmap its own tab. Reconcile charts, features and tracked epics without duplication. Explain rank, ties, rationale, parking and assessment age separately from collection. Hide completed work by default, not unknown work.

Batch text: S6: reconcile charts, features and tracked epics in one Roadmap, including rank, rationale, ties and assessment age. Deliver #2315 as the published triage-experience child S6 of #2309. Use epic child intake and the published decisions; build on the shared shell and earlier children. Reconcile tracked epics, features and charts once, distinguishing assessment age, ties and parking from progress and unknowns. Verify in a browser with realistic data and preserve existing links. Leave the PR draft; do not approve or merge.

<!-- fr:journal kind=discovery scope=spec id=boundaries created=2027-01-01T21:27:31+00:00 -->
### boundaries · discovery · What the epic leaves to later children

S7 owns stage-specific progress, expanded workstreams and merged versus verified; S8 prerequisites, downstream impact and the relationships between charts; S5 Follow. S6 builds the page, the one card per initiative and the explanation of its priority.

<!-- fr:journal kind=decision scope=spec id=chart-field created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### chart-field · decision · A ranked entry can name a chart before it has an issue

Operator, round 1 question 1: a `chart:` key on ranked entries, judgements schema 23; the card stays the same after the chart is published (epic:triage-experience#D1). Not taken: charts without an issue stay unranked until published.

<!-- fr:journal kind=decision scope=spec id=assessed-at created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### assessed-at · decision · Each ranked entry can carry its own assessment date

Operator, round 1 question 2: an optional `assessed_at` set by the triage agent; without one the card says so and names the ranking's date. Not taken: the whole ranking's date on every card.

<!-- fr:journal kind=decision scope=spec id=parking-rule created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### parking-rule · decision · Parked by an explicit reason, or because every open issue is judged parked

Operator, round 1 question 3. The epic parent's own judgement never counts: it says "tracking only" today. Not taken: the explicit key alone; derivation alone.

<!-- fr:journal kind=decision scope=spec id=overlap-two-cards created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### overlap-two-cards · decision · A group and an epic that share issues keep two cards that name the overlap

Operator, round 1 question 4. A group that names exactly the epic's own issue is the same card. Not taken: nesting a wholly contained group inside the epic's card.

<!-- fr:journal kind=decision scope=spec id=verification created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### verification · decision · Verified with the candidate strategy, nothing owed after the merge

Operator, round 1 question 5: a scenario over the installed build and a browser over realistic data, wide and phone, light and dark, scripts off. Not taken: a tester walk on the live scope after the merge.

<!-- fr:journal kind=decision scope=spec id=parked-not-next created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### parked-not-next · decision · A parked initiative leaves Next up

Parked means deliberately not now, and Next up answers what to start. Both read the same rule, so the two pages cannot disagree. The cards, counts and ranks stay on Roadmap.

<!-- fr:journal kind=decision scope=spec id=ties-by-title created=2027-01-01T21:27:31+00:00 decided_by=operator -->
### ties-by-title · decision · A tie stays in title order and the page says so

The order of entries in the file is not a stated priority, and the epic excludes ranking by the renderer.

<!-- fr:journal kind=lens scope=spec id=lens-security-1 created=2027-01-01T21:27:31+00:00 lens=security step=brainstorm -->
### lens-security-1 · lens · Chart text and unpublished chart names reach a page, and the privacy guard learns a new key

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2027-01-01T21:27:31+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Unread charts, clones and child lists must read as unknown, never as absent or completed
