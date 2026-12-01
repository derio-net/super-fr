# Wave queue follow-ups 2 — implementation plan

Spec: `docs/superpowers/specs/2026-11-30-queue-followups-2-design.md`. Batch `queue-followups-2` (super-fr#1772, #1785, #1739, #1742), one PR.

Four agentic phases, one per independently reviewable ask:

1. **Default clone + case-blind overlap** (R1–R3, R11) — the skeleton; its first task is the smoke (the change fragment and the one-line overlap fix).
2. **Landing read-back + unstated release** (R4–R7) — #1772's two smaller items; facts schema 23.
3. **Merge-ref witness** (R8–R10) — #1785; judgements schema 16 and a new pure `queue_trust` module. `hard`: it decides when CI evidence from another commit lands code on main.
4. **State-write lock** (R12–R13) — #1742; `hard`: a lock every writing driver pass takes.

Each phase is TDD: red, green, then a refactor or docs step. Each phase that changes behaviour a page describes runs `fr docs check`.
