# Epic relationships and parent-only publication

Three phases, one pull request. The spec is the contract.

1. **Relationships (#2322).** The optional table, the `epic` kind at 2, the pure engine `fr.epic.links`, the checks, readiness at `check --ready` and `run start --issue`, `fr epic links`, the hint of `fr epic child`, the scenario, the guide and the skill.
2. **The published index (#2322).** What an issue index may disclose, the `links` key of the machine line, the refresh proof, facts schema 28 and the order warning. Split from phase 1 for review size: it is the part that leaves the repository.
3. **Parent-only publication (#2325).** `--parent-only`, awaiting design, the offer in the skill.

Rules for every phase:

- The shared epic root on the `fr` branch stays untouched: no `fr migrate artifacts --yes`, no writing epic verb and no epic-scope journal entry against this repository. Tests and scenarios use their own repositories.
- Charts and indexes without relationships keep their behaviour and their bytes.
- Unknown is never satisfied, on any path.
- `packages/fr/src/fr/epic` imports no typer, no console and no command module.
- Batch `triage-shell` works on the board at the same time: touch triage/render.py only at the two functions the steps name.
