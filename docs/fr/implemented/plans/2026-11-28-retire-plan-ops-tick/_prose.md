# Retire `plan_ops.tick` and `complete_phase` onto the record engine

Spec: `docs/superpowers/specs/2026-11-28-retire-plan-ops-tick-design.md` (issue #1522).

One agentic phase. The order matters: the helper first (T1), so every re-pointed test has
somewhere to go; the byte-identical refusal test next (T2), shown failing against the old
path while it still exists, so it is proof of the write-order change and not a tautology;
then every setup call site (T3); only then the deletion behind the tripwire (T4), which is
red until the two definitions are gone. T5 adds the fragment, moves the row to `ci` and runs
the fast tier.

A fixture the refactor gate refuses is fixed in the fixture, never by loosening the helper.
