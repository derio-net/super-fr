# Forge text stays private — implementation plan

Spec: `docs/superpowers/specs/2026-11-30-forge-text-redaction-design.md` (batch `forge-text-redaction`, #1766 #1765 #1786 #1787 #1788 #1758).

Four phases, one per independently reviewable ask:

1. **Forge text safety** (#1766, #1765, R1–R2): the skeleton. It adds the change fragment and the smoke test, then `redact`'s new patterns and the one hidden-character predicate moved into `fr.forge_body`.
2. **Logins** (#1788, R3–R4): `fr.triage.logins`, with every triage login trust check routed through it; both GitHub comment adapters carry `is_bot`.
3. **Visibility** (#1786, #1787, R5–R6): Origins withholds outsiders' titles (schema 2); state export and the driver's export guard the destination.
4. **Intake** (#1758, R7–R9): the two rules reworded, `fr triage issue show`, the skills reading issues through it, then mirrors and docs.

#1758's third ask (the automation app) needs no code: the operator admits #410/#411 with `fr triage admit` (spec §G).

Every phase is TDD: red, green, then a refactor step or a recorded reason.
