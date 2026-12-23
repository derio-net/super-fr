---
fr_schema: 1
issue: derio-net/super-fr#1652
---
# Event-driven, à la carte super-fr

## Brief

A repository chooses its workflows, the sections of its pull requests and where its records live. Each committed step makes the next handoff visible. One session can drive the work, or a Router can send the next ticket to a station. The same cursor and gates govern both paths.

The [original architecture](../../features/2026-11/event-driven-a-la-carte/spec-journal.md) supplies D1–D15, D16 (source D0) and D17 (source Split). The [December 22 S4 decisions](https://github.com/derio-net/super-fr/issues/1656#issuecomment-7966222777), recorded in `s4-amendment` in the [journal](journal.md), change the adapter order and constrain admission and authority. They are the source for the S4 refinements below.

**Inside S4:** #1656 groups five independently specified, planned and reviewed changes. A (#2185, station declarations and host checks), B (#2186, read-only ticket discovery) and C (#2187, host capacity) can proceed independently. D (#2188, Local Router and station staffing) needs all three. E (#2189, wave-driver integration and spill-over) needs D and the landing of wave 37. These are parts of S4, not additional children of #1652.

## Vocabulary

- **Space:** the history in which a run publishes its cursor. Configuration follows the space but need not share its branch.
- **Station:** a role with required capabilities, a profile and a limit. A **binding** supplies a runner, harness and model on a host.
- **Ticket:** the next unit of work offered by a run. A **Need** names what prevents it from proceeding.
- **Router:** the component that matches tickets to eligible sessions. The workflow decides what may run; the Router decides where it can run.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | Every runner bound to a station provides `SessionMessenger`. Messaging support does not decide whether a session continues or starts fresh. | import-d1 |
| D2 | `solo` is the default: one session runs the workflow with the named agents as children. With `stations`, the Router assigns each ticket to its step’s station. | import-d2 |
| D3 | One Router serves a space. Routing and station declarations follow its settings. S4 admits runs started here or dispatched by this host’s driver; other runs require a one-time host-local `fr router admit <run>`. | import-d3 |
| D4 | A cursor in the space registers its run implicitly through `fr_dispatch.Source`. Discovery does not grant admission. | import-d4 |
| D5 | A host may serve several spaces. Each has one lease on `fr-router/<space-id>` with no host in the ID. Taking over an expired lease requires an explicit command. | import-d5 |
| D6 | Stealth uses the Local Router on its tracking space. Its tickets never spill to a remote host. | import-d6 |
| D7 | Stealth pushes state to the tracking repository on every write. Pushing code or opening a PR on the target requires explicit operator confirmation regardless of `git.push`. | import-d7 |
| D8 | `cncd` cannot staff a station. Its retirement is a separate decision in #1651. | import-d8 |
| D9 | Each ticket gets one station session. As in solo, that session drives the step’s named agent as a child. Measure with `fr usage compare` before changing this arrangement. | import-d9 |
| D10 | All Routers and wave drivers on a host share one `HostCapacity` ledger for slots and sampled load. At capacity, only a remotely ready ticket may use a declared fallback for the same station. Otherwise wait and raise a Need after the configured interval. | import-d10 |
| D11 | The profile defines access and declares reach. A host lists the profiles it can enter. `fr hosts check` rejects impossible bindings and fallbacks; admission probes reach with a time limit. | import-d11 |
| D12 | `.fr/` holds repository configuration, not triage working state. It lives in the product checkout for `repo`, on `fr-config` for quiet and in the target directory on the tracking configuration branch for stealth. | import-d12 |
| D13 | Shipped defaults have one source, one wheel copy, one sync and one resolver. Repositories select or override them rather than maintaining another distribution. | import-d13 |
| D14 | Triage state follows the unit being triaged. Its branch is the space for the wave driver’s Router. | import-d14 |
| D15 | Store `fr-triage/<scope-id>` in the repository for repo scope, the organization’s state repository for org scope or the tracking repository for stealth. A repo may override `triage.state_repo`; the privacy guard still applies. | import-d15 |
| D16 | Each workflow step declares a station and ends at a commit published according to placement. Ad hoc flows become workflows. The mechanical Router has interchangeable adapters: Local first for quiet and stealth, then beside the wave driver. S4 refuses `repo` and names the move command. | import-d16 |
| D17 | The repository declares abstract stations. The host binds them to runners, harnesses and models. Until #1798 lands, unattended stations stop at draft PRs and stay disabled where `approved-fr` triggers landing. `ops` and `tester` stay unbound. | import-d17 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | configuration-homes | #1653 | | Separate repository configuration, shipped defaults and durable triage state so each follows its owner. |
| S2 | a-la-carte-settings | #1654 | S1 | Let each repository select workflows, PR sections and placement behavior, including explicit confirmation for stealth code publication. |
| S3 | workflow-solo | #1655 | S1, S2 | Drive goal, debugging and standalone work from manifests with named stations, committed steps and resumable solo execution. |
| S4 | stations-and-router | #1656 | S3 | Match eligible tickets to host bindings and capacity, first locally and then alongside the wave driver, without changing who authorizes a result. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals

- The Router never writes cursors, journals, approvals, labels or gate passes. Keep `coordinator:` opt-in. A separate Coordinator node or external broker is outside this epic.
- #1730 builds on the Router; its Orchestrator and shared learning are not part of this four-feature chart. Split tracking (#1657), epic tooling (#1658) and additional skill packs (#1659) are related work, not prerequisites.
- Do not retrofit epic keys to delivered specs, reparent native issues or dispatch the S4 parent as a single feature.

