<!-- fr:journal-schema=6 -->
# Journal: event-driven-a-la-carte

<!-- fr:journal kind=discovery scope=epic id=epic-input created=2026-12-23T06:46:19+00:00 input=true -->
### epic-input · discovery · Original operator brief from the S1 spec journal (brief, 2026-11-19)

I want to make super-fr a-la-carte and event-driven. With event driven I mean, that the handoffs between agents and gates should be clear events that can be sent to a broker. The interested parties (the Test-Agent manning the Tester Gate, or the Orchestrator manning the Wave Driver, or the Product Owner Agent doing the brainstorming or Architect Agent doing the wayfinding (foreshadowing)) can send and subscribe to events and thus move a feature/task between them until it's finished. With a-la-carte, I mean to extend the per-repo yaml file(s) with a composable configuration that allows things like the available workflows, the components of the PR (not everybody wants to see Proportionality or Cost), the repo/quiet/stealth choices and more

<!-- fr:journal kind=discovery scope=epic id=s4-amendment created=2026-12-23T06:47:17+00:00 -->
### s4-amendment · discovery · S4 delivery order, host admission and authority (public #1656 comment)

Source: [S4 decision record](https://github.com/derio-net/super-fr/issues/1656#issuecomment-7966222777), 2026-12-22T20:18:19Z. The public comment records the operator’s acceptance, relayed by the orchestrator. It changes the adapter order in source D0 (chart D16) and refines D2–D6, D9–D11 and Split. It is not a new answer in this session.

Operator decisions, 2026-12-22. S4 is split into five features, each with its own spec, plan and PR:

- **A** stations, host bindings and `fr hosts check`
- **B** ready tickets from any placement, read only
- **C** host capacity ledger
- **D** Local Router and `staffing: stations`, after A, B and C
- **E** Router beside the wave driver and spill-over, after D and wave 37

Decisions:

1. A station session is a small driver that starts the step's named agent as a child, as solo does. Measure with `fr usage compare` before changing that.
2. The Local Router comes first, for quiet and stealth. `repo` is refused with the move command. This changes the order in D0.
3. A Router starts only runs that this host started or its driver dispatched. Any other run needs `fr router admit <run>` once, stored on the host.
4. One lease per space on its own branch `fr-router/<space-id>`, with no host in the id. An expired lease is taken over only by an explicit command.
5. Until #1798 lands, unattended stations stop at the draft PR and stay off where the queue lands on `approved-fr`. `ops` and `tester` stay unbound.

The Router never writes a cursor, journal, approval, label or gate pass; a test holds that. `coordinator:` stays opt-in.

<!-- fr:journal kind=decision scope=epic id=import-d1 created=2026-12-23T06:47:25+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d1 · decision · Import D1 as D1 from the S1 architecture record

Source D1 → chart D1. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D1 Every runner a Station binds must provide SessionMessenger; messaging capability no longer decides continue-vs-fresh.

<!-- fr:journal kind=decision scope=epic id=import-d2 created=2026-12-23T06:47:32+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d2 · decision · Import D2 as D2 from the S1 architecture record

Source D2 → chart D2. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D2 Two run configurations ("staffing"): solo (one session runs the workflow, declared agents run as subagents) and stations (the Router routes each step to its station).

<!-- fr:journal kind=decision scope=epic id=import-d3 created=2026-12-23T06:47:39+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d3 · decision · Import D3 as D3 from the S1 architecture record

Source D3 → chart D3. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D3 One Router per space (repo: remote feature branches; quiet: fr branch; stealth: tracking branch); Router/station config lives in that space's settings.

<!-- fr:journal kind=decision scope=epic id=import-d4 created=2026-12-23T06:47:46+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d4 · decision · Import D4 as D4 from the S1 architecture record

Source D4 → chart D4. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D4 Runs register implicitly: the cursor in the space, watched via fr_dispatch Source.

<!-- fr:journal kind=decision scope=epic id=import-d5 created=2026-12-23T06:47:53+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d5 · decision · Import D5 as D5 from the S1 architecture record

Source D5 → chart D5. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D5 One Router per space, held by a lease; several Routers per host allowed.

<!-- fr:journal kind=decision scope=epic id=import-d6 created=2026-12-23T06:48:00+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d6 · decision · Import D6 as D6 from the S1 architecture record

Source D6 → chart D6. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D6 Stealth uses the Local Router on its tracking space.

<!-- fr:journal kind=decision scope=epic id=import-d7 created=2026-12-23T06:48:07+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d7 · decision · Import D7 as D7 from the S1 architecture record

Source D7 → chart D7. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D7 Stealth: state is pushed to the tracking repo on every write (as today); code reaches the target (fr push, fr pr create) only after explicit operator confirmation, regardless of git.push.

<!-- fr:journal kind=decision scope=epic id=import-d8 created=2026-12-23T06:48:14+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d8 · decision · Import D8 as D8 from the S1 architecture record

Source D8 → chart D8. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D8 cncd is not bindable to Stations; candidate for deprecation (out of scope).

<!-- fr:journal kind=decision scope=epic id=import-d9 created=2026-12-23T06:48:21+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d9 · decision · Import D9 as D9 from the S1 architecture record

Source D9 → chart D9. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D9 Station sessions are one per ticket.

<!-- fr:journal kind=decision scope=epic id=import-d10 created=2026-12-23T06:48:28+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d10 · decision · Import D10 as D10 from the S1 architecture record

Source D10 → chart D10. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D10 A full host spills over to another binding of the same station when the host file names one and the space is pushed; otherwise the step waits and raises a Need after a set time; stealth always waits. A host-wide admission ledger (HostCapacity port: slots + sampled load) is shared by all Routers and wave drivers on a host.

<!-- fr:journal kind=decision scope=epic id=import-d11 created=2026-12-23T06:48:36+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d11 · decision · Import D11 as D11 from the S1 architecture record

Source D11 → chart D11. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D11 The profile is the unit of access: a station names a profile; a profile declares reach; a binding lists the profiles its host can enter; a bounded reach probe runs at admission; impossible bindings/fallbacks are refused by fr hosts check.

<!-- fr:journal kind=decision scope=epic id=import-d12 created=2026-12-23T06:48:43+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d12 · decision · Import D12 as D12 from the S1 architecture record

Source D12 → chart D12. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D12 .fr/ holds repo configuration only and follows the space (product checkout / fr branch / tracking branch). REPO_CONFIG_KINDS, fr-profiles.yaml and .fr-isolation-allow move into it; triage working state leaves it.

The branch names above are historical. The configuration space is now the product checkout under repo, fr-config under quiet and the tracking configuration branch under stealth. See also q-fr-dir-follows-space in the same journal.

<!-- fr:journal kind=decision scope=epic id=import-d13 created=2026-12-23T06:48:50+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d13 · decision · Import D13 as D13 from the S1 architecture record

Source D13 → chart D13. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D13 super-fr's shipped defaults (workflows, verifications, lenses, later stations) get one home and one wheel copy, one sync, one resolver.

<!-- fr:journal kind=decision scope=epic id=import-d14 created=2026-12-23T06:48:57+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d14 · decision · Import D14 as D14 from the S1 architecture record

Source D14 → chart D14. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D14 Triage state follows the unit under triage; the triage branch is the wave-driver Router's space.

<!-- fr:journal kind=decision scope=epic id=import-d15 created=2026-12-23T06:49:04+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d15 · decision · Import D15 as D15 from the S1 architecture record

Source D15 → chart D15. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D15 Triage branch location: repo scope -> fr-triage/<scope-id> in the repo; org scope -> the org's state repo; stealth -> the tracking repo; a repo may name a state repo in .fr/settings.yaml; the privacy guard is unchanged.

See also q-triage-state-repo in the same journal.

<!-- fr:journal kind=decision scope=epic id=import-d16 created=2026-12-23T06:49:12+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d16 · decision · Import D0 as D16 from the S1 architecture record

Source D0 → chart D16. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

D0 Each workflow Step declares a station; a step boundary is a commit (pushed per mode). Ad-hoc flows (fr-debugging, ...) become workflows. A mechanical Router decides handoffs: a Port with adapters (first beside the wave driver; a Local Router for stealth; a future service).

The adapter order above is historical. The [December 22 amendment](https://github.com/derio-net/super-fr/issues/1656#issuecomment-7966222777) recorded in s4-amendment puts the Local Router first.

<!-- fr:journal kind=decision scope=epic id=import-d17 created=2026-12-23T06:49:20+00:00 imported=spec:2026-11-19-event-driven-a-la-carte#operator-decisions-r1 -->
### import-d17 · decision · Import Split as D17 from the S1 architecture record

Source Split → chart D17. The original journal calls these operator decisions from rounds 1–8; it has no per-answer decided_by stamp.

Split config: the repo declares stations abstractly; a host file binds stations to runner/harness/model. A future Coordinator node may hold configs for several Runner nodes.
