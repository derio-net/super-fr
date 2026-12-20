# Docs placement accuracy: plan

Five agentic phases, serial in one workspace.

1. **The placement finding** (skeleton). A pure scan in `fr/docs/placement.py`, wired into
   `fr.docs.gate.evaluate` through the placement `load_config` already resolves, so
   `fr docs check`, CI and `deliver`'s docs witness share it. A quiet-fixture scenario proves it
   end to end. The docs-currency guide and the two rules learn the finding; the guide's adoption
   steps lead with quiet. Its `fr docs check` output is the starting list for phases 3-5.
2. **The shipped lens.** `docs-accuracy` joins the four shipped lenses; `fr lenses reset` drops a
   repo's replacement (proposed on the configuration branch under quiet and stealth). Every text
   that lists the shipped lenses names it, with the agents kind bump and the mirrors.
3. **Guides**, 4. **Explainers**, 5. **Reference**: each page read whole against the code, each
   false placement statement corrected at its source (prose, or a help string for the generated
   CLI tree), quiet first, defaults as R3a has them; each phase returns one disposition per page,
   which the orchestrator records in the spec journal. Phase 5 leaves `fr docs check` clean and
   records the change fragment with `fr change add`.

Pages other open PRs also touch keep their text; only placement guidance changes here (R14).
Tests run in the devcontainer (`fr isolation exec -- …`); the repo declares `tests: ci`, so each
phase runs the fast tier last and returns `tests_log: none`.
